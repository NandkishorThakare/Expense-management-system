import calendar
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.core.paginator import Paginator
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from .forms import (
    CategoryForm,
    EssentialExpenseForm,
    EssentialPlanForm,
    MonthlyBudgetForm,
    PaymentMethodForm,
    RecurringBillForm,
    SavingsGoalForm,
    TransactionForm,
)
from .models import (
    Category,
    EssentialExpense,
    EssentialExpenseCoverage,
    EssentialPlan,
    Expense,
    MonthlyBudget,
    PaymentMethod,
    RecurringBill,
    SavingsGoal,
)


MONTHLY_BUDGET = Decimal("50000.00")
CATEGORY_COLORS = ("#438867", "#d9a441", "#627fbd", "#cf7862", "#8d73b5", "#5b9c9b")
DEFAULT_PAYMENT_METHODS = ("UPI", "Cash", "Debit card", "Credit card", "Bank transfer", "Other")


def _month_start(year, month, offset=0):
    month_index = year * 12 + month - 1 + offset
    shifted_year, shifted_month = divmod(month_index, 12)
    return date(shifted_year, shifted_month + 1, 1)


def _essential_plan_summary(owner, month_start, today=None):
    today = today or timezone.localdate()
    plan = EssentialPlan.objects.filter(owner=owner).first()
    monthly_income = plan.monthly_income if plan else Decimal("90000.00")
    expenses = list(
        EssentialExpense.objects.filter(owner=owner, is_active=True)
    )
    monthly_reserve = sum(
        (expense.monthly_amount for expense in expenses),
        Decimal("0"),
    )
    covered_ids = set(
        EssentialExpenseCoverage.objects.filter(
            essential_expense__in=expenses,
            month=month_start,
        ).values_list("essential_expense_id", flat=True)
    )
    days_in_month = calendar.monthrange(month_start.year, month_start.month)[1]
    expense_rows = []
    for expense in expenses:
        due_date = None
        due_state = ""
        if expense.reminder_day:
            due_date = date(
                month_start.year,
                month_start.month,
                min(expense.reminder_day, days_in_month),
            )
            if month_start.year == today.year and month_start.month == today.month:
                if due_date < today:
                    due_state = "overdue"
                elif due_date <= today + timedelta(days=7):
                    due_state = "soon"
        expense_rows.append({
            "expense": expense,
            "covered": expense.pk in covered_ids,
            "due_date": due_date,
            "due_state": due_state,
        })

    covered_total = sum(
        (
            row["expense"].monthly_amount
            for row in expense_rows
            if row["covered"]
        ),
        Decimal("0"),
    )
    return {
        "plan": plan,
        "monthly_income": monthly_income,
        "monthly_reserve": monthly_reserve,
        "covered_total": covered_total,
        "remaining_after_essentials": monthly_income - monthly_reserve,
        "uncovered_reserve": max(monthly_reserve - covered_total, Decimal("0")),
        "essentials": expense_rows,
        "essential_count": len(expense_rows),
        "due_essentials": [
            row for row in expense_rows
            if row["due_state"] and not row["covered"]
        ],
    }


