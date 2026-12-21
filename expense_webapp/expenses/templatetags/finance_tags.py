from decimal import Decimal, InvalidOperation

from django import template

register = template.Library()


@register.filter
def inr(value):
    try:
        amount = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        return "₹0.00"

    sign = "-" if amount < 0 else ""
    whole, fractional = f"{abs(amount):.2f}".split(".")
    if len(whole) > 3:
        last_three = whole[-3:]
        leading = whole[:-3]
        groups = []
        while leading:
            groups.insert(0, leading[-2:])
            leading = leading[:-2]
        whole = ",".join(groups + [last_three])
    return f"{sign}₹{whole}.{fractional}"
