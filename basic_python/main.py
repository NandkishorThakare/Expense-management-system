
from expense_functions import (
    add_expense,
    view_expenses,
    edit_expense,
    delete_expense,
    search_expenses,
    monthly_report
)

from report_functions import calculate_total

from storage import save_expenses, load_expenses


def main():
    expenses = load_expenses()

    while True:
        print("\n===== EXPENSE MANAGEMENT SYSTEM =====")
        print("1. Add Expense")
        print("2. View Expenses")
        print("3. Calculate Total")
        print("4. Edit Expense")
        print("5. Delete Expense")
        print("6. Search Expenses")
        print("7. Monthly Report")
        print("8. Exit")

        choice = input("Enter your choice: ")

        if choice == "1":
            add_expense(expenses)
            save_expenses(expenses)

        elif choice == "2":
            view_expenses(expenses)

        elif choice == "3":
            total = calculate_total(expenses)
            print("Total expenses:", total)

        elif choice == "4":
            edit_expense(expenses)
            save_expenses(expenses)

        elif choice == "5":
            delete_expense(expenses)
            save_expenses(expenses)

        elif choice == "6":
            search_expenses(expenses)

        elif choice == "7":
            monthly_report(expenses)

        elif choice == "8":
            print("Thank you for using Expense Management System!")
            break

        else:
            print("Invalid choice. Try again.")


if __name__ == "__main__":
    main()