def _financial_attention_items(
    owner,
    today,
    monthly_spent,
    weekly_spent,
    monthly_budget,
    essential_summary,
):
    weekly_guide = (monthly_budget / Decimal("4")).quantize(Decimal("0.01"))
    alerts = []

    if essential_summary["monthly_reserve"] > essential_summary["monthly_income"]:
        alerts.append({
            "tone": "urgent",
            "title": "Essential expenses are higher than your income",
            "description": (
                f"Your monthly essentials total ₹{essential_summary['monthly_reserve']:,.2f}, "
                f"which is ₹{abs(essential_summary['remaining_after_essentials']):,.2f} "
                "more than your income. Review your plan before other spending."
            ),
            "action_label": "Review essentials",
            "action_url": reverse("essential_expenses"),
        })

    for row in essential_summary["due_essentials"]:
        expense = row["expense"]
        if row["due_state"] == "overdue":
            description = (
                f"Your ₹{expense.monthly_amount:,.2f} monthly reserve was due "
                f"on day {expense.reminder_day}. Mark it covered after setting it aside."
            )
            tone = "urgent"
        elif row["due_date"] == today:
            description = (
                f"Set aside ₹{expense.monthly_amount:,.2f} for this month's priority expense."
            )
            tone = "warning"
        else:
            description = (
                f"Due {row['due_date']:%b %d}. Set aside "
                f"₹{expense.monthly_amount:,.2f} before other spending."
            )
            tone = "calm"
        alerts.append({
            "tone": tone,
            "title": f"Priority reminder: {expense.name}",
            "description": description,
            "action_label": "Review essentials",
            "action_url": reverse("essential_expenses"),
        })

    if monthly_spent >= monthly_budget:
        title = "Monthly budget exceeded" if monthly_spent > monthly_budget else "Monthly budget reached"
        alerts.append({
            "tone": "urgent",
            "title": title,
            "description": (
                f"You've spent ₹{monthly_spent:,.2f} of your "
                f"₹{monthly_budget:,.2f} monthly budget."
            ),
            "action_label": "Review budget",
            "action_url": reverse("finance_settings"),
        })
    elif monthly_spent >= monthly_budget * Decimal("0.8"):
        alerts.append({
            "tone": "warning",
            "title": "You're close to your monthly budget",
            "description": (
                f"You've used 80% or more of your ₹{monthly_budget:,.2f} budget. "
                f"₹{monthly_budget - monthly_spent:,.2f} is left."
            ),
            "action_label": "Review budget",
            "action_url": reverse("finance_settings"),
        })

    if weekly_spent > weekly_guide:
        alerts.append({
            "tone": "warning",
            "title": "Weekly spending is above your guide",
            "description": (
                f"You've spent ₹{weekly_spent:,.2f} this week. Your weekly guide is "
                f"₹{weekly_guide:,.2f} (one quarter of your monthly budget)."
            ),
            "action_label": "Review expenses",
            "action_url": reverse("view_expenses"),
        })

    bills_due = RecurringBill.objects.filter(
        owner=owner,
        is_active=True,
        next_due__lte=today + timedelta(days=7),
    ).order_by("next_due", "title")
    for bill in bills_due:
        if bill.next_due < today:
            description = f"Overdue since {bill.next_due:%b %d}. Amount: ₹{bill.amount:,.2f}."
            tone = "urgent"
        elif bill.next_due == today:
            description = f"Due today. Amount: ₹{bill.amount:,.2f}."
            tone = "warning"
        else:
            description = f"Due {bill.next_due:%b %d}. Amount: ₹{bill.amount:,.2f}."
            tone = "calm"
        alerts.append({
            "tone": tone,
            "title": f"Bill reminder: {bill.title}",
            "description": description,
            "action_label": "View bills",
            "action_url": reverse("recurring_bills"),
        })

    return alerts


def _selected_month(request):
    raw_month = request.GET.get("month", "")
    try:
        selected = datetime.strptime(raw_month, "%Y-%m").date()
    except ValueError:
        selected = timezone.localdate()
    return _month_start(selected.year, selected.month), raw_month


def _selected_period(request, today, month_start):
    period = request.GET.get("period", "month").strip().lower()
    if period not in {"week", "month", "year"}:
        period = "month"
    if period == "week":
        start = today - timedelta(days=today.weekday())
        end = start + timedelta(days=7)
        label = f"Week of {start:%d %b %Y}"
    elif period == "year":
        start = date(today.year, 1, 1)
        end = date(today.year + 1, 1, 1)
        label = str(today.year)
    else:
        start = month_start
        end = _month_start(start.year, start.month, 1)
        label = start.strftime("%B %Y")
    return period, start, end, label


def _save_category_and_method(owner, category_name, transaction_type, method_name):
    if not Category.objects.filter(
        owner=owner,
        name__iexact=category_name,
        transaction_type=transaction_type,
    ).exists():
        Category.objects.create(owner=owner, name=category_name, transaction_type=transaction_type)
    if not PaymentMethod.objects.filter(owner=owner, name__iexact=method_name).exists():
        PaymentMethod.objects.create(owner=owner, name=method_name)


def _category_suggestions(owner, transaction_type=None):
    custom = Category.objects.filter(owner=owner)
    saved = Expense.objects.filter(owner=owner)
    if transaction_type:
        custom = custom.filter(transaction_type=transaction_type)
        saved = saved.filter(transaction_type=transaction_type)
    return sorted(set(custom.values_list("name", flat=True)) | set(saved.values_list("category", flat=True)), key=str.lower)


