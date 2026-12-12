from datetime import datetime
from pathlib import Path

from storage import (
    MAX_LOG_ENTRIES,
    SupabaseStorageBackend,
    atomic_read_json,
    atomic_write_json,
    file_lock,
    normalize_records,
    resolve_supabase_credentials,
)


LOG_FILE = "output/execution_log.json"


def log_event(invoice_id, status, action, details=None):
    log_entry = {
        "timestamp": datetime.now().isoformat(),
        "invoice_id": invoice_id,
        "status": status,
        "action": action,
        "details": details,
    }

    if LOG_FILE == "output/execution_log.json":
        url, key = resolve_supabase_credentials()
        if url and key:
            SupabaseStorageBackend(url, key).append_log(log_entry)
            print(f"[LOG] {invoice_id}: {action}")
            return

    target = Path(LOG_FILE)
    lock_path = target.with_name(f"{target.name}.lock")
    with file_lock(lock_path):
        logs = normalize_records(atomic_read_json(target, []))
        logs.append(log_entry)
        if len(logs) > MAX_LOG_ENTRIES:
            logs = logs[-MAX_LOG_ENTRIES:]
        atomic_write_json(target, logs)

    print(f"[LOG] {invoice_id}: {action}")
