
import json
import os
from datetime import datetime


LOG_FILE = "output/execution_log.json"


def log_event(invoice_id, status, action, details=None):

    log_dir = os.path.dirname(LOG_FILE)
    if log_dir:
        os.makedirs(log_dir, exist_ok=True)

    log_entry = {
        "timestamp": datetime.now().isoformat(),
        "invoice_id": invoice_id,
        "status": status,
        "action": action,
        "details": details
    }

    if os.path.exists(LOG_FILE) and os.path.getsize(LOG_FILE) > 0:
        try:
            with open(LOG_FILE, "r", encoding="utf-8") as file:
                logs = json.load(file)
            if not isinstance(logs, list):
                logs = []
        except json.JSONDecodeError:
            logs = []
    else:
        logs = []

    logs.append(log_entry)

    with open(LOG_FILE, "w", encoding="utf-8") as file:
        json.dump(logs, file, indent=4)

    print(f"[LOG] {invoice_id}: {action}")