@login_required
def home(request):
    today = timezone.localdate()
    month_start, _ = _selected_month(request)
    next_month_start = _month_start(month_start.year, month_start.month, 1)
    month_end = next_month_start - timedelta(days=1)
    selected_period, period_start, period_end, period_label = _selected_period(
        request, today, month_start
    )
    month_transactions = Expense.objects.filter(
        owner=request.user,
        date__gte=month_start,
        date__lt=next_month_start,
    )
    month_expenses = month_transactions.filter(transaction_type=Expense.EXPENSE)
    month_incomes = month_transactions.filter(transaction_type=Expense.INCOME)
    month_spent = month_expenses.aggregate(total=Sum("amount"))["total"] or Decimal("0")
    period_transactions = Expense.objects.filter(
        owner=request.user,
        date__gte=period_start,
        date__lt=period_end,
    )
    period_expenses = period_transactions.filter(transaction_type=Expense.EXPENSE)
    period_incomes = period_transactions.filter(transaction_type=Expense.INCOME)
    spent = period_expenses.aggregate(total=Sum("amount"))["total"] or Decimal("0")
    income = period_incomes.aggregate(total=Sum("amount"))["total"] or Decimal("0")
    last_month = _month_start(month_start.year, month_start.month, -1)
    last_month_spent = Expense.objects.filter(
        owner=request.user,
        transaction_type=Expense.EXPENSE,
        date__year=last_month.year,
        date__month=last_month.month,
    ).aggregate(total=Sum("amount"))["total"] or Decimal("0")

    trend_start = _month_start(month_start.year, month_start.month, -5)
    trend_totals = {
        (row["date__year"], row["date__month"]): row["total"]
        for row in Expense.objects.filter(
            owner=request.user,
            transaction_type=Expense.EXPENSE,
            date__gte=trend_start,
            date__lt=next_month_start,
        ).order_by().values("date__year", "date__month").annotate(total=Sum("amount"))
    }
    trend_amounts = [
        trend_totals.get((month.year, month.month), Decimal("0"))
        for month in (_month_start(month_start.year, month_start.month, offset) for offset in range(-5, 1))
    ]
    trend_max = max(trend_amounts, default=Decimal("0"))
    monthly_trend = [
        {
            "label": _month_start(month_start.year, month_start.month, offset).strftime("%b"),
            "amount": amount,
            "height": round(float(amount / trend_max * 100)) if trend_max else 0,
            "is_current": offset == 0,
        }
        for offset, amount in zip(range(-5, 1), trend_amounts)
    ]

    category_totals = period_expenses.order_by().values("category").annotate(total=Sum("amount")).order_by("-total", "category")
    category_breakdown = [
        {
            "category": row["category"],
            "amount": row["total"],
            "percentage": round(float(row["total"] / spent * 100), 1) if spent else 0,
            "color": CATEGORY_COLORS[index % len(CATEGORY_COLORS)],
            "is_highest": index == 0,
        }
        for index, row in enumerate(category_totals)
    ]
    chart_segments = []
    accumulated = Decimal("0")
    if spent:
        for item in category_breakdown:
            start_angle = float(accumulated / spent * Decimal("360"))
            accumulated += item["amount"]
            end_angle = float(accumulated / spent * Decimal("360"))
            chart_segments.append(
                f"{item['color']} {start_angle:.2f}deg {end_angle:.2f}deg"
            )
    category_chart_gradient = ", ".join(chart_segments)
    top_spending_category = category_breakdown[0] if category_breakdown else None
    monthly_budget = MonthlyBudget.objects.filter(owner=request.user, month=month_start).first()
    budget_amount = monthly_budget.amount if monthly_budget else MONTHLY_BUDGET
    essential_summary = _essential_plan_summary(request.user, month_start, today)
    budget_percentage = round(float(month_spent / budget_amount * 100), 1) if budget_amount else 0
    if selected_period == "month" and last_month_spent and month_spent != last_month_spent:
        month_change = round(float((month_spent - last_month_spent) / last_month_spent * 100), 1)
        month_change_label = f"{abs(month_change)}% {'less' if month_change < 0 else 'more'} than last month"
    elif selected_period == "month" and last_month_spent:
        month_change = 0
        month_change_label = "No change from last month"
    elif selected_period == "month" and month_spent:
        month_change = None
        month_change_label = "New spending this month"
    else:
        month_change = 0
        month_change_label = f"Spending for {period_label}"

    expense_count = period_expenses.count()
    upcoming_bills = RecurringBill.objects.filter(
        owner=request.user,
        is_active=True,
        next_due__gt=today + timedelta(days=7),
        next_due__lte=today + timedelta(days=14),
    ).order_by("next_due")[:4]
    goals = SavingsGoal.objects.filter(owner=request.user)
    goal_count = goals.count()
    goals_progress = [
        {
            "goal": goal,
            "percentage": min(round(float(goal.saved_amount / goal.target_amount * 100), 1), 100),
        }
        for goal in goals[:3]
    ]
    if budget_percentage >= 100:
        insight = f"You’ve used your monthly budget. Review your spending before adding more."
        budget_alert = "Your monthly budget has been reached."
    elif budget_percentage >= 80:
        insight = f"You’re approaching your budget limit, with {max(budget_amount - spent, Decimal('0')):,.2f} left."
        budget_alert = "You’ve used at least 80% of your monthly budget."
    elif income > spent:
        insight = f"You’re spending less than you earn in this period. Keep building your savings."
        budget_alert = ""
    elif not period_transactions.exists():
        insight = "Add your first expense to unlock your personal spending insights."
        budget_alert = ""
    else:
        insight = "Your spending is within budget. You’re building a healthy money habit."
        budget_alert = ""

    current_month_start = _month_start(today.year, today.month)
    if current_month_start == month_start:
        attention_month_spent = month_spent
        attention_budget = budget_amount
        attention_essentials = essential_summary
    else:
        current_month_end = _month_start(today.year, today.month, 1)
        attention_month_spent = Expense.objects.filter(
            owner=request.user,
            transaction_type=Expense.EXPENSE,
            date__gte=current_month_start,
            date__lt=current_month_end,
        ).aggregate(total=Sum("amount"))["total"] or Decimal("0")
        current_monthly_budget = MonthlyBudget.objects.filter(
            owner=request.user,
            month=current_month_start,
        ).first()
        attention_budget = current_monthly_budget.amount if current_monthly_budget else MONTHLY_BUDGET
        attention_essentials = _essential_plan_summary(request.user, current_month_start, today)

    week_start = today - timedelta(days=today.weekday())
    weekly_spent = Expense.objects.filter(
        owner=request.user,
        transaction_type=Expense.EXPENSE,
        date__gte=week_start,
        date__lte=today,
    ).aggregate(total=Sum("amount"))["total"] or Decimal("0")
    dashboard_attention = _financial_attention_items(
        request.user,
        today,
        attention_month_spent,
        weekly_spent,
        attention_budget,
        attention_essentials,
    )

    context = {
        "demo_mode": settings.SPENDLY_DEMO_MODE,
        "expenses": Expense.objects.filter(owner=request.user).order_by("-date", "-id")[:5],
        "period_spent": spent,
        "period_income": income,
        "period_label": period_label,
        "selected_period": selected_period,
        "period_start": period_start,
        "period_end": period_end - timedelta(days=1),
        "monthly_spent": month_spent,
        "calendar_month_spent": month_spent,
        "monthly_income": income,
        "remaining_balance": income - spent,
        "last_month_spent": last_month_spent,
        "expense_count": expense_count,
        "income_count": period_incomes.count(),
        "monthly_budget": budget_amount,
        "budget_remaining": max(budget_amount - month_spent, Decimal("0")),
        "budget_overage": max(month_spent - budget_amount, Decimal("0")),
        "budget_percentage": min(budget_percentage, 100),
        "average_expense": (spent / expense_count).quantize(Decimal("0.01")) if expense_count else Decimal("0"),
        "month_change": month_change,
        "month_change_label": month_change_label,
        "current_month_label": month_start.strftime("%B %Y"),
        "selected_month": month_start.strftime("%Y-%m"),
        "month_start": month_start,
        "month_end": month_end,
        "monthly_trend": monthly_trend,
        "category_breakdown": category_breakdown,
        "category_chart_gradient": category_chart_gradient,
        "top_spending_category": top_spending_category,
        "upcoming_bills": upcoming_bills,
        "dashboard_attention": dashboard_attention,
        "goals": goals_progress,
        "goal_count": goal_count,
        "insight": insight,
        "budget_alert": budget_alert,
        "essential_monthly_income": essential_summary["monthly_income"],
        "essential_monthly_reserve": essential_summary["monthly_reserve"],
        "essential_remaining": essential_summary["remaining_after_essentials"],
        "essential_count": essential_summary["essential_count"],
        "active_nav": "overview",
    }
    return render(request, "expenses/home.html", context)


