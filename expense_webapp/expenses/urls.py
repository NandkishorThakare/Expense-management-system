from django.urls import path
from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("add/", views.add_expense, name="add_expense"),
    path("all/", views.view_expenses, name="view_expenses"),
    path("calendar/", views.expense_calendar, name="expense_calendar"),
    path("essentials/", views.essential_expenses, name="essential_expenses"),
    path("<int:expense_id>/edit/", views.edit_expense, name="edit_expense"),
    path("<int:expense_id>/delete/", views.delete_expense, name="delete_expense"),
    path("settings/", views.finance_settings, name="finance_settings"),
    path("notifications/", views.notifications, name="notifications"),
    path("recurring/", views.recurring_bills, name="recurring_bills"),
    path("recurring/<int:bill_id>/<str:action>/", views.recurring_bill_action, name="recurring_bill_action"),
    path("goals/", views.savings_goals, name="savings_goals"),
    path("goals/<int:goal_id>/<str:action>/", views.savings_goal_action, name="savings_goal_action"),
    path("reports/excel/", views.export_excel, name="export_excel"),
    path("reports/pdf/", views.export_pdf, name="export_pdf"),
]