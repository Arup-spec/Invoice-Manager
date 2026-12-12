import math
import re
from datetime import datetime


EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CURRENCY_PATTERN = re.compile(r"^[A-Za-z]{3}$")


def _validate_email(email):
    if not isinstance(email, str):
        return False
    cleaned = email.strip()
    if not EMAIL_PATTERN.fullmatch(cleaned):
        return False
    local, domain = cleaned.split("@", 1)
    if ".." in local or ".." in domain:
        return False
    if local.startswith(".") or local.endswith(".") or domain.startswith("-") or domain.endswith("-"):
        return False
    return True


def _validate_positive_amount(raw_amount):
    if isinstance(raw_amount, bool):
        return False, "Invalid invoice amount"
    try:
        amount = float(raw_amount)
    except (ValueError, TypeError):
        return False, "Invalid invoice amount"
    if math.isnan(amount) or math.isinf(amount):
        return False, "Invalid invoice amount"
    if amount <= 0:
        return False, "Invoice amount must be greater than zero"
    return True, None


def _validate_iso_date(value):
    if not isinstance(value, str) or not DATE_PATTERN.fullmatch(value):
        return False
    try:
        datetime.strptime(value, "%Y-%m-%d")
        return True
    except ValueError:
        return False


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
        "payment_status",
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

    if not isinstance(invoice["currency"], str) or not CURRENCY_PATTERN.fullmatch(invoice["currency"].strip()):
        errors.append("Currency must be a valid 3-letter code (e.g. INR, USD)")

    if not _validate_email(invoice["customer_email"]):
        errors.append("Invalid customer email")

    amount_ok, amount_err = _validate_positive_amount(invoice["amount"])
    if not amount_ok:
        errors.append(amount_err)

    if not _validate_iso_date(invoice["due_date"]):
        errors.append("Invalid due date format")

    valid_statuses = ["paid", "unpaid", "pending"]

    if not isinstance(invoice["payment_status"], str) or invoice["payment_status"].lower() not in valid_statuses:
        errors.append("Invalid payment status")

    return len(errors) == 0, errors


def validate_recurring_schedule(schedule):
    """Validate recurring schedule fields using shared invoice validation rules."""
    if not isinstance(schedule, dict):
        return False, ["Schedule must be a dictionary"]

    probe = {
        "invoice_id": schedule.get("schedule_id", "REC-TMP"),
        "customer_name": schedule.get("customer_name"),
        "customer_email": schedule.get("customer_email"),
        "amount": schedule.get("amount"),
        "currency": schedule.get("currency", "INR"),
        "due_date": schedule.get("next_billing_date"),
        "payment_status": "unpaid",
    }
    _, errors = validate_invoice(probe)

    if schedule.get("frequency") not in ("Weekly", "Monthly", "Quarterly"):
        errors.append("Invalid billing frequency")

    if schedule.get("status", "active") not in ("active", "paused"):
        errors.append("Invalid schedule status")

    return len(errors) == 0, errors