@login_required
def notifications(request):
    today = timezone.localdate()
    month_start = _month_start(today.year, today.month)
    next_month_start = _month_start(today.year, today.month, 1)
    week_start = today - timedelta(days=today.weekday())
    weekly_spent = Expense.objects.filter(
        owner=request.user,
        transaction_type=Expense.EXPENSE,
        date__gte=week_start,
        date__lte=today,
    ).aggregate(total=Sum("amount"))["total"] or Decimal("0")
    monthly_spent = Expense.objects.filter(
        owner=request.user,
        transaction_type=Expense.EXPENSE,
        date__gte=month_start,
        date__lt=next_month_start,
    ).aggregate(total=Sum("amount"))["total"] or Decimal("0")
    saved_budget = MonthlyBudget.objects.filter(
        owner=request.user,
        month=month_start,
    ).first()
    monthly_budget = saved_budget.amount if saved_budget else MONTHLY_BUDGET
    weekly_guide = (monthly_budget / Decimal("4")).quantize(Decimal("0.01"))
    essential_summary = _essential_plan_summary(request.user, month_start, today)
    alerts = _financial_attention_items(
        request.user,
        today,
        monthly_spent,
        weekly_spent,
        monthly_budget,
        essential_summary,
    )

    return render(request, "expenses/notifications.html", {
        "demo_mode": settings.SPENDLY_DEMO_MODE,
        "alerts": alerts,
        "weekly_spent": weekly_spent,
        "weekly_guide": weekly_guide,
        "monthly_budget": monthly_budget,
        "monthly_remaining": max(monthly_budget - monthly_spent, Decimal("0")),
        "essential_monthly_income": essential_summary["monthly_income"],
        "essential_monthly_reserve": essential_summary["monthly_reserve"],
        "essential_remaining": essential_summary["remaining_after_essentials"],
        "active_nav": "notifications",
    })


