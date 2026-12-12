
def generate_reminder(invoice, days_overdue):

    customer_name = invoice["customer_name"]
    invoice_id = invoice["invoice_id"]
    amount = float(invoice["amount"])
    currency = invoice["currency"]
    due_date = invoice["due_date"]

    subject = f"Payment Reminder - Invoice {invoice_id}"

    body = f"""
Dear {customer_name},

This is a friendly reminder that invoice {invoice_id}
for {currency} {amount:,.2f} was due on {due_date}.

The invoice is currently overdue by {days_overdue} days.

Kindly arrange payment at your earliest convenience.

If the payment has already been made, please disregard
this reminder.

Thank you for your cooperation.

Regards,
Accounts Team
"""

    reminder = {
        "invoice_id": invoice_id,
        "customer_name": customer_name,
        "customer_email": invoice["customer_email"],
        "email_subject": subject,
        "email_body": body.strip(),
        "days_overdue": days_overdue,
        "reminder_status": "PENDING_APPROVAL",
        "external_action": False
    }

    return reminder
