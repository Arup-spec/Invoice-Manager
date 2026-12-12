
import json
import os
import sys
import tempfile
import unittest
from datetime import date, datetime
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import logger
import main
from validator import validate_invoice
from overdue_checker import check_overdue
from reminder_generator import generate_reminder
from mock_service import mock_email_service


class InvoiceWorkflowTests(unittest.TestCase):

    def setUp(self):
        self.invoice = {
            "invoice_id": "INV-TEST-01",
            "customer_name": "Test Company",
            "customer_email": "test@example.com",
            "amount": 5000,
            "currency": "INR",
            "due_date": "2026-12-05",
            "payment_status": "unpaid"
        }

    def test_valid_invoice(self):
        valid, errors = validate_invoice(self.invoice)

        self.assertTrue(valid)
        self.assertEqual(errors, [])

    def test_overdue_invoice(self):
        overdue, days = check_overdue(
            self.invoice,
            date(2026, 12, 11)
        )

        self.assertTrue(overdue)
        self.assertEqual(days, 6)

    def test_overdue_invoice_with_datetime_current_date(self):
        overdue, days = check_overdue(
            self.invoice,
            datetime(2026, 12, 11, 14, 30)
        )

        self.assertTrue(overdue)
        self.assertEqual(days, 6)

    def test_reminder_generation(self):
        reminder = generate_reminder(self.invoice, 6)

        self.assertEqual(
            reminder["reminder_status"],
            "PENDING_APPROVAL"
        )

        self.assertFalse(reminder["external_action"])

    def test_reminder_generation_numeric_string_amount(self):
        self.invoice["amount"] = "5000.5"
        valid, errors = validate_invoice(self.invoice)
        self.assertTrue(valid)
        self.assertEqual(errors, [])

        reminder = generate_reminder(self.invoice, 6)
        self.assertIn("INR 5,000.50", reminder["email_body"])

    def test_invalid_email(self):
        self.invoice["customer_email"] = "invalid-email"

        valid, errors = validate_invoice(self.invoice)

        self.assertFalse(valid)
        self.assertTrue(len(errors) > 0)

    def test_validator_handles_bad_types_and_edge_cases(self):
        self.assertFalse(validate_invoice("not-a-dict")[0])

        for bad_invoice in [
            {**self.invoice, "customer_email": 123},
            {**self.invoice, "payment_status": 123},
            {**self.invoice, "amount": True},
            {**self.invoice, "amount": float("nan")},
            {**self.invoice, "currency": "   "},
        ]:
            valid, errors = validate_invoice(bad_invoice)
            self.assertFalse(valid)
            self.assertTrue(len(errors) > 0)

    def test_simulated_service_failure(self):
        reminder = generate_reminder(self.invoice, 6)

        with patch("mock_service.time.sleep"):
            result = mock_email_service(
                reminder,
                fail_attempts=3
            )

        self.assertFalse(result["success"])
        self.assertEqual(result["attempts"], 3)

    def test_save_json_without_directory_and_load_empty_json(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            orig_cwd = os.getcwd()
            try:
                os.chdir(tmpdir)
                main.save_json("plain.json", {"ok": True})
                self.assertEqual(main.load_json("plain.json", {}), {"ok": True})

                with open("empty.json", "w", encoding="utf-8") as f:
                    f.write("")
                self.assertEqual(main.load_json("empty.json", []), [])
            finally:
                os.chdir(orig_cwd)

    def test_end_to_end_workflow_with_sample_data(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            draft_file = os.path.join(tmpdir, "out", "drafts.json")
            processed_file = os.path.join(tmpdir, "out", "processed.json")
            log_file = os.path.join(tmpdir, "out", "log.json")
            invoice_file = os.path.abspath(
                os.path.join(os.path.dirname(__file__), "..", "data", "invoices.json")
            )

            with (
                patch.object(main, "INVOICE_FILE", invoice_file),
                patch.object(main, "DRAFT_FILE", draft_file),
                patch.object(main, "PROCESSED_FILE", processed_file),
                patch.object(logger, "LOG_FILE", log_file),
                patch.object(main, "date") as mock_date,
                patch("builtins.input", side_effect=["y", "n"]),
            ):
                mock_date.today.return_value = date(2026, 12, 11)
                main.run_workflow()

            with open(draft_file, "r", encoding="utf-8") as f:
                drafts = json.load(f)
            with open(processed_file, "r", encoding="utf-8") as f:
                processed = json.load(f)
            with open(log_file, "r", encoding="utf-8") as f:
                logs = json.load(f)

            self.assertEqual(len(drafts), 2)
            self.assertEqual(drafts[0]["reminder_status"], "APPROVED_FOR_SIMULATION")
            self.assertEqual(drafts[1]["reminder_status"], "REJECTED")
            self.assertEqual(processed, ["INV-101", "INV-104"])
            self.assertTrue(len(logs) >= 5)

    def test_workflow_handles_mock_service_failure_dict(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            invoice_file = os.path.join(tmpdir, "invoices.json")
            draft_file = os.path.join(tmpdir, "out", "drafts.json")
            processed_file = os.path.join(tmpdir, "out", "processed.json")
            log_file = os.path.join(tmpdir, "out", "log.json")

            with open(invoice_file, "w", encoding="utf-8") as f:
                json.dump([self.invoice], f)

            with (
                patch.object(main, "INVOICE_FILE", invoice_file),
                patch.object(main, "DRAFT_FILE", draft_file),
                patch.object(main, "PROCESSED_FILE", processed_file),
                patch.object(logger, "LOG_FILE", log_file),
                patch.object(main, "date") as mock_date,
                patch.object(
                    main,
                    "mock_email_service",
                    return_value={
                        "success": False,
                        "attempts": 3,
                        "message": "Service failed after maximum retries",
                    },
                ),
            ):
                mock_date.today.return_value = date(2026, 12, 11)
                main.run_workflow()

            self.assertFalse(os.path.exists(draft_file))
            self.assertFalse(os.path.exists(processed_file))
            with open(log_file, "r", encoding="utf-8") as f:
                logs = json.load(f)
            self.assertEqual(len(logs), 1)
            self.assertEqual(logs[0]["status"], "FAILED")
            self.assertEqual(logs[0]["action"], "MOCK_SERVICE_FAILURE")


if __name__ == "__main__":
    unittest.main()
