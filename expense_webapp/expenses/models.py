from django.conf import settings
from django.db import models


class Expense(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="expenses",
        null=True,
        blank=True,
    )
    EXPENSE = "expense"
    INCOME = "income"
    TRANSACTION_TYPES = (
        (EXPENSE, "Expense"),
        (INCOME, "Income"),
    )
    PAYMENT_METHODS = (
        ("UPI", "UPI"),
        ("Cash", "Cash"),
        ("Debit card", "Debit card"),
        ("Credit card", "Credit card"),
        ("Bank transfer", "Bank transfer"),
        ("Other", "Other"),
    )
    title = models.CharField(max_length=100)
    category = models.CharField(max_length=50)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    date = models.DateField()
    description = models.TextField(blank=True)
    transaction_type = models.CharField(
        max_length=10,
        choices=TRANSACTION_TYPES,
        default=EXPENSE,
    )
    payment_method = models.CharField(max_length=40, default="UPI")
    recurring_bill = models.ForeignKey(
        "RecurringBill",
        on_delete=models.SET_NULL,
        related_name="transactions",
        null=True,
        blank=True,
    )

    def __str__(self):
        return self.title


class Category(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="finance_categories")
    name = models.CharField(max_length=50)
    transaction_type = models.CharField(max_length=10, choices=Expense.TRANSACTION_TYPES, default=Expense.EXPENSE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("transaction_type", "name")
        constraints = [
            models.UniqueConstraint(
                fields=("owner", "name", "transaction_type"),
                name="unique_user_finance_category",
            ),
        ]

    def __str__(self):
        return f"{self.name} ({self.get_transaction_type_display()})"


class PaymentMethod(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="payment_methods")
    name = models.CharField(max_length=40)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("name",)
        constraints = [
            models.UniqueConstraint(fields=("owner", "name"), name="unique_user_payment_method"),
        ]

    def __str__(self):
        return self.name


class MonthlyBudget(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="monthly_budgets")
    month = models.DateField(help_text="First day of the budget month.")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-month",)
        constraints = [
            models.UniqueConstraint(fields=("owner", "month"), name="unique_user_monthly_budget"),
        ]

    def __str__(self):
        return f"{self.owner}: {self.month:%B %Y} budget"


class EssentialPlan(models.Model):
    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="essential_plan",
    )
    monthly_income = models.DecimalField(max_digits=12, decimal_places=2, default=90000)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.owner}: essential expense plan"


class EssentialExpense(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="essential_expenses",
    )
    name = models.CharField(max_length=100)
    monthly_amount = models.DecimalField(max_digits=12, decimal_places=2)
    reminder_day = models.PositiveSmallIntegerField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("reminder_day", "name", "id")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(reminder_day__isnull=True) | models.Q(reminder_day__gte=1, reminder_day__lte=31),
                name="essential_expense_reminder_day_valid",
            ),
        ]

    def __str__(self):
        return self.name


class EssentialExpenseCoverage(models.Model):
    essential_expense = models.ForeignKey(
        EssentialExpense,
        on_delete=models.CASCADE,
        related_name="monthly_coverages",
    )
    month = models.DateField(help_text="First day of the covered month.")
    covered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("month",)
        constraints = [
            models.UniqueConstraint(
                fields=("essential_expense", "month"),
                name="unique_essential_expense_monthly_coverage",
            ),
        ]

    def __str__(self):
        return f"{self.essential_expense} covered for {self.month:%B %Y}"


class RecurringBill(models.Model):
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    YEARLY = "yearly"
    FREQUENCIES = (
        (WEEKLY, "Weekly"),
        (MONTHLY, "Monthly"),
        (YEARLY, "Yearly"),
    )

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="recurring_bills")
    title = models.CharField(max_length=100)
    category = models.CharField(max_length=50)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    transaction_type = models.CharField(max_length=10, choices=Expense.TRANSACTION_TYPES, default=Expense.EXPENSE)
    payment_method = models.CharField(max_length=40, default="UPI")
    frequency = models.CharField(max_length=10, choices=FREQUENCIES, default=MONTHLY)
    next_due = models.DateField()
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("next_due", "title")

    def __str__(self):
        return self.title


class SavingsGoal(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="savings_goals")
    title = models.CharField(max_length=100)
    target_amount = models.DecimalField(max_digits=12, decimal_places=2)
    saved_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    target_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("target_date", "title")

    def __str__(self):
        return self.title