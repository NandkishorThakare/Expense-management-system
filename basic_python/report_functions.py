import json
from datetime import datetime

def calculate_total(expenses):
    total = sum(expense["amount"] for expense in expenses)
    print("Total expenses:", total)
    return total

def count_expenses(expenses):
    total_count = len(expenses)
    print("Total number of expenses:", total_count)
    
def average_expense(expenses):

    if not expenses:
        print("No expenses available.")
        return
    
def highest_expense(expenses):

    if not expenses:
        print("No expenses available.")
        return
    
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
    
    
def delete_expense(expenses):
    if not expenses:
        print("No expenses available to delete.")
        return