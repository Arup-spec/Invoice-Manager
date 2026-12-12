
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mock_service import mock_email_service


class RecoveryTests(unittest.TestCase):

    def setUp(self):
        self.reminder = {
            "invoice_id": "INV-TEST-101"
        }

    def test_successful_service(self):
        result = mock_email_service(
            self.reminder,
            fail_attempts=0
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["attempts"], 1)

    def test_service_recovers_after_failure(self):
        result = mock_email_service(
            self.reminder,
            fail_attempts=2
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["attempts"], 3)

    def test_service_fails_after_max_retries(self):
        result = mock_email_service(
            self.reminder,
            fail_attempts=3
        )

        self.assertFalse(result["success"])
        self.assertEqual(result["attempts"], 3)


if __name__ == "__main__":
    unittest.main()
