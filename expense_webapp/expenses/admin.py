from django.contrib import admin

from .models import Category, Expense, MonthlyBudget, PaymentMethod, RecurringBill, SavingsGoal


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "transaction_type", "category", "amount", "date")
    list_filter = ("transaction_type", "category", "date")
    search_fields = ("title", "owner__username", "description")


@admin.register(RecurringBill)
class RecurringBillAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "amount", "frequency", "next_due", "is_active")
    list_filter = ("frequency", "is_active", "transaction_type")
    search_fields = ("title", "owner__username")


@admin.register(SavingsGoal)
class SavingsGoalAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "saved_amount", "target_amount", "target_date")
    search_fields = ("title", "owner__username")


admin.site.register((Category, MonthlyBudget, PaymentMethod))
