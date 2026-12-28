from datetime import datetime


def get_valid_amount():
    while True:
        try:
            amount = float(input("Enter expense amount: "))
            if amount <= 0:
                print("Amount must be greater than zero.")
            else:
                return amount
        except ValueError:
            print("Please enter a valid numeric amount.")


def add_expense(expenses):
    category = input("Enter category: ")
    description = input("Enter description: ")
    amount = get_valid_amount()
    expense_date = input("Enter expense date (YYYY-MM-DD): ")

    try:
        datetime.strptime(expense_date, "%Y-%m-%d")
    except ValueError:
        print("Invalid date. Please use YYYY-MM-DD.")
        return

    expense = {
        "category": category,
        "description": description,
        "amount": amount,
        "date": expense_date
    }
    expenses.append(expense)
    print("Expense added successfully!")


def view_expenses(expenses):
    if not expenses:
        print("No expenses available.")
        return

    for index, expense in enumerate(expenses, start=1):
        print("------------------")
        print("Expense number:", index)
        print("Category:", expense["category"])
        print("Description:", expense["description"])
        print("Amount:", expense["amount"])
        print("Date:", expense.get("date", "Not available"))


def edit_expense(expenses):
    if not expenses:
        print("No expenses available to edit.")
        return

    view_expenses(expenses)

    try:
        index = int(input("Enter expense number to edit: "))
    except ValueError:
        print("Please enter a valid number.")
        return

    if index < 1 or index > len(expenses):
        print("Invalid expense number.")
        return

    selected_expense = expenses[index - 1]
    print("Current category:", selected_expense["category"])
    print("Current amount:", selected_expense["amount"])

    new_category = input("Enter new category: ")
    new_amount = get_valid_amount()

    selected_expense["category"] = new_category
    selected_expense["amount"] = new_amount

    print("Expense updated successfully!")


def delete_expense(expenses):
    if not expenses:
        print("No expenses available to delete.")
        return

    view_expenses(expenses)

    try:
        index = int(input("Enter expense number to delete: "))
    except ValueError:
        print("Please enter a valid number.")
        return

    if index < 1 or index > len(expenses):
        print("Invalid expense number.")
        return

    deleted_expense = expenses.pop(index - 1)
    print("Deleted expense:", deleted_expense)


def search_expenses(expenses):
    if not expenses:
        print("No expenses available.")
        return

    search_category = input("Enter category to search: ").strip().lower()
    found = False

    for expense in expenses:
        if expense["category"].lower() == search_category:
            print("Category:", expense["category"])
            print("Amount:", expense["amount"])
            print("Date:", expense.get("date", "Not available"))
            print("-------------------")
            found = True

    if not found:
        print("No expenses found in this category.")


def monthly_expense_total(expenses, month):
    total = 0

    for expense in expenses:
        expense_date = expense.get("date", "")
        if expense_date.startswith(month):
            total += expense["amount"]

    return total


def category_wise_report(expenses, month):
    category_totals = {}

    for expense in expenses:
        expense_date = expense.get("date", "")
        if expense_date.startswith(month):
            category = expense["category"]
            amount = expense["amount"]
            category_totals[category] = category_totals.get(category, 0) + amount

    if not category_totals:
        print("No expenses found for this month.")
        return

    print("\nCategory-wise Report")
    for category, amount in category_totals.items():
        print(category, ":", round(amount, 2))


def highest_spending_category(expenses, month):
    category_totals = {}

    for expense in expenses:
        expense_date = expense.get("date", "")
        if expense_date.startswith(month):
            category = expense["category"]
            category_totals[category] = (
                category_totals.get(category, 0) + expense["amount"]
            )

    if not category_totals:
        print("No expenses found for this month.")
        return

    highest_category = max(category_totals, key=category_totals.get)
    print("Highest spending category:", highest_category)
    print("Total spent:", category_totals[highest_category])


def monthly_report(expenses):
    month = input("Enter month (YYYY-MM): ")

    if len(month) != 7 or month[4] != "-":
        print("Please enter month in YYYY-MM format.")
        return

    try:
        datetime.strptime(month, "%Y-%m")
    except ValueError:
        print("Invalid month.")
        return

    print("\nMONTHLY EXPENSE REPORT")
    print("----------------------")
    total = monthly_expense_total(expenses, month)

    print("Month:", month)
    print("Total expenses:", round(total, 2))
    category_wise_report(expenses, month)
    highest_spending_category(expenses, month)
