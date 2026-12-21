from django import forms
from django.utils import timezone

from .models import (
    Category,
    EssentialExpense,
    EssentialPlan,
    Expense,
    MonthlyBudget,
    PaymentMethod,
    RecurringBill,
    SavingsGoal,
)


class TransactionForm(forms.ModelForm):
    category = forms.ChoiceField(
        choices=(("", "Choose a category"), ("__new__", "＋ Add a new category")),
    )
    new_category = forms.CharField(
        max_length=50,
        required=False,
        label="New category name",
        widget=forms.TextInput(attrs={"placeholder": "e.g. Groceries"}),
    )

    def __init__(self, *args, owner=None, **kwargs):
        super().__init__(*args, **kwargs)
        category_names = set()
        if owner is not None:
            category_names.update(
                owner.finance_categories.values_list("name", flat=True)
            )
            category_names.update(
                owner.expenses.values_list("category", flat=True).distinct()
            )
        current_category = getattr(self.instance, "category", "")
        if current_category:
            category_names.add(current_category)
        self.fields["category"].choices = [
            ("", "Choose a category"),
            *[(name, name) for name in sorted(category_names, key=str.casefold)],
            ("__new__", "＋ Add a new category"),
        ]
        if not self.instance.pk:
            self.fields["date"].help_text = (
                "Today's date is filled in automatically. Change it only when "
                "entering an older expense."
            )
            if not self.is_bound:
                self.initial.setdefault("date", timezone.localdate())

    class Meta:
        model = Expense
        fields = (
            "transaction_type",
            "amount",
            "date",
            "category",
            "new_category",
            "payment_method",
            "description",
        )
        widgets = {
            "transaction_type": forms.Select(),
            "amount": forms.NumberInput(attrs={"min": "0.01", "step": "0.01", "placeholder": "0.00"}),
            "date": forms.DateInput(attrs={"type": "date"}),
            "payment_method": forms.TextInput(attrs={"list": "payment-options", "placeholder": "e.g. UPI"}),
            "description": forms.Textarea(attrs={"rows": 3, "placeholder": "Add a note (optional)"}),
        }

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get("category") == "__new__":
            new_category = cleaned_data.get("new_category", "").strip()
            if new_category:
                cleaned_data["category"] = new_category
            else:
                self.add_error("new_category", "Enter the name for your new category.")
        return cleaned_data

    def clean_amount(self):
        amount = self.cleaned_data["amount"]
        if amount <= 0:
            raise forms.ValidationError("Amount must be greater than zero.")
        return amount

    def clean_payment_method(self):
        method = self.cleaned_data["payment_method"].strip()
        if not method:
            raise forms.ValidationError("Enter a payment method.")
        return method


class MonthlyBudgetForm(forms.ModelForm):
    class Meta:
        model = MonthlyBudget
        fields = ("amount",)
        widgets = {"amount": forms.NumberInput(attrs={"min": "0.01", "step": "0.01", "placeholder": "50000"})}

    def clean_amount(self):
        amount = self.cleaned_data["amount"]
        if amount <= 0:
            raise forms.ValidationError("Budget must be greater than zero.")
        return amount


class EssentialPlanForm(forms.ModelForm):
    class Meta:
        model = EssentialPlan
        fields = ("monthly_income",)
        labels = {"monthly_income": "Monthly take-home income (INR)"}
        widgets = {
            "monthly_income": forms.NumberInput(
                attrs={"min": "0.01", "step": "0.01", "placeholder": "90000"}
            ),
        }

    def clean_monthly_income(self):
        income = self.cleaned_data["monthly_income"]
        if income <= 0:
            raise forms.ValidationError("Monthly income must be greater than zero.")
        return income


class EssentialExpenseForm(forms.ModelForm):
    class Meta:
        model = EssentialExpense
        fields = ("name", "monthly_amount", "reminder_day")
        labels = {
            "name": "Bill or responsibility",
            "monthly_amount": "Set aside each month (INR)",
            "reminder_day": "Remind me on day of each month (optional)",
        }
        help_texts = {
            "monthly_amount": "For annual insurance, enter the monthly amount you want to reserve.",
            "reminder_day": "Spendly reminds you in Notifications when this date is near or overdue.",
        }
        widgets = {
            "name": forms.TextInput(
                attrs={"placeholder": "e.g. Electricity, mobile, insurance, health"}
            ),
            "monthly_amount": forms.NumberInput(
                attrs={"min": "0.01", "step": "0.01", "placeholder": "0.00"}
            ),
            "reminder_day": forms.NumberInput(
                attrs={"min": "1", "max": "31", "placeholder": "e.g. 5"}
            ),
        }

    def clean_monthly_amount(self):
        amount = self.cleaned_data["monthly_amount"]
        if amount <= 0:
            raise forms.ValidationError("The monthly amount must be greater than zero.")
        return amount

    def clean_reminder_day(self):
        day = self.cleaned_data.get("reminder_day")
        if day is not None and not 1 <= day <= 31:
            raise forms.ValidationError("Choose a day from 1 to 31.")
        return day


class RecurringBillForm(forms.ModelForm):
    class Meta:
        model = RecurringBill
        fields = ("title", "transaction_type", "amount", "category", "payment_method", "frequency", "next_due")
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "e.g. Internet bill"}),
            "amount": forms.NumberInput(attrs={"min": "0.01", "step": "0.01", "placeholder": "0.00"}),
            "category": forms.TextInput(attrs={"list": "category-options", "placeholder": "e.g. Utilities"}),
            "payment_method": forms.TextInput(attrs={"list": "payment-options", "placeholder": "e.g. UPI"}),
            "next_due": forms.DateInput(attrs={"type": "date"}),
        }

    def clean_amount(self):
        amount = self.cleaned_data["amount"]
        if amount <= 0:
            raise forms.ValidationError("Amount must be greater than zero.")
        return amount


class SavingsGoalForm(forms.ModelForm):
    class Meta:
        model = SavingsGoal
        fields = ("title", "target_amount", "saved_amount", "target_date")
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "e.g. Emergency fund"}),
            "target_amount": forms.NumberInput(attrs={"min": "0.01", "step": "0.01", "placeholder": "100000"}),
            "saved_amount": forms.NumberInput(attrs={"min": "0", "step": "0.01", "placeholder": "0"}),
            "target_date": forms.DateInput(attrs={"type": "date"}),
        }

    def clean(self):
        cleaned_data = super().clean()
        target = cleaned_data.get("target_amount")
        saved = cleaned_data.get("saved_amount")
        if target is not None and target <= 0:
            self.add_error("target_amount", "Your target must be greater than zero.")
        if target is not None and saved is not None and saved > target:
            self.add_error("saved_amount", "Saved amount cannot be greater than the target.")
        return cleaned_data


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ("name", "transaction_type")
        widgets = {"name": forms.TextInput(attrs={"placeholder": "e.g. Pet care"})}

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if not name:
            raise forms.ValidationError("Category name is required.")
        return name


class PaymentMethodForm(forms.ModelForm):
    class Meta:
        model = PaymentMethod
        fields = ("name",)
        widgets = {"name": forms.TextInput(attrs={"placeholder": "e.g. UPI"})}

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if not name:
            raise forms.ValidationError("Payment method is required.")
        return name
