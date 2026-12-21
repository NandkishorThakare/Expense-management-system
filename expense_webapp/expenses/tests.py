from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.utils import timezone
from openpyxl import load_workbook

from .models import (
    EssentialExpense,
    EssentialExpenseCoverage,
    EssentialPlan,
    Expense,
    MonthlyBudget,
    RecurringBill,
    SavingsGoal,
)
from .templatetags.finance_tags import inr


class ExpensesHomeViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="alex", password="Strong-Password-932!")
        self.client.force_login(self.user)

    def test_root_page_shows_dashboard(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Welcome, alex")
        self.assertContains(response, "Six-month overview")
        self.assertContains(response, "Where it goes")
        self.assertNotContains(response, "Total income")

    def test_expenses_home_route_loads(self):
        response = self.client.get("/expenses/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Spendly")

    def test_dashboard_charts_reflect_current_users_expenses(self):
        today = date.today()
        last_month = today.replace(day=1) - timedelta(days=1)
        Expense.objects.create(
            owner=self.user,
            title="Groceries",
            category="Food",
            amount=Decimal("125.50"),
            date=today,
        )
        Expense.objects.create(
            owner=self.user,
            title="Bus pass",
            category="Transport",
            amount=Decimal("74.50"),
            date=today,
        )
        Expense.objects.create(
            owner=self.user,
            title="Previous month",
            category="Food",
            amount=Decimal("300.00"),
            date=last_month,
        )

        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["monthly_spent"], Decimal("200.00"))
        self.assertEqual(response.context["expense_count"], 2)
        self.assertEqual(response.context["average_expense"], Decimal("100.00"))
        self.assertEqual(response.context["monthly_trend"][-1]["amount"], Decimal("200.00"))
        self.assertEqual(
            {item["category"]: item["amount"] for item in response.context["category_breakdown"]},
            {"Food": Decimal("125.50"), "Transport": Decimal("74.50")},
        )

    def test_budget_remaining_never_goes_below_zero(self):
        Expense.objects.create(
            owner=self.user,
            title="Large purchase",
            category="Shopping",
            amount=Decimal("60000.00"),
            date=date.today(),
        )

        response = self.client.get("/")

        self.assertEqual(response.context["budget_remaining"], Decimal("0"))
        self.assertEqual(response.context["budget_overage"], Decimal("10000.00"))
        self.assertEqual(response.context["budget_percentage"], 100)

    def test_empty_dashboard_has_six_months_of_zero_data(self):
        response = self.client.get("/")

        self.assertEqual(len(response.context["monthly_trend"]), 6)
        self.assertTrue(all(month["amount"] == Decimal("0") for month in response.context["monthly_trend"]))
        self.assertEqual(response.context["category_breakdown"], [])

    def test_dashboard_summarizes_income_expense_and_selected_month(self):
        today = date.today()
        Expense.objects.create(
            owner=self.user,
            title="Salary",
            category="Work",
            amount=Decimal("80000.00"),
            date=today,
            transaction_type=Expense.INCOME,
            payment_method="Bank transfer",
        )
        Expense.objects.create(
            owner=self.user,
            title="Rent",
            category="Housing",
            amount=Decimal("25000.00"),
            date=today,
        )
        previous_month = today.replace(day=1) - timedelta(days=1)
        Expense.objects.create(
            owner=self.user,
            title="Old rent",
            category="Housing",
            amount=Decimal("20000.00"),
            date=previous_month,
        )

        response = self.client.get(f"/expenses/?month={today:%Y-%m}")

        self.assertEqual(response.context["monthly_income"], Decimal("80000.00"))
        self.assertEqual(response.context["monthly_spent"], Decimal("25000.00"))
        self.assertEqual(response.context["remaining_balance"], Decimal("55000.00"))
        self.assertEqual(response.context["monthly_trend"][-1]["amount"], Decimal("25000.00"))

    def test_dashboard_uses_custom_monthly_budget(self):
        today = date.today()
        month = today.replace(day=1)
        MonthlyBudget.objects.create(owner=self.user, month=month, amount=Decimal("30000.00"))
        Expense.objects.create(
            owner=self.user,
            title="Rent",
            category="Housing",
            amount=Decimal("27000.00"),
            date=today,
        )

        response = self.client.get("/")

        self.assertEqual(response.context["monthly_budget"], Decimal("30000.00"))
        self.assertEqual(response.context["budget_percentage"], 90)
        self.assertTrue(response.context["budget_alert"])

    def test_dashboard_shows_essential_bill_and_budget_reminders_together(self):
        today = timezone.localdate()
        month_start = today.replace(day=1)
        MonthlyBudget.objects.create(
            owner=self.user,
            month=month_start,
            amount=Decimal("1000.00"),
        )
        Expense.objects.create(
            owner=self.user,
            title="Groceries",
            category="Food",
            amount=Decimal("850.00"),
            date=today,
        )
        EssentialExpense.objects.create(
            owner=self.user,
            name="Electricity",
            monthly_amount=Decimal("250.00"),
            reminder_day=today.day,
        )
        RecurringBill.objects.create(
            owner=self.user,
            title="Internet",
            category="Utilities",
            amount=Decimal("75.00"),
            next_due=today + timedelta(days=3),
        )

        response = self.client.get("/")

        titles = [item["title"] for item in response.context["dashboard_attention"]]
        self.assertIn("Priority reminder: Electricity", titles)
        self.assertIn("You're close to your monthly budget", titles)
        self.assertIn("Weekly spending is above your guide", titles)
        self.assertIn("Bill reminder: Internet", titles)
        self.assertContains(response, "Needs your attention")
        self.assertContains(response, "Your to-do list")

    def test_dashboard_shows_all_caught_up_when_no_reminders_need_action(self):
        response = self.client.get("/")

        self.assertEqual(response.context["dashboard_attention"], [])
        self.assertContains(response, "All caught up")

    def test_inr_format_uses_indian_digit_grouping(self):
        self.assertEqual(inr(Decimal("1234567.89")), "₹12,34,567.89")

    def test_weekly_dashboard_totals_and_highlights_top_category(self):
        today = timezone.localdate()
        week_start = today - timedelta(days=today.weekday())
        Expense.objects.create(
            owner=self.user,
            title="Food",
            category="Food",
            amount=Decimal("125.00"),
            date=today,
        )
        Expense.objects.create(
            owner=self.user,
            title="Housing",
            category="Housing",
            amount=Decimal("250.00"),
            date=week_start,
        )
        Expense.objects.create(
            owner=self.user,
            title="Old groceries",
            category="Food",
            amount=Decimal("900.00"),
            date=week_start - timedelta(days=1),
        )

        response = self.client.get("/?period=week")

        self.assertEqual(response.context["period_spent"], Decimal("375.00"))
        self.assertEqual(response.context["period_start"], week_start)
        self.assertEqual(response.context["top_spending_category"]["category"], "Housing")
        self.assertTrue(response.context["category_breakdown"][0]["is_highest"])
        self.assertIn("#438867 0.00deg 240.00deg", response.context["category_chart_gradient"])

    def test_yearly_dashboard_excludes_expenses_outside_selected_year(self):
        today = timezone.localdate()
        Expense.objects.create(
            owner=self.user,
            title="Current year",
            category="Food",
            amount=Decimal("200.00"),
            date=today,
        )
        Expense.objects.create(
            owner=self.user,
            title="Prior year",
            category="Food",
            amount=Decimal("300.00"),
            date=date(today.year - 1, 12, 31),
        )

        response = self.client.get("/?period=year")

        self.assertEqual(response.context["period_spent"], Decimal("200.00"))
        self.assertEqual(response.context["period_label"], str(today.year))


class NotificationsViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="alerts", password="Strong-Password-932!")
        self.client.force_login(self.user)
        self.today = timezone.localdate()
        self.month_start = self.today.replace(day=1)
        MonthlyBudget.objects.create(
            owner=self.user,
            month=self.month_start,
            amount=Decimal("1000.00"),
        )

    def test_weekly_guide_alert_explains_how_it_is_calculated(self):
        Expense.objects.create(
            owner=self.user,
            title="Groceries",
            category="Food",
            amount=Decimal("300.00"),
            date=self.today,
        )

        response = self.client.get("/expenses/notifications/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["weekly_guide"], Decimal("250.00"))
        self.assertEqual(
            [alert["title"] for alert in response.context["alerts"]],
            ["Weekly spending is above your guide"],
        )
        self.assertContains(response, "one quarter of your monthly budget")

    def test_monthly_budget_exceeded_alert_is_shown(self):
        Expense.objects.create(
            owner=self.user,
            title="Rent",
            category="Housing",
            amount=Decimal("1100.00"),
            date=self.today,
        )

        response = self.client.get("/expenses/notifications/")

        titles = [alert["title"] for alert in response.context["alerts"]]
        self.assertIn("Monthly budget exceeded", titles)
        self.assertIn("Weekly spending is above your guide", titles)

    def test_bill_due_within_a_week_appears_as_a_reminder(self):
        RecurringBill.objects.create(
            owner=self.user,
            title="Internet",
            category="Utilities",
            amount=Decimal("75.00"),
            next_due=self.today + timedelta(days=3),
        )

        response = self.client.get("/expenses/notifications/")

        self.assertContains(response, "Bill reminder: Internet")
        self.assertContains(response, "Due")

    def test_no_alerts_show_a_simple_all_caught_up_message(self):
        response = self.client.get("/expenses/notifications/")

        self.assertEqual(response.context["alerts"], [])
        self.assertContains(response, "You’re all caught up!")


class EssentialExpensesPlanTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="planner", password="Strong-Password-932!")
        self.client.force_login(self.user)
        self.today = timezone.localdate()
        self.month_start = self.today.replace(day=1)

    def test_planner_starts_with_ninety_thousand_income_and_clear_remaining_amount(self):
        response = self.client.get("/expenses/essentials/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["monthly_income"], Decimal("90000.00"))
        self.assertEqual(response.context["monthly_reserve"], Decimal("0"))
        self.assertEqual(response.context["remaining_after_essentials"], Decimal("90000.00"))
        self.assertEqual(response.context["income_form"].initial["monthly_income"], Decimal("90000.00"))
        self.assertContains(response, "Monthly take-home income")
        self.assertContains(response, "Add a bill")
        self.assertContains(response, "Priority checklist")
        self.assertContains(response, "Add to plan")
        self.assertNotContains(response, "Step 1")

    def test_user_can_save_income_and_monthly_priority_reserves(self):
        response = self.client.post(
            "/expenses/essentials/",
            {"action": "income", "monthly_income": "90000"},
        )
        self.assertRedirects(response, "/expenses/essentials/")
        self.assertEqual(EssentialPlan.objects.get(owner=self.user).monthly_income, Decimal("90000.00"))

        response = self.client.post(
            "/expenses/essentials/",
            {
                "action": "add",
                "name": "Electricity",
                "monthly_amount": "2500",
                "reminder_day": str(self.today.day),
            },
        )
        self.assertRedirects(response, "/expenses/essentials/")
        response = self.client.post(
            "/expenses/essentials/",
            {
                "action": "add",
                "name": "Insurance reserve",
                "monthly_amount": "3000",
                "reminder_day": "",
            },
        )
        self.assertRedirects(response, "/expenses/essentials/")

        response = self.client.get("/expenses/essentials/")
        self.assertEqual(response.context["monthly_reserve"], Decimal("5500.00"))
        self.assertEqual(response.context["remaining_after_essentials"], Decimal("84500.00"))
        self.assertContains(response, "enter the monthly amount to set aside.")
        self.assertContains(response, "Electricity")

    def test_covered_reserve_is_counted_for_current_month_and_can_be_undone(self):
        essential = EssentialExpense.objects.create(
            owner=self.user,
            name="Mobile recharge",
            monthly_amount=Decimal("500.00"),
        )

        response = self.client.post(
            "/expenses/essentials/",
            {"action": "cover", "essential_id": essential.pk},
        )
        self.assertRedirects(response, "/expenses/essentials/")
        self.assertEqual(
            EssentialExpenseCoverage.objects.get(essential_expense=essential).month,
            self.month_start,
        )
        self.assertEqual(
            self.client.get("/expenses/essentials/").context["covered_total"],
            Decimal("500.00"),
        )

        self.client.post(
            "/expenses/essentials/",
            {"action": "uncover", "essential_id": essential.pk},
        )
        self.assertFalse(EssentialExpenseCoverage.objects.filter(essential_expense=essential).exists())

    def test_uncovered_due_essential_shows_notification_until_covered(self):
        essential = EssentialExpense.objects.create(
            owner=self.user,
            name="Electricity bill",
            monthly_amount=Decimal("2200.00"),
            reminder_day=self.today.day,
        )

        response = self.client.get("/expenses/notifications/")
        self.assertContains(response, "Priority reminder: Electricity bill")
        self.assertEqual(
            response.context["alerts"][0]["action_url"],
            "/expenses/essentials/",
        )

        self.client.post(
            "/expenses/essentials/",
            {"action": "cover", "essential_id": essential.pk},
        )
        response = self.client.get("/expenses/notifications/")
        self.assertNotContains(response, "Priority reminder: Electricity bill")

    def test_user_cannot_mark_another_users_essential_expense_covered(self):
        other_user = User.objects.create_user(username="other-planner")
        essential = EssentialExpense.objects.create(
            owner=other_user,
            name="Private bill",
            monthly_amount=Decimal("100.00"),
        )

        response = self.client.post(
            "/expenses/essentials/",
            {"action": "cover", "essential_id": essential.pk},
        )

        self.assertEqual(response.status_code, 404)
        self.assertFalse(EssentialExpenseCoverage.objects.filter(essential_expense=essential).exists())

    def test_essentials_above_income_are_flagged_on_plan_and_notifications(self):
        EssentialPlan.objects.create(owner=self.user, monthly_income=Decimal("90000.00"))
        EssentialExpense.objects.create(
            owner=self.user,
            name="Healthcare",
            monthly_amount=Decimal("91000.00"),
        )

        plan_response = self.client.get("/expenses/essentials/")
        self.assertEqual(plan_response.context["remaining_after_essentials"], Decimal("-1000.00"))
        self.assertContains(plan_response, "Essentials are over your income")

        notifications_response = self.client.get("/expenses/notifications/")
        self.assertContains(notifications_response, "Essential expenses are higher than your income")


class ExpenseCalendarViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="calendar-user", password="Strong-Password-932!")
        self.client.force_login(self.user)
        self.today = timezone.localdate()
        self.month_start = self.today.replace(day=1)

    def test_calendar_sums_only_signed_in_users_expenses_for_selected_month(self):
        selected_day = self.month_start + timedelta(days=2)
        Expense.objects.create(
            owner=self.user,
            title="Lunch",
            category="Food",
            amount=Decimal("25.50"),
            date=selected_day,
        )
        Expense.objects.create(
            owner=self.user,
            title="Coffee",
            category="Food",
            amount=Decimal("10.00"),
            date=selected_day,
        )
        Expense.objects.create(
            owner=self.user,
            title="Salary",
            category="Work",
            amount=Decimal("1000.00"),
            date=selected_day,
            transaction_type=Expense.INCOME,
        )
        Expense.objects.create(
            owner=self.user,
            title="Previous month",
            category="Food",
            amount=Decimal("500.00"),
            date=self.month_start - timedelta(days=1),
        )
        other_user = User.objects.create_user(username="other-calendar-user")
        Expense.objects.create(
            owner=other_user,
            title="Private expense",
            category="Food",
            amount=Decimal("800.00"),
            date=selected_day,
        )

        response = self.client.get(f"/expenses/calendar/?month={self.today:%Y-%m}")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["month_total"], Decimal("35.50"))
        self.assertEqual(response.context["spending_days"], 1)
        calendar_days = [
            day
            for week in response.context["weeks"]
            for day in week["days"]
            if day is not None and day["date"] == selected_day
        ]
        self.assertEqual(len(calendar_days), 1)
        self.assertEqual(calendar_days[0]["amount"], Decimal("35.50"))
        self.assertEqual(calendar_days[0]["count"], 2)
        self.assertIn(f"type=expense&from={selected_day:%Y-%m-%d}", calendar_days[0]["expenses_url"])


