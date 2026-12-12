
import json
import os
from datetime import date

from validator import validate_invoice
from overdue_checker import check_overdue
from reminder_generator import generate_reminder
from mock_service import mock_email_service
from logger import log_event


# ==============================
# CONFIGURATION
# ==============================

INVOICE_FILE = "data/invoices.json"
DRAFT_FILE = "output/reminder_drafts.json"
PROCESSED_FILE = "output/processed_invoice_ids.json"


# ==============================
# JSON FILE HANDLING
# ==============================

def load_json(file_path, default):

    if os.path.exists(file_path):

        try:
            with open(file_path, "r", encoding="utf-8") as file:
                return json.load(file)

        except json.JSONDecodeError:
            print(f"Warning: {file_path} is corrupted.")
            return default

    return default


def save_json(file_path, data):

    directory = os.path.dirname(file_path)

    if directory:
        os.makedirs(directory, exist_ok=True)

    with open(file_path, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4)


# ==============================
# MAIN AUTOMATION WORKFLOW
# ==============================

def run_workflow():

    print("\n" + "=" * 45)
    print("     INVOICE REMINDER AUTOMATION SYSTEM")
    print("=" * 45)

    # Load invoice data
    invoices = load_json(INVOICE_FILE, [])

    # Load existing reminder drafts
    drafts = load_json(DRAFT_FILE, [])

    # Load previously processed invoice IDs
    processed_ids = load_json(PROCESSED_FILE, [])

    processed_set = set(processed_ids)

    current_date = date.today()

    print(f"\nCurrent Date: {current_date}")
    print(f"Total Invoices: {len(invoices)}")

    # ==============================
    # PROCESS EACH INVOICE
    # ==============================

    for invoice in invoices:

        invoice_id = invoice.get("invoice_id", "UNKNOWN")

        print("\n" + "-" * 45)
        print(f"Processing Invoice: {invoice_id}")
        print("-" * 45)

        # STEP 1: VALIDATE INVOICE

        is_valid, errors = validate_invoice(invoice)

        if not is_valid:

            print("\nValidation Failed:")

            for error in errors:
                print(f"  - {error}")

            log_event(
                invoice_id,
                "INVALID",
                "VALIDATION_REJECTED",
                errors
            )

            continue

        print("Validation Successful.")

        # STEP 2: CHECK PAYMENT STATUS

        if invoice["payment_status"].lower() == "paid":

            print("Invoice already paid. Skipping.")

            log_event(
                invoice_id,
                "SKIPPED",
                "INVOICE_PAID"
            )

            continue

        # STEP 3: DUPLICATE DETECTION

        if invoice_id in processed_set:

            print("Duplicate invoice detected. Skipping.")

            log_event(
                invoice_id,
                "SKIPPED",
                "DUPLICATE_EVENT"
            )

            continue

        # STEP 4: CHECK OVERDUE STATUS

        overdue, days_overdue = check_overdue(
            invoice,
            current_date
        )

        if not overdue:

            print("Invoice is not overdue. Skipping.")

            log_event(
                invoice_id,
                "SKIPPED",
                "NOT_OVERDUE"
            )

            continue

        print(f"Invoice is OVERDUE by {days_overdue} days.")

        # STEP 5: GENERATE REMINDER DRAFT

        reminder = generate_reminder(
            invoice,
            days_overdue
        )

        print("\nReminder draft generated.")

        # STEP 6: MOCK SERVICE WITH BOUNDED RETRIES

        # Simulate two temporary failures for INV-104.
        # All other invoices use the normal service.

        fail_attempts = 2 if invoice_id == "INV-104" else 0

        service_result = mock_email_service(
            reminder,
            fail_attempts=fail_attempts
        )

        # Handle service failure

        if not service_result["success"]:

            print("\nMock service failed after retries.")

            log_event(
                invoice_id,
                "FAILED",
                "MOCK_SERVICE_FAILURE",
                {
                    "attempts": service_result["attempts"],
                    "message": service_result["message"]
                }
            )

            continue

        print("\nMock service completed successfully.")

        # STEP 7: SAVE REMINDER DRAFT

        drafts.append(reminder)

        save_json(
            DRAFT_FILE,
            drafts
        )

        processed_set.add(invoice_id)

        processed_ids.append(invoice_id)

        save_json(
            PROCESSED_FILE,
            processed_ids
        )

        log_event(
            invoice_id,
            "SUCCESS",
            "REMINDER_DRAFT_CREATED",
            {
                "attempts": service_result["attempts"],
                "message": service_result["message"]
            }
        )

        # DISPLAY REMINDER

        print("\n" + "=" * 45)
        print("          REMINDER DRAFT")
        print("=" * 45)

        print(f"To: {reminder['customer_email']}")

        print(f"\nSubject: {reminder['email_subject']}")

        print(f"\nMessage:\n{reminder['email_body']}")

        print("=" * 45)

        # STEP 8: HUMAN APPROVAL

        try:
            approval = input(
                "\nApprove this reminder for simulated action? (y/n): "
            ).strip().lower()
        except EOFError:
            log_event(
                invoice_id,
                "PENDING",
                "HUMAN_APPROVAL_PENDING"
            )
            print("\nNon-interactive mode: reminder left as PENDING_APPROVAL.")
            continue

        if approval == "y":

            reminder["reminder_status"] = "APPROVED_FOR_SIMULATION"

            log_event(
                invoice_id,
                "APPROVED",
                "HUMAN_APPROVAL_GRANTED"
            )

            print("\nReminder approved.")

            print("No real email was sent.")

        else:

            reminder["reminder_status"] = "REJECTED"

            log_event(
                invoice_id,
                "REJECTED",
                "HUMAN_APPROVAL_DENIED"
            )

            print("\nReminder rejected.")

        # SAVE UPDATED APPROVAL STATUS

        save_json(
            DRAFT_FILE,
            drafts
        )

    # ==============================
    # WORKFLOW SUMMARY
    # ==============================

    print("\n" + "=" * 45)
    print("       WORKFLOW EXECUTION COMPLETED")
    print("=" * 45)

    print(f"Total Invoices: {len(invoices)}")

    print(f"Total Reminder Drafts: {len(drafts)}")

    print("Execution Logs: output/execution_log.json")

    print("Reminder Drafts: output/reminder_drafts.json")

    print("Processed IDs: output/processed_invoice_ids.json")

    print("\nAll external actions remain disabled.")

    print("=" * 45)


# ==============================
# PROGRAM ENTRY POINT
# ==============================

if __name__ == "__main__":

    run_workflow()