@login_required
def essential_expenses(request):
    month_start = _month_start(
        timezone.localdate().year,
        timezone.localdate().month,
    )
    plan = EssentialPlan.objects.filter(owner=request.user).first()
    income_form = EssentialPlanForm(
        request.POST if request.method == "POST" and request.POST.get("action") == "income" else None,
        instance=plan,
        initial={"monthly_income": Decimal("90000.00")},
    )
    expense_form = EssentialExpenseForm(
        request.POST if request.method == "POST" and request.POST.get("action") == "add" else None,
    )

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "income" and income_form.is_valid():
            saved_plan = income_form.save(commit=False)
            saved_plan.owner = request.user
            saved_plan.save()
            messages.success(request, "Monthly income updated.")
            return redirect("essential_expenses")
        if action == "add" and expense_form.is_valid():
            essential = expense_form.save(commit=False)
            essential.owner = request.user
            essential.save()
            messages.success(request, f"{essential.name} added to this month's priority plan.")
            return redirect("essential_expenses")
        if action in {"cover", "uncover", "delete"}:
            essential = get_object_or_404(
                EssentialExpense,
                pk=request.POST.get("essential_id"),
                owner=request.user,
            )
            if action == "cover":
                EssentialExpenseCoverage.objects.get_or_create(
                    essential_expense=essential,
                    month=month_start,
                )
                messages.success(request, f"{essential.name} marked as covered for this month.")
            elif action == "uncover":
                EssentialExpenseCoverage.objects.filter(
                    essential_expense=essential,
                    month=month_start,
                ).delete()
                messages.success(request, f"{essential.name} marked as not covered yet.")
            else:
                essential.delete()
                messages.success(request, "Priority expense removed.")
            return redirect("essential_expenses")

    summary = _essential_plan_summary(request.user, month_start)
    return render(request, "expenses/essentials.html", {
        **summary,
        "income_form": income_form,
        "expense_form": expense_form,
        "month_label": month_start.strftime("%B %Y"),
        "active_nav": "essentials",
    })


def _transaction_form_context(request, form):
    return {
        "form": form,
        "categories": _category_suggestions(request.user),
        "payment_methods": sorted(
            set(DEFAULT_PAYMENT_METHODS)
            | set(PaymentMethod.objects.filter(owner=request.user).values_list("name", flat=True))
        ),
    }


def _save_transaction_form(request, form, instance=None):
    if form.is_valid():
        transaction_record = form.save(commit=False)
        transaction_record.owner = request.user
        transaction_record.title = transaction_record.category
        transaction_record.save()
        _save_category_and_method(
            request.user,
            transaction_record.category,
            transaction_record.transaction_type,
            transaction_record.payment_method,
        )
        return redirect("view_expenses")
    return render(request, "expenses/transaction_form.html", {
        **_transaction_form_context(request, form),
        "editing": instance is not None,
    })


@login_required
def add_expense(request):
    form = TransactionForm(request.POST or None, owner=request.user)
    if request.method == "POST":
        return _save_transaction_form(request, form)
    return render(request, "expenses/transaction_form.html", {
        **_transaction_form_context(request, form),
        "editing": False,
    })


@login_required
def edit_expense(request, expense_id):
    expense = get_object_or_404(Expense, pk=expense_id, owner=request.user)
    form = TransactionForm(request.POST or None, instance=expense, owner=request.user)
    if request.method == "POST":
        return _save_transaction_form(request, form, instance=expense)
    return render(request, "expenses/transaction_form.html", {
        **_transaction_form_context(request, form),
        "editing": True,
    })


def _filtered_transactions(request):
    transactions = Expense.objects.filter(owner=request.user)
    query = request.GET.get("q", "").strip()
    transaction_type = request.GET.get("type", "").strip()
    category = request.GET.get("category", "").strip()
    method = request.GET.get("method", "").strip()
    date_from = request.GET.get("from", "").strip()
    date_to = request.GET.get("to", "").strip()
    if query:
        transactions = transactions.filter(
            Q(title__icontains=query) | Q(category__icontains=query) | Q(description__icontains=query)
        )
    if transaction_type in (Expense.EXPENSE, Expense.INCOME):
        transactions = transactions.filter(transaction_type=transaction_type)
    if category:
        transactions = transactions.filter(category__iexact=category)
    if method:
        transactions = transactions.filter(payment_method__iexact=method)
    try:
        parsed_from = datetime.strptime(date_from, "%Y-%m-%d").date() if date_from else None
        parsed_to = datetime.strptime(date_to, "%Y-%m-%d").date() if date_to else None
    except ValueError:
        return None, "Enter valid start and end dates."
    if parsed_from and parsed_to and parsed_from > parsed_to:
        return None, "The start date must be on or before the end date."
    if parsed_from:
        transactions = transactions.filter(date__gte=parsed_from)
    if parsed_to:
        transactions = transactions.filter(date__lte=parsed_to)

    sort_options = {
        "newest": ("-date", "-id"),
        "oldest": ("date", "id"),
        "amount_high": ("-amount", "-date"),
        "amount_low": ("amount", "-date"),
        "name": ("title", "date"),
    }
    sort = request.GET.get("sort", "newest")
    if sort not in sort_options:
        sort = "newest"
    return transactions.order_by(*sort_options[sort]), None


