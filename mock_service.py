
import time

MAX_RETRIES = 3


def mock_email_service(reminder, fail_attempts=0):

    for attempt in range(1, MAX_RETRIES + 1):

        try:
            print(
                f"\nAttempt {attempt}/{MAX_RETRIES}: "
                f"Processing {reminder.get('invoice_id', 'UNKNOWN')}"
            )

            # Simulate temporary service failure
            if attempt <= fail_attempts:
                raise ConnectionError(
                    "Simulated temporary service failure"
                )

            print("Mock service successful!")
            print("Reminder draft processed safely.")

            return {
                "success": True,
                "attempts": attempt,
                "message": "Service recovered successfully"
            }

        except ConnectionError as error:

            print(f"Error: {error}")

            if attempt < MAX_RETRIES:
                print("Retrying in 1 second...")
                time.sleep(1)

            else:
                print("Maximum retries reached.")

    return {
        "success": False,
        "attempts": MAX_RETRIES,
        "message": "Service failed after maximum retries"
    }
