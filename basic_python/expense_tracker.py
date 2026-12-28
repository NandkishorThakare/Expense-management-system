import json
from datetime import datetime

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

    for expense in expenses:
        print("------------------")
        print("Category:", expense["category"])
        print("Description:", expense["description"])
        print("Amount:", expense["amount"])


def calculate_total(expenses):
    total = sum(expense["amount"] for expense in expenses)
    print("Total expenses:", total)
    return total

def show_budget_status(expenses, budget):
    total = calculate_total(expenses)

    print("Your budget:", budget)
    print("Your expenses:", total)

    if total > budget:
        print("Warning: You exceeded your budget!")
    else:
        print("You are within your budget.")


def count_expenses(expenses):
    total_count = len(expenses)
    print("Total number of expenses:", total_count)
    
    # FUNCTION 6: Calculate average expense

def average_expense(expenses):

    if not expenses:
        print("No expenses available.")
        return

    total = 0

    for expense in expenses:

        total += expense["amount"]

    count = len(expenses)

    average = total / count

    print("Average expense:", round(average, 2))
    
    # FUNCTION 7: Find highest expense

def highest_expense(expenses):

    if not expenses:
        print("No expenses available.")
        return

    highest = expenses[0]

    for expense in expenses:

        if expense["amount"] > highest["amount"]:

            highest = expense

    print("Highest expense category:", highest["category"])
    print("Highest expense amount:", highest["amount"])
    
    lowest = expenses[0]

    for expense in expenses:
        if expense["amount"] < lowest["amount"]:
            lowest = expense

    print("Lowest expense category:", lowest["category"])
    print("Lowest expense amount:", lowest["amount"])

def category_report(expenses):
    totals = {}

    for expense in expenses:
        category = expense["category"]
        totals[category] = totals.get(category, 0) + expense["amount"]

    if not totals:
        print("No expenses available.")
        return

    print("===== CATEGORY REPORT =====")
    for category, total in totals.items():
        print(category + ":", total)
        
        
def save_expenses(expenses):
         with open("expenses.json", "w") as file:
          json.dump(expenses, file, indent=4)

         print("Expenses saved successfully!")
    
def load_expenses():
    try:
        with open("expenses.json", "r") as file:
            expenses = json.load(file)

        return expenses

    except FileNotFoundError:
        return []
    
    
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

    
    
def edit_expense(expenses):
    if not expenses:
        print("No expenses available to edit.")
        return

    view_expenses(expenses)

    try:
        index = int(input("Enter expense number to edit: "))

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

    except ValueError:
        print("Please enter a valid number.")
        
        
def delete_expense(expenses):
    if not expenses:
        print("No expenses available to delete.")
        return

    view_expenses(expenses)

    try:
        index = int(input("Enter expense number to delete: "))

        if index < 1 or index > len(expenses):
            print("Invalid expense number.")
            return

        deleted_expense = expenses.pop(index - 1)

        print("Deleted expense:", deleted_expense)

    except ValueError:
        print("Please enter a valid number.")
        
        
        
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

            if category in category_totals:
                category_totals[category] += amount
            else:
                category_totals[category] = amount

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

            if category in category_totals:
                category_totals[category] += expense["amount"]
            else:
                category_totals[category] = expense["amount"]

    if not category_totals:
        print("No expenses found for this month.")
        return

    highest_category = max(
        category_totals,
        key=category_totals.get
    )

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





def main():
    expenses = load_expenses()

    while True:
        print("\n===== EXPENSE TRACKER =====")
        print("1. Add Expense")
        print("2. View Expenses")
        print("3. Calculate Total")
        print("4. Category Report")
        print("5. Count Expenses")
        print("6. Average Expense")
        print("7. Highest Expense")
        print("8. Check Budget")
        print("9. Edit Expense")
        print("10. Delete Expense") 
        print("11. Search Expenses")
        print("12. Monthly Expense Report")
        print("13. Exit")
        
        

        choice = input("Enter your choice: ")

        if choice == "1":
            add_expense(expenses)
            save_expenses(expenses)
        elif choice == "2":
            view_expenses(expenses)
        elif choice == "3":
            calculate_total(expenses)
        elif choice == "4":
            category_report(expenses)
        elif choice == "5":
            count_expenses(expenses)
        elif choice == "6":
           average_expense(expenses)
        elif choice == "7":
            highest_expense(expenses)
            
        elif choice == "8":
         budget = float(input("Enter your monthly budget: "))
         show_budget_status(expenses, budget)
         
        elif choice == "9":
          edit_expense(expenses)
          save_expenses(expenses)

        elif choice == "10":
         delete_expense(expenses)
         save_expenses(expenses)
         
        elif choice == "11":
         search_expenses(expenses)
         
        elif choice == "12":
         monthly_report(expenses)
        
        elif choice == "13":
            print("Goodbye!")
            break


if __name__ == "__main__":
    main()