@login_required
def view_expenses(request):
    expenses, error = _filtered_transactions(request)
    if error:
        expenses = Expense.objects.none()
    page = Paginator(expenses, 20).get_page(request.GET.get("page"))
    categories = sorted(set(
        _category_suggestions(request.user)
        + list(Expense.objects.filter(owner=request.user).values_list("category", flat=True).distinct())
    ), key=str.lower)
    payment_methods = sorted(
        set(DEFAULT_PAYMENT_METHODS)
        | set(PaymentMethod.objects.filter(owner=request.user).values_list("name", flat=True))
    )
    return render(request, "expenses/view_expenses.html", {
        "expenses": page.object_list,
        "page_obj": page,
        "categories": categories,
        "payment_methods": payment_methods,
        "selected_category": request.GET.get("category", ""),
        "selected_type": request.GET.get("type", ""),
        "selected_method": request.GET.get("method", ""),
        "selected_sort": request.GET.get("sort", "newest"),
        "search_query": request.GET.get("q", ""),
        "date_from": request.GET.get("from", ""),
        "date_to": request.GET.get("to", ""),
        "filter_error": error,
        "result_count": page.paginator.count,
        "active_nav": "expenses",
    })


@login_required
def expense_calendar(request):
    month_start, _ = _selected_month(request)
    next_month_start = _month_start(month_start.year, month_start.month, 1)
    month_end = next_month_start - timedelta(days=1)
    today = timezone.localdate()
    daily_totals = {
        row["date"]: row
        for row in Expense.objects.filter(
            owner=request.user,
            transaction_type=Expense.EXPENSE,
            date__gte=month_start,
            date__lt=next_month_start,
        ).order_by().values("date").annotate(total=Sum("amount"), count=Count("id"))
    }

    cells = [None] * month_start.weekday()
    for day_number in range(1, month_end.day + 1):
        day_date = date(month_start.year, month_start.month, day_number)
        row = daily_totals.get(day_date, {})
        day_total = row.get("total", Decimal("0"))
        cells.append({
            "day": day_number,
            "date": day_date,
            "amount": day_total,
            "count": row.get("count", 0),
            "is_today": day_date == today,
            "expenses_url": (
                f"{reverse('view_expenses')}?type=expense&from={day_date:%Y-%m-%d}"
                f"&to={day_date:%Y-%m-%d}"
            ),
        })
    while len(cells) % 7:
        cells.append(None)

    weeks = []
    for index in range(0, len(cells), 7):
        days = cells[index:index + 7]
        weeks.append({
            "days": days,
            "total": sum(
                (day["amount"] for day in days if day is not None),
                Decimal("0"),
            ),
        })

    previous_month = _month_start(month_start.year, month_start.month, -1)
    return render(request, "expenses/calendar.html", {
        "month_start": month_start,
        "month_label": month_start.strftime("%B %Y"),
        "month_value": month_start.strftime("%Y-%m"),
        "previous_month": previous_month.strftime("%Y-%m"),
        "next_month": next_month_start.strftime("%Y-%m"),
        "month_total": sum(
            (row["total"] for row in daily_totals.values()),
            Decimal("0"),
        ),
        "spending_days": len(daily_totals),
        "weekdays": ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"),
        "weeks": weeks,
        "active_nav": "expenses",
    })


@login_required
def delete_expense(request, expense_id):
    if request.method == "POST":
        expense = get_object_or_404(Expense, id=expense_id, owner=request.user)
        expense.delete()
    return redirect("view_expenses")