class AuthenticationTests(TestCase):
    @override_settings(SPENDLY_DEMO_MODE=False)
    def test_account_page_hides_demo_warning_for_user_deployment(self):
        response = self.client.get("/accounts/")

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Public demo")
        self.assertContains(response, "Create account")

    def test_private_pages_redirect_to_login(self):
        for path in (
            "/",
            "/expenses/",
            "/expenses/add/",
            "/expenses/all/",
            "/expenses/settings/",
            "/expenses/notifications/",
            "/expenses/calendar/",
            "/expenses/essentials/",
            "/expenses/recurring/",
            "/expenses/goals/",
            "/expenses/profile/",
            "/expenses/reports/excel/",
            "/expenses/reports/pdf/",
        ):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertRedirects(response, f"/accounts/?next={path}")

    def test_old_auth_urls_redirect_to_combined_page(self):
        self.assertRedirects(self.client.get("/accounts/login/"), "/accounts/")
        self.assertRedirects(self.client.get("/accounts/signup/"), "/accounts/")

    def test_account_page_offers_both_actions(self):
        response = self.client.get("/accounts/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="login-panel"')
        self.assertContains(response, 'id="signup-panel"')
        self.assertContains(response, "Create account")

    def test_signup_creates_user_and_assigns_existing_expenses(self):
        legacy_expense = Expense.objects.create(
            title="Existing groceries",
            category="Food",
            amount=Decimal("35.00"),
            date=date.today(),
        )

        response = self.client.post("/accounts/", {
            "auth_action": "signup",
            "username": "firstuser",
            "email": "first@example.com",
            "password1": "Strong-Password-932!",
            "password2": "Strong-Password-932!",
        })

        user = User.objects.get(username="firstuser")
        self.assertRedirects(response, "/expenses/")
        self.assertEqual(legacy_expense.__class__.objects.get(pk=legacy_expense.pk).owner, user)
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_signup_rejects_duplicate_usernames(self):
        User.objects.create_user(username="existing", password="Strong-Password-932!")

        response = self.client.post("/accounts/", {
            "auth_action": "signup",
            "username": "existing",
            "email": "new@example.com",
            "password1": "Strong-Password-932!",
            "password2": "Strong-Password-932!",
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "already exists")
        self.assertEqual(User.objects.count(), 1)

    def test_later_signup_does_not_claim_unassigned_legacy_expenses(self):
        User.objects.create_user(username="firstuser", password="Strong-Password-932!")
        legacy_expense = Expense.objects.create(
            title="Unassigned record",
            category="Food",
            amount=Decimal("10.00"),
            date=date.today(),
        )

        self.client.post("/accounts/", {
            "auth_action": "signup",
            "username": "lateruser",
            "email": "later@example.com",
            "password1": "Strong-Password-932!",
            "password2": "Strong-Password-932!",
        })

        legacy_expense.refresh_from_db()
        self.assertIsNone(legacy_expense.owner)

    def test_login_and_logout(self):
        User.objects.create_user(username="member", password="Strong-Password-932!")

        response = self.client.post("/accounts/", {
            "auth_action": "login",
            "username": "member",
            "password": "Strong-Password-932!",
        })
        self.assertRedirects(response, "/expenses/")
        self.assertIn("_auth_user_id", self.client.session)

        response = self.client.post("/accounts/logout/")
        self.assertRedirects(response, "/accounts/")
        self.assertNotIn("_auth_user_id", self.client.session)


class ExpenseOwnershipTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="owner", password="Strong-Password-932!")
        self.other_user = User.objects.create_user(username="another", password="Strong-Password-932!")
        self.expense = Expense.objects.create(
            owner=self.owner,
            title="Private lunch",
            category="Food",
            amount=Decimal("18.00"),
            date=date.today(),
        )

    def test_user_only_sees_their_own_transactions(self):
        self.client.force_login(self.other_user)

        response = self.client.get("/expenses/all/")

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Private lunch")
        self.assertEqual(response.context["expenses"].count(), 0)

    def test_user_cannot_delete_another_users_expense(self):
        self.client.force_login(self.other_user)

        response = self.client.post(f"/expenses/{self.expense.pk}/delete/")

        self.assertEqual(response.status_code, 404)
        self.assertTrue(Expense.objects.filter(pk=self.expense.pk).exists())

    def test_new_expense_is_owned_by_signed_in_user(self):
        self.client.force_login(self.other_user)

        response = self.client.post("/expenses/add/", {
            "transaction_type": "expense",
            "category": "__new__",
            "new_category": "Coffee",
            "amount": "4.50",
            "date": date.today().isoformat(),
            "payment_method": "UPI",
            "description": "",
        })

        self.assertRedirects(response, "/expenses/all/")
        created_expense = Expense.objects.get(category="Coffee")
        self.assertEqual(created_expense.owner, self.other_user)
        self.assertEqual(created_expense.title, "Coffee")

    def test_expense_form_uses_categories_and_defaults_date_to_today(self):
        self.client.force_login(self.owner)

        response = self.client.get("/expenses/add/")
        form = response.context["form"]

        self.assertNotIn("title", form.fields)
        self.assertEqual(form.initial["date"], timezone.localdate())
        self.assertContains(response, 'value="' + timezone.localdate().isoformat() + '"')
        self.assertContains(response, "filled in automatically")
        self.assertIn(("Food", "Food"), form.fields["category"].choices)
        self.assertIn(("__new__", "＋ Add a new category"), form.fields["category"].choices)
        self.assertContains(response, 'class="back-link" href="/expenses/"')
        self.assertContains(response, "Back to overview")

    def test_expense_form_requires_new_category_name(self):
        self.client.force_login(self.owner)

        response = self.client.post("/expenses/add/", {
            "transaction_type": "expense",
            "category": "__new__",
            "new_category": "",
            "amount": "10.00",
            "date": timezone.localdate().isoformat(),
            "payment_method": "Cash",
            "description": "",
        })

        self.assertEqual(response.status_code, 200)
        self.assertIn("new_category", response.context["form"].errors)

    def test_new_account_does_not_inherit_another_users_expenses(self):
        self.client.post("/accounts/", {
            "auth_action": "signup",
            "username": "third",
            "email": "third@example.com",
            "password1": "Strong-Password-932!",
            "password2": "Strong-Password-932!",
        })

        self.client.force_login(self.other_user)
        response = self.client.get("/expenses/all/")

        self.assertEqual(response.context["expenses"].count(), 0)
        self.assertFalse(Expense.objects.filter(owner=self.other_user).exists())

    def test_user_cannot_edit_another_users_transaction(self):
        self.client.force_login(self.other_user)

        response = self.client.get(f"/expenses/{self.expense.pk}/edit/")

        self.assertEqual(response.status_code, 404)

    def test_filters_search_and_sort_only_users_transactions(self):
        Expense.objects.create(
            owner=self.owner,
            title="Salary",
            category="Work",
            amount=Decimal("1000.00"),
            date=date.today(),
            transaction_type=Expense.INCOME,
            payment_method="Bank transfer",
        )
        self.client.force_login(self.owner)

        response = self.client.get("/expenses/all/?type=income&q=salary&sort=amount_high")

        self.assertEqual(response.context["result_count"], 1)
        self.assertEqual(response.context["expenses"][0].title, "Salary")
        self.assertContains(response, "₹1,000.00")

    def test_owner_can_edit_transaction_type_and_payment_method(self):
        self.client.force_login(self.owner)

        response = self.client.post(f"/expenses/{self.expense.pk}/edit/", {
            "transaction_type": "income",
            "amount": "4500.00",
            "date": date.today().isoformat(),
            "category": "__new__",
            "new_category": "Freelance",
            "payment_method": "Bank transfer",
            "description": "Client payment",
        })

        self.assertRedirects(response, "/expenses/all/")
        self.expense.refresh_from_db()
        self.assertEqual(self.expense.transaction_type, Expense.INCOME)
        self.assertEqual(self.expense.payment_method, "Bank transfer")

    def test_settings_saves_monthly_budget(self):
        self.client.force_login(self.owner)

        response = self.client.post("/expenses/settings/", {
            "action": "budget",
            "amount": "42000.00",
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            MonthlyBudget.objects.get(owner=self.owner, month=date.today().replace(day=1)).amount,
            Decimal("42000.00"),
        )

    def test_all_finance_pages_render_for_signed_in_user(self):
        self.client.force_login(self.owner)
        paths = (
            "/",
            "/expenses/all/",
            "/expenses/add/",
            "/expenses/settings/",
            "/expenses/recurring/",
            "/expenses/goals/",
            "/expenses/profile/",
        )
        for path in paths:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

    def test_settings_creates_user_owned_category_and_payment_method(self):
        self.client.force_login(self.owner)

        category_response = self.client.post("/expenses/settings/", {
            "action": "category",
            "name": "Pet care",
            "transaction_type": Expense.EXPENSE,
        })
        payment_response = self.client.post("/expenses/settings/", {
            "action": "payment",
            "name": "Travel card",
        })

        self.assertEqual(category_response.status_code, 200)
        self.assertEqual(payment_response.status_code, 200)
        self.assertTrue(self.owner.finance_categories.filter(name="Pet care").exists())
        self.assertTrue(self.owner.payment_methods.filter(name="Travel card").exists())

    def test_date_range_filters_reject_reversed_dates(self):
        self.client.force_login(self.owner)

        response = self.client.get("/expenses/all/?from=2026-12-20&to=2026-12-01")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "start date must be on or before")
        self.assertEqual(response.context["result_count"], 0)

    def test_recurring_bill_record_creates_transaction_and_advances_due_date(self):
        self.client.force_login(self.owner)
        bill = RecurringBill.objects.create(
            owner=self.owner,
            title="Internet",
            category="Utilities",
            amount=Decimal("1200.00"),
            next_due=date.today(),
            frequency=RecurringBill.MONTHLY,
        )

        response = self.client.post(f"/expenses/recurring/{bill.pk}/pay/")

        self.assertRedirects(response, "/expenses/recurring/")
        transaction_record = Expense.objects.get(recurring_bill=bill)
        self.assertEqual(transaction_record.owner, self.owner)
        self.assertEqual(transaction_record.amount, bill.amount)
        bill.refresh_from_db()
        self.assertGreater(bill.next_due, date.today())

    def test_savings_contribution_is_validated_and_capped_at_goal(self):
        self.client.force_login(self.owner)
        goal = SavingsGoal.objects.create(
            owner=self.owner,
            title="Emergency fund",
            target_amount=Decimal("10000.00"),
            saved_amount=Decimal("9500.00"),
        )

        response = self.client.post(f"/expenses/goals/{goal.pk}/contribute/", {"amount": "1000.00"})

        self.assertRedirects(response, "/expenses/goals/")
        goal.refresh_from_db()
        self.assertEqual(goal.saved_amount, goal.target_amount)

        response = self.client.post(f"/expenses/goals/{goal.pk}/contribute/", {"amount": "-2"})

        self.assertEqual(response.status_code, 400)

    def test_user_cannot_update_another_users_goal(self):
        goal = SavingsGoal.objects.create(
            owner=self.owner,
            title="Private goal",
            target_amount=Decimal("10000.00"),
        )
        self.client.force_login(self.other_user)

        response = self.client.post(f"/expenses/goals/{goal.pk}/contribute/", {"amount": "100"})

        self.assertEqual(response.status_code, 404)

    def test_reports_download_filtered_user_transactions(self):
        Expense.objects.create(
            owner=self.owner,
            title="Quarterly salary",
            category="Work",
            amount=Decimal("75000.00"),
            date=date.today(),
            transaction_type=Expense.INCOME,
        )
        self.client.force_login(self.owner)

        excel = self.client.get("/expenses/reports/excel/?q=salary")
        pdf = self.client.get("/expenses/reports/pdf/?q=salary")

        self.assertEqual(excel.status_code, 200)
        self.assertEqual(
            excel["Content-Type"],
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        self.assertTrue(excel.content.startswith(b"PK"))
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        self.assertTrue(pdf.content.startswith(b"%PDF"))

    def test_excel_report_treats_transaction_text_as_data(self):
        Expense.objects.create(
            owner=self.owner,
            title="=HYPERLINK(\"https://example.invalid\")",
            category="@unsafe",
            amount=Decimal("10.00"),
            date=date.today(),
        )
        self.client.force_login(self.owner)

        response = self.client.get("/expenses/reports/excel/")

        workbook = load_workbook(BytesIO(response.content), read_only=True)
        row = next(workbook.active.iter_rows(min_row=2, values_only=True))
        self.assertEqual(row[1], "'=HYPERLINK(\"https://example.invalid\")")
        self.assertEqual(row[3], "'@unsafe")
