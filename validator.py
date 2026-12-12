
import math
import re
from datetime import datetime


def validate_invoice(invoice):
    if not isinstance(invoice, dict):
        return False, ["Invoice must be a dictionary"]

    errors = []

    required_fields = [
        "invoice_id",
        "customer_name",
        "customer_email",
        "amount",
        "currency",
        "due_date",
        "payment_status"
    ]

    for field in required_fields:
        if field not in invoice or invoice[field] is None:
            errors.append(f"Missing field: {field}")

    if errors:
        return False, errors

    if not str(invoice["invoice_id"]).strip():
        errors.append("Invoice ID cannot be empty")

    if not str(invoice["customer_name"]).strip():
        errors.append("Customer name cannot be empty")

    if not isinstance(invoice["currency"], str) or not invoice["currency"].strip():
        errors.append("Currency cannot be empty")

    email_pattern = r"[\w\.-]+@[\w\.-]+\.\w+"

    if not isinstance(invoice["customer_email"], str) or not re.fullmatch(email_pattern, invoice["customer_email"]):
        errors.append("Invalid customer email")

    raw_amount = invoice["amount"]
    if isinstance(raw_amount, bool):
        errors.append("Invalid invoice amount")
    else:
        try:
            amount = float(raw_amount)

            if math.isnan(amount) or math.isinf(amount):
                errors.append("Invalid invoice amount")
            elif amount <= 0:
                errors.append("Invoice amount must be greater than zero")

        except (ValueError, TypeError):
            errors.append("Invalid invoice amount")

    try:
        datetime.strptime(invoice["due_date"], "%Y-%m-%d")

    except (ValueError, TypeError):
        errors.append("Invalid due date format")

    valid_statuses = ["paid", "unpaid", "pending"]

    if not isinstance(invoice["payment_status"], str) or invoice["payment_status"].lower() not in valid_statuses:
        errors.append("Invalid payment status")

    return len(errors) == 0, errors