@login_required
def finance_settings(request):
    today_month = _month_start(timezone.localdate().year, timezone.localdate().month)
    month = today_month
    raw_month = request.GET.get("month", "")
    if raw_month:
        try:
            parsed_month = datetime.strptime(raw_month, "%Y-%m").date()
            month = _month_start(parsed_month.year, parsed_month.month)
        except ValueError:
            pass
    budget = MonthlyBudget.objects.filter(owner=request.user, month=month).first()
    if budget is None:
        budget = MonthlyBudget(owner=request.user, month=month, amount=MONTHLY_BUDGET)
    budget_form = MonthlyBudgetForm(instance=budget)
    category_form = CategoryForm()
    payment_form = PaymentMethodForm()
    notice = ""
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "budget":
            budget_form = MonthlyBudgetForm(request.POST, instance=budget)
            if budget_form.is_valid():
                saved_budget = budget_form.save(commit=False)
                saved_budget.owner = request.user
                saved_budget.month = month
                saved_budget.save()
                notice = "Monthly budget updated."
        elif action == "category":
            category_form = CategoryForm(request.POST)
            if category_form.is_valid():
                category = category_form.save(commit=False)
                category.owner = request.user
                try:
                    with transaction.atomic():
                        category.save()
                except IntegrityError:
                    category_form.add_error("name", "That category already exists.")
                else:
                    notice = "Category added."
        elif action == "payment":
            payment_form = PaymentMethodForm(request.POST)
            if payment_form.is_valid():
                method = payment_form.save(commit=False)
                method.owner = request.user
                try:
                    with transaction.atomic():
                        method.save()
                except IntegrityError:
                    payment_form.add_error("name", "That payment method already exists.")
                else:
                    notice = "Payment method added."
        elif action == "delete_category":
            Category.objects.filter(owner=request.user, pk=request.POST.get("category_id")).delete()
            notice = "Category removed."
        elif action == "delete_payment":
            PaymentMethod.objects.filter(owner=request.user, pk=request.POST.get("payment_id")).delete()
            notice = "Payment method removed."
    return render(request, "expenses/settings.html", {
        "budget": budget,
        "budget_form": budget_form,
        "category_form": category_form,
        "payment_form": payment_form,
        "categories": Category.objects.filter(owner=request.user),
        "payment_methods": PaymentMethod.objects.filter(owner=request.user),
        "month": month,
        "notice": notice,
        "active_nav": "settings",
    })


def _advance_due_date(bill, due_date):
    if bill.frequency == RecurringBill.WEEKLY:
        return due_date + timedelta(days=7)
    if bill.frequency == RecurringBill.YEARLY:
        try:
            return due_date.replace(year=due_date.year + 1)
        except ValueError:
            return due_date.replace(year=due_date.year + 1, day=28)
    next_month = _month_start(due_date.year, due_date.month, 1)
    final_day = calendar.monthrange(next_month.year, next_month.month)[1]
    return next_month.replace(day=min(due_date.day, final_day))


@login_required
def recurring_bills(request):
    form = RecurringBillForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        bill = form.save(commit=False)
        bill.owner = request.user
        bill.save()
        _save_category_and_method(request.user, bill.category, bill.transaction_type, bill.payment_method)
        return redirect("recurring_bills")
    today = timezone.localdate()
    bills = RecurringBill.objects.filter(owner=request.user)
    return render(request, "expenses/recurring.html", {
        **_transaction_form_context(request, form),
        "bills": bills,
        "today": today,
        "overdue_count": bills.filter(is_active=True, next_due__lt=today).count(),
        "due_soon_count": bills.filter(is_active=True, next_due__gte=today, next_due__lte=today + timedelta(days=7)).count(),
        "active_nav": "recurring",
    })


@login_required
def recurring_bill_action(request, bill_id, action):
    if request.method != "POST":
        return redirect("recurring_bills")
    bill = get_object_or_404(RecurringBill, pk=bill_id, owner=request.user)
    if action == "pay":
        due_date = bill.next_due
        with transaction.atomic():
            Expense.objects.create(
                owner=request.user,
                title=bill.title,
                category=bill.category,
                amount=bill.amount,
                date=timezone.localdate(),
                description=f"Recurring {bill.get_frequency_display().lower()} transaction",
                transaction_type=bill.transaction_type,
                payment_method=bill.payment_method,
                recurring_bill=bill,
            )
            next_due = _advance_due_date(bill, due_date)
            today = timezone.localdate()
            while next_due <= today:
                next_due = _advance_due_date(bill, next_due)
            bill.next_due = next_due
            bill.save(update_fields=("next_due",))
    elif action == "toggle":
        bill.is_active = not bill.is_active
        bill.save(update_fields=("is_active",))
    elif action == "delete":
        bill.delete()
    return redirect("recurring_bills")


@login_required
def savings_goals(request):
    form = SavingsGoalForm(request.POST or None)
    if request.method == "POST" and request.POST.get("action") == "create" and form.is_valid():
        goal = form.save(commit=False)
        goal.owner = request.user
        goal.save()
        return redirect("savings_goals")
    goals = SavingsGoal.objects.filter(owner=request.user)
    goal_rows = [{
        "goal": goal,
        "percentage": min(round(float(goal.saved_amount / goal.target_amount * 100), 1), 100),
        "remaining": max(goal.target_amount - goal.saved_amount, Decimal("0")),
    } for goal in goals]
    return render(request, "expenses/goals.html", {
        "form": form,
        "goals": goal_rows,
        "active_nav": "goals",
    })


