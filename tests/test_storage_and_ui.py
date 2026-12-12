import concurrent.futures
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from streamlit.testing.v1 import AppTest

import logger
import main
import storage
from validator import validate_invoice, validate_recurring_schedule


class StorageAndIntegrityTests(unittest.TestCase):
    def test_atomic_write_and_backup_recovery_from_corruption(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "invoices.json"
            first = [{"invoice_id": "INV-1", "amount": 100}]
            second = [{"invoice_id": "INV-1", "amount": 200}]

            storage.atomic_write_json(target, first)
            storage.atomic_write_json(target, second)

            # Corrupt primary file; backup holds `first`
            target.write_text("{corrupt json", encoding="utf-8")
            recovered = storage.atomic_read_json(target, [])
            self.assertEqual(recovered, first)
            # Primary should also be restored cleanly
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), first)
            self.assertTrue((Path(tmpdir) / "invoices.json.corrupt").exists())

    def test_concurrent_invoice_id_reservation_and_writes(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            backend = storage.JsonStorageBackend(
                data_dir=Path(tmpdir) / "data",
                output_dir=Path(tmpdir) / "output",
            )
            backend.save_invoices([])

            def add_unique_invoice(idx):
                with storage.file_lock(backend.invoices_file.with_name("invoices.json.lock")):
                    items = backend.get_invoices()
                    existing = {str(i.get("invoice_id")) for i in items}
                    num = 101
                    while f"INV-REC-{num}" in existing:
                        num += 1
                    new_id = f"INV-REC-{num}"
                    items.append({"invoice_id": new_id, "amount": 100 + idx})
                    backend.save_invoices(items)
                    return new_id

            with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
                ids = list(pool.map(add_unique_invoice, range(10)))

            self.assertEqual(len(ids), 10)
            self.assertEqual(len(set(ids)), 10)
            self.assertEqual(len(backend.get_invoices()), 10)

    def test_backup_export_restore_and_supabase_migration(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            src_backend = storage.JsonStorageBackend(
                data_dir=Path(tmpdir) / "src_data",
                output_dir=Path(tmpdir) / "src_out",
            )
            dst_backend = storage.JsonStorageBackend(
                data_dir=Path(tmpdir) / "dst_data",
                output_dir=Path(tmpdir) / "dst_out",
            )
            sample_inv = [{
                "invoice_id": "INV-900",
                "customer_name": "Acme Corp",
                "customer_email": "billing@acme.example.com",
                "amount": 2500.0,
                "currency": "USD",
                "due_date": "2026-12-01",
                "payment_status": "unpaid",
            }]
            src_backend.save_invoices(sample_inv)
            src_backend.save_processed_ids(["INV-900"])

            bundle = storage.export_backup_bundle(src_backend)
            counts = storage.restore_backup_bundle(dst_backend, bundle)
            self.assertEqual(counts["invoices"], 1)
            self.assertEqual(dst_backend.get_invoices(), sample_inv)
            self.assertEqual(dst_backend.get_processed_ids(), ["INV-900"])

    def test_supabase_backend_persistence_and_migration_mocked(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            local_backend = storage.JsonStorageBackend(
                data_dir=Path(tmpdir) / "data",
                output_dir=Path(tmpdir) / "output",
            )
            local_backend.save_invoices([{
                "invoice_id": "INV-SB-1",
                "customer_name": "Cloud Client",
                "customer_email": "ap@cloud.example.com",
                "amount": 1500.0,
                "currency": "USD",
                "due_date": "2026-12-01",
                "payment_status": "unpaid",
            }])

            sb = storage.SupabaseStorageBackend("https://demo.supabase.co", "test-key")
            recorded_requests = []

            def fake_request(method, table, query="", payload=None, extra_headers=None):
                recorded_requests.append((method, table, query, payload))
                return []

            with patch.object(sb, "_request", side_effect=fake_request):
                counts = storage.migrate_json_to_supabase(local_backend, sb)

            self.assertEqual(counts["invoices"], 1)
            post_tables = [r[1] for r in recorded_requests if r[0] == "POST"]
            self.assertIn("finnova_invoices", post_tables)


class ValidationAndDuplicatePreventionTests(unittest.TestCase):
    def test_strict_validation_rejects_bad_emails_dates_currencies(self):
        base = {
            "invoice_id": "INV-VAL-1",
            "customer_name": "Demo Client",
            "customer_email": "valid@example.com",
            "amount": 500,
            "currency": "INR",
            "due_date": "2026-12-05",
            "payment_status": "unpaid",
        }
        self.assertTrue(validate_invoice(base)[0])

        for bad in [
            {**base, "customer_email": "a..b@example.com"},
            {**base, "customer_email": ".lead@example.com"},
            {**base, "due_date": "2026-1-5"},
            {**base, "due_date": "2026-02-30"},
            {**base, "currency": "RUPEE"},
            {**base, "amount": 0},
            {**base, "amount": -10},
        ]:
            ok, errs = validate_invoice(bad)
            self.assertFalse(ok)
            self.assertTrue(len(errs) > 0)

    def test_recurring_schedule_validation(self):
        sched = {
            "schedule_id": "REC-001",
            "customer_name": "Demo Client",
            "customer_email": "billing@demo.example.com",
            "amount": 2000,
            "currency": "INR",
            "frequency": "Monthly",
            "next_billing_date": "2026-12-15",
            "status": "active",
        }
        self.assertTrue(validate_recurring_schedule(sched)[0])
        self.assertFalse(validate_recurring_schedule({**sched, "frequency": "Yearly"})[0])

    def test_duplicate_reminder_prevention_and_paid_skipping(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            inv_file = Path(tmpdir) / "invoices.json"
            draft_file = Path(tmpdir) / "drafts.json"
            proc_file = Path(tmpdir) / "processed.json"
            log_file = Path(tmpdir) / "logs.json"

            storage.atomic_write_json(inv_file, [
                {
                    "invoice_id": "INV-DUP-1",
                    "customer_name": "Dup Co",
                    "customer_email": "dup@example.com",
                    "amount": 1000,
                    "currency": "INR",
                    "due_date": "2026-12-01",
                    "payment_status": "unpaid",
                },
                {
                    "invoice_id": "INV-PAID-1",
                    "customer_name": "Paid Co",
                    "customer_email": "paid@example.com",
                    "amount": 1000,
                    "currency": "INR",
                    "due_date": "2026-12-01",
                    "payment_status": "paid",
                },
            ])

            with (
                patch.object(main, "INVOICE_FILE", str(inv_file)),
                patch.object(main, "DRAFT_FILE", str(draft_file)),
                patch.object(main, "PROCESSED_FILE", str(proc_file)),
                patch.object(logger, "LOG_FILE", str(log_file)),
                patch.object(main, "date") as mock_date,
                patch("builtins.input", side_effect=EOFError()),
            ):
                mock_date.today.return_value = date(2026, 12, 12)
                main.run_workflow()
                # Second run must skip INV-DUP-1 as DUPLICATE_EVENT
                main.run_workflow()

            drafts = storage.atomic_read_json(draft_file, [])
            self.assertEqual(len(drafts), 1)
            self.assertEqual(drafts[0]["invoice_id"], "INV-DUP-1")
            self.assertEqual(drafts[0]["reminder_status"], "PENDING_APPROVAL")

            logs = storage.atomic_read_json(log_file, [])
            actions = [(l["invoice_id"], l["action"]) for l in logs]
            self.assertIn(("INV-PAID-1", "INVOICE_PAID"), actions)
            self.assertIn(("INV-DUP-1", "DUPLICATE_EVENT"), actions)


class AppEndToEndUITests(unittest.TestCase):
    def _isolated_backend(self, tmpdir):
        data_dir = Path(tmpdir) / "data"
        out_dir = Path(tmpdir) / "output"
        backend = storage.JsonStorageBackend(data_dir=data_dir, output_dir=out_dir)
        backend.save_invoices([
            {
                "invoice_id": "INV-UI-1",
                "customer_name": "UI Corp",
                "customer_email": "ui@example.com",
                "amount": 5000.0,
                "currency": "INR",
                "due_date": "2026-12-01",
                "payment_status": "unpaid",
            },
            {
                "invoice_id": "INV-UI-2",
                "customer_name": "Beta LLC",
                "customer_email": "beta@example.com",
                "amount": 2000.0,
                "currency": "USD",
                "due_date": "2026-12-20",
                "payment_status": "paid",
            },
        ])
        backend.save_drafts([
            {
                "invoice_id": "INV-UI-1",
                "customer_name": "UI Corp",
                "customer_email": "ui@example.com",
                "email_subject": "Payment Reminder - Invoice INV-UI-1",
                "email_body": "Please pay INV-UI-1.",
                "days_overdue": 11,
                "reminder_status": "PENDING_APPROVAL",
                "external_action": False,
            }
        ])
        backend.save_processed_ids(["INV-UI-1"])
        backend.save_logs([])
        backend.save_recurring_schedules([
            {
                "schedule_id": "REC-001",
                "customer_name": "UI Corp",
                "customer_email": "ui@example.com",
                "amount": 3000.0,
                "currency": "INR",
                "frequency": "Monthly",
                "next_billing_date": "2026-01-31",
                "status": "active",
                "last_generated": None,
            }
        ])
        backend.save_checkouts([])
        return backend

    def test_all_tabs_crud_approval_recurring_checkout_and_timeout(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            backend = self._isolated_backend(tmpdir)

            with patch("storage.get_storage", return_value=backend):
                at = AppTest.from_file("app.py", default_timeout=20)
                at.run()
                self.assertFalse(at.exception)

                # 1. Approve pending draft
                approve_btns = [b for b in at.button if b.key == "approve_draft_0"]
                self.assertEqual(len(approve_btns), 1)
                approve_btns[0].click().run()
                self.assertEqual(backend.get_drafts()[0]["reminder_status"], "APPROVED_FOR_SIMULATION")

                # 2. Invoices tab: filters, search, edit, delete confirmation
                at.radio[0].set_value("Invoices").run()
                self.assertFalse(at.exception)
                # Verify no raw HTML code blocks
                for md in at.markdown:
                    if "<div" in md.value:
                        for line in md.value.splitlines():
                            self.assertFalse(line.startswith("    "))
                            self.assertNotEqual(line.strip(), "")

                # Edit invoice
                [b for b in at.button if b.key == "open_edit_invoice_btn"][0].click().run()
                self.assertFalse(at.exception)

                # Delete invoice with confirmation
                [b for b in at.button if b.key == "open_delete_invoice_btn"][0].click().run()
                [b for b in at.button if b.key == "confirm_delete_inv_yes"][0].click().run()
                remaining_ids = [i["invoice_id"] for i in backend.get_invoices()]
                self.assertNotIn("INV-UI-1", remaining_ids)

                # 3. Recurring tab: generate invoice & verify Jan 31 -> Feb 28 date math
                at.radio[0].set_value("Recurring").run()
                [b for b in at.button if b.key == "gen_rec_0"][0].click().run()
                self.assertEqual(backend.get_recurring_schedules()[0]["next_billing_date"], "2026-02-28")
                self.assertTrue(any(i["invoice_id"].startswith("INV-REC-") for i in backend.get_invoices()))

                # 4. Checkouts tab: create checkout & simulate paid
                at.radio[0].set_value("Checkouts").run()
                [b for b in at.button if b.key == "show_create_checkout_btn"][0].click().run()
                self.assertFalse(at.exception)

                # 5. Overview: Automation timeout handling
                at.radio[0].set_value("Overview").run()
                with patch("subprocess.run", side_effect=subprocess.TimeoutExpired("main.py", 120)):
                    [b for b in at.button if b.key == "overview_run_btn"][0].click().run()
                self.assertTrue(any("timed out" in e.value.lower() for e in at.error))

    def test_app_recovers_from_shadowed_validator_module(self):
        import types

        fake_validator = types.ModuleType("validator")
        fake_validator.__file__ = "/tmp/site-packages/validator.py"
        with patch.dict(sys.modules, {"validator": fake_validator}):
            at = AppTest.from_file("app.py", default_timeout=20)
            at.run()
            self.assertFalse(at.exception)
            self.assertTrue(hasattr(sys.modules["validator"], "validate_recurring_schedule"))


if __name__ == "__main__":
    unittest.main()
