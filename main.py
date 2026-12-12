import sys
from datetime import date
from pathlib import Path

_BASE_DIR_STR = str(Path(__file__).resolve().parent)
if sys.path[:1] != [_BASE_DIR_STR]:
    if _BASE_DIR_STR in sys.path:
        sys.path.remove(_BASE_DIR_STR)
    sys.path.insert(0, _BASE_DIR_STR)

from logger import log_event
from mock_service import mock_email_service
from overdue_checker import check_overdue
from reminder_generator import generate_reminder
from storage import (
    SupabaseStorageBackend,
    atomic_read_json,
    atomic_write_json,
    resolve_supabase_credentials,
)
from validator import validate_invoice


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
    return atomic_read_json(file_path, default)


def save_json(file_path, data):
    atomic_write_json(file_path, data)


def _use_supabase_backend():
    if (
        INVOICE_FILE == "data/invoices.json"
        and DRAFT_FILE == "output/reminder_drafts.json"
        and PROCESSED_FILE == "output/processed_invoice_ids.json"
    ):
        url, key = resolve_supabase_credentials()
        if url and key:
            return SupabaseStorageBackend(url, key)
    return None


# ==============================
# MAIN AUTOMATION WORKFLOW
# ==============================

def run_workflow():

    print("\n" + "=" * 45)
    print("     INVOICE REMINDER AUTOMATION SYSTEM")
    print("=" * 45)

    backend = _use_supabase_backend()

    if backend is not None:
        invoices = backend.get_invoices()
        drafts = backend.get_drafts()
        processed_ids = backend.get_processed_ids()
    else:
        invoices = load_json(INVOICE_FILE, [])
        if not isinstance(invoices, list):
            invoices = []
        drafts = load_json(DRAFT_FILE, [])
        if not isinstance(drafts, list):
            drafts = []
        processed_ids = load_json(PROCESSED_FILE, [])
        if not isinstance(processed_ids, list):
            processed_ids = []

    processed_set = set(processed_ids)
    draft_ids = {d.get("invoice_id") for d in drafts if isinstance(d, dict)}

    current_date = date.today()

    print(f"\nCurrent Date: {current_date}")
    print(f"Total Invoices: {len(invoices)}")

    # ==============================
    # PROCESS EACH INVOICE
    # ==============================

    for invoice in invoices:

        invoice_id = (
            invoice.get("invoice_id", "UNKNOWN")
            if isinstance(invoice, dict)
            else "UNKNOWN"
        )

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

        fail_attempts = 2 if invoice_id == "INV-104" else 0

        service_result = mock_email_service(
            reminder,
            fail_attempts=fail_attempts
        )

        if not service_result.get("success", False):

            print("\nMock service failed after retries.")

            log_event(
                invoice_id,
                "FAILED",
                "MOCK_SERVICE_FAILURE",
                {
                    "attempts": service_result.get("attempts"),
                    "message": service_result.get("message")
                }
            )

            continue

        print("\nMock service completed successfully.")

        # STEP 7: SAVE REMINDER DRAFT (replace existing draft for same ID if any)

        if invoice_id in draft_ids:
            drafts = [
                reminder if (isinstance(d, dict) and d.get("invoice_id") == invoice_id) else d
                for d in drafts
            ]
        else:
            drafts.append(reminder)
            draft_ids.add(invoice_id)

        processed_set.add(invoice_id)
        if invoice_id not in processed_ids:
            processed_ids.append(invoice_id)

        if backend is not None:
            backend.save_drafts(drafts)
            backend.save_processed_ids(processed_ids)
        else:
            save_json(DRAFT_FILE, drafts)
            save_json(PROCESSED_FILE, processed_ids)

        log_event(
            invoice_id,
            "SUCCESS",
            "REMINDER_DRAFT_CREATED",
            {
                "attempts": service_result.get("attempts"),
                "message": service_result.get("message")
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

        if backend is not None:
            backend.save_drafts(drafts)
        else:
            save_json(DRAFT_FILE, drafts)

    # ==============================
    # WORKFLOW SUMMARY
    # ==============================

    print("\n" + "=" * 45)
    print("       WORKFLOW EXECUTION COMPLETED")
    print("=" * 45)

    print(f"Total Invoices: {len(invoices)}")
    print(f"Total Reminder Drafts: {len(drafts)}")

    if backend is not None:
        print(f"Storage Backend: {backend.name}")
    else:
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