@login_required
def savings_goal_action(request, goal_id, action):
    if request.method != "POST":
        return redirect("savings_goals")
    goal = get_object_or_404(SavingsGoal, pk=goal_id, owner=request.user)
    if action == "contribute":
        try:
            contribution = Decimal(request.POST.get("amount", ""))
        except InvalidOperation:
            return HttpResponseBadRequest("Enter a valid contribution amount.")
        if not contribution.is_finite() or contribution <= 0:
            return HttpResponseBadRequest("Contribution must be greater than zero.")
        goal.saved_amount = min(goal.saved_amount + contribution, goal.target_amount)
        goal.save(update_fields=("saved_amount",))
    elif action == "delete":
        goal.delete()
    return redirect("savings_goals")


def _report_transactions(request):
    transactions, error = _filtered_transactions(request)
    if error:
        return None, error
    return transactions, None


@login_required
def export_excel(request):
    transactions, error = _report_transactions(request)
    if error:
        return HttpResponseBadRequest(error)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Expenses"
    sheet.append(("Date", "Description", "Type", "Category", "Payment method", "Amount (INR)"))
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="2F7957")
    for record in transactions:
        sheet.append((
            record.date,
            _excel_safe(record.title),
            _excel_safe(record.get_transaction_type_display()),
            _excel_safe(record.category),
            _excel_safe(record.payment_method),
            float(record.amount),
        ))
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for column, width in {"A": 15, "B": 32, "C": 14, "D": 20, "E": 22, "F": 20}.items():
        sheet.column_dimensions[column].width = width
    output = BytesIO()
    workbook.save(output)
    response = HttpResponse(
        output.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = 'attachment; filename="spendly-transactions.xlsx"'
    return response


@login_required
def export_pdf(request):
    transactions, error = _report_transactions(request)
    if error:
        return HttpResponseBadRequest(error)
    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=landscape(A4),
        rightMargin=28,
        leftMargin=28,
        topMargin=30,
        bottomMargin=28,
    )
    styles = getSampleStyleSheet()
    pdf_font = "Helvetica"
    pdf_bold_font = "Helvetica-Bold"
    font_candidates = (
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    )
    bold_candidates = (
        Path("C:/Windows/Fonts/arialbd.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    )
    regular_font = next((font for font in font_candidates if font.is_file()), None)
    bold_font = next((font for font in bold_candidates if font.is_file()), None)
    if regular_font and bold_font:
        pdfmetrics.registerFont(TTFont("SpendlyUnicode", str(regular_font)))
        pdfmetrics.registerFont(TTFont("SpendlyUnicode-Bold", str(bold_font)))
        pdf_font = "SpendlyUnicode"
        pdf_bold_font = "SpendlyUnicode-Bold"
        styles["Title"].fontName = pdf_bold_font
        styles["Normal"].fontName = pdf_font
        styles["BodyText"].fontName = pdf_font
    elements = [
        Paragraph("Spendly — Expense report", styles["Title"]),
        Paragraph(f"Prepared for {escape(request.user.get_full_name() or request.user.username)}", styles["Normal"]),
        Spacer(1, 14),
    ]
    rows = [["Date", "Description", "Type", "Category", "Payment method", "Amount (INR)"]]
    records = list(transactions)
    income_total = Decimal("0")
    expense_total = Decimal("0")
    for record in records:
        rows.append([
            record.date.strftime("%d %b %Y"),
            Paragraph(escape(record.title), styles["BodyText"]),
            record.get_transaction_type_display(),
            Paragraph(escape(record.category), styles["BodyText"]),
            Paragraph(escape(record.payment_method), styles["BodyText"]),
            f"{'₹' if regular_font and bold_font else 'INR '}{record.amount:,.2f}",
        ])
        if record.transaction_type == Expense.INCOME:
            income_total += record.amount
        else:
            expense_total += record.amount
    currency_prefix = "₹" if regular_font and bold_font else "INR "
    rows.append(["", "Totals", "", "", "Income", f"{currency_prefix}{income_total:,.2f}"])
    rows.append(["", "", "", "", "Expenses", f"{currency_prefix}{expense_total:,.2f}"])
    table = Table(rows, colWidths=(75, 190, 65, 110, 110, 100), repeatRows=1)
    table_styles = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2F7957")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), pdf_bold_font),
        ("FONTNAME", (0, 1), (-1, -1), pdf_font),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), .35, colors.HexColor("#DDE6DF")),
        ("ALIGN", (-1, 1), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]
    if records:
        table_styles.append(("ROWBACKGROUNDS", (0, 1), (-1, len(records)), (colors.white, colors.HexColor("#F4F8F5"))))
    table.setStyle(TableStyle(table_styles))
    elements.append(table)
    document.build(elements)
    response = HttpResponse(output.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="spendly-transactions.pdf"'
    return response


def _excel_safe(value):
    value = str(value)
    if value.startswith(("=", "+", "-", "@")):
        return "'" + value
    return value
