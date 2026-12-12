
from datetime import datetime, date


def check_overdue(invoice, current_date=None):

    if current_date is None:
        current_date = date.today()
    elif isinstance(current_date, datetime):
        current_date = current_date.date()

    due_date = datetime.strptime(
        invoice["due_date"],
        "%Y-%m-%d"
    ).date()

    payment_status = str(invoice["payment_status"]).lower()

    if payment_status == "paid":
        return False, 0

    if due_date < current_date:
        days_overdue = (current_date - due_date).days

        return True, days_overdue

    return False, 0
