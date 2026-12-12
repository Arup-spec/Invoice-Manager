"""Storage abstraction supporting atomic local JSON and optional Supabase PostgreSQL."""

from __future__ import annotations

import copy
import json
import os
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = BASE_DIR / "data"
DEFAULT_OUTPUT_DIR = BASE_DIR / "output"

MAX_LOG_ENTRIES = 1000
_PROCESS_LOCK = threading.RLock()
_THREAD_LOCKS = threading.local()


@contextmanager
def file_lock(lock_path: Path, timeout: float = 10.0):
    """Acquire a re-entrant thread lock and a cross-process lock file."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    resolved = str(lock_path.resolve())
    held: dict[str, int] = getattr(_THREAD_LOCKS, "held", None)
    if held is None:
        held = {}
        _THREAD_LOCKS.held = held

    # Re-entrant within the same thread: don't re-create our own O_EXCL lock file
    if held.get(resolved, 0) > 0:
        held[resolved] += 1
        try:
            yield
        finally:
            held[resolved] -= 1
        return

    deadline = time.monotonic() + timeout
    fd = None
    with _PROCESS_LOCK:
        while True:
            try:
                fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_RDWR)
                os.write(fd, str(os.getpid()).encode("ascii", errors="ignore"))
                break
            except FileExistsError:
                # Recover stale lock files older than 30 seconds
                try:
                    if lock_path.exists() and (time.time() - lock_path.stat().st_mtime) > 30:
                        lock_path.unlink(missing_ok=True)
                        continue
                except OSError:
                    pass
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"Could not acquire storage lock: {lock_path}")
                time.sleep(0.02)
        held[resolved] = 1
        try:
            yield
        finally:
            held[resolved] -= 1
            if held[resolved] <= 0:
                held.pop(resolved, None)
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
            try:
                lock_path.unlink(missing_ok=True)
            except OSError:
                pass


def _backup_path(path: Path) -> Path:
    return path.with_name(f"{path.name}.bak")


def _lock_path(path: Path) -> Path:
    return path.with_name(f"{path.name}.lock")


def atomic_read_json(path: str | Path, default: Any = None) -> Any:
    """Safely read JSON with recovery from .bak backup when primary is corrupt/empty."""
    if default is None:
        default = []

    target = Path(path)
    bak = _backup_path(target)

    def _try_load(candidate: Path) -> tuple[bool, Any]:
        if not candidate.exists() or candidate.stat().st_size == 0:
            return False, None
        try:
            with open(candidate, "r", encoding="utf-8") as f:
                return True, json.load(f)
        except (json.JSONDecodeError, OSError, ValueError):
            return False, None

    ok, data = _try_load(target)
    if ok:
        return data

    # Fallback to backup if primary is missing/corrupt/empty
    bak_ok, bak_data = _try_load(bak)
    if bak_ok:
        if target.exists():
            # Preserve corrupt file before restoring from backup
            corrupt_path = target.with_name(f"{target.name}.corrupt")
            try:
                os.replace(target, corrupt_path)
            except OSError:
                pass
        try:
            atomic_write_json(target, bak_data, create_backup=False)
        except OSError:
            pass
        return bak_data

    return copy.deepcopy(default)


def atomic_write_json(path: str | Path, data: Any, create_backup: bool = True) -> None:
    """Atomically write JSON via a temp file + fsync + os.replace, keeping a .bak copy."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    bak = _backup_path(target)

    with file_lock(_lock_path(target)):
        if create_backup and target.exists() and target.stat().st_size > 0:
            try:
                with open(target, "r", encoding="utf-8") as existing:
                    json.load(existing)
                tmp_bak = tempfile.NamedTemporaryFile(
                    mode="w",
                    encoding="utf-8",
                    dir=str(target.parent),
                    prefix=f".{target.name}.bak.",
                    suffix=".tmp",
                    delete=False,
                )
                try:
                    with open(target, "r", encoding="utf-8") as src:
                        tmp_bak.write(src.read())
                    tmp_bak.flush()
                    os.fsync(tmp_bak.fileno())
                    tmp_bak.close()
                    os.replace(tmp_bak.name, bak)
                except Exception:
                    tmp_bak.close()
                    Path(tmp_bak.name).unlink(missing_ok=True)
            except (json.JSONDecodeError, OSError, ValueError):
                pass

        tmp_file = tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=str(target.parent),
            prefix=f".{target.name}.",
            suffix=".tmp",
            delete=False,
        )
        try:
            json.dump(data, tmp_file, indent=4, ensure_ascii=False)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
            tmp_file.close()
            os.replace(tmp_file.name, target)
        except Exception:
            try:
                tmp_file.close()
            except OSError:
                pass
            Path(tmp_file.name).unlink(missing_ok=True)
            raise


def normalize_records(data: Any) -> list[dict[str, Any]]:
    """Normalize loaded JSON payload into a list of records."""
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if isinstance(data, dict):
        if isinstance(data.get("records"), list):
            return [item for item in data["records"] if isinstance(item, dict)]
        return [data]
    return []


class JsonStorageBackend:
    """Local atomic JSON storage backend."""

    name = "Local Atomic JSON"

    def __init__(
        self,
        data_dir: Path | str = DEFAULT_DATA_DIR,
        output_dir: Path | str = DEFAULT_OUTPUT_DIR,
    ) -> None:
        self.data_dir = Path(data_dir)
        self.output_dir = Path(output_dir)
        self.invoices_file = self.data_dir / "invoices.json"
        self.recurring_file = self.data_dir / "recurring_schedules.json"
        self.checkouts_file = self.data_dir / "checkouts.json"
        self.drafts_file = self.output_dir / "reminder_drafts.json"
        self.processed_file = self.output_dir / "processed_invoice_ids.json"
        self.log_file = self.output_dir / "execution_log.json"

    def get_invoices(self) -> list[dict[str, Any]]:
        return normalize_records(atomic_read_json(self.invoices_file, []))

    def save_invoices(self, invoices: list[dict[str, Any]]) -> None:
        atomic_write_json(self.invoices_file, invoices)

    def get_drafts(self) -> list[dict[str, Any]]:
        return normalize_records(atomic_read_json(self.drafts_file, []))

    def save_drafts(self, drafts: list[dict[str, Any]]) -> None:
        atomic_write_json(self.drafts_file, drafts)

    def get_processed_ids(self) -> list[str]:
        raw = atomic_read_json(self.processed_file, [])
        if not isinstance(raw, list):
            return []
        return [str(x) for x in raw]

    def save_processed_ids(self, processed_ids: list[str]) -> None:
        # Preserve insertion order while deduplicating
        deduped = list(dict.fromkeys(str(x) for x in processed_ids))
        atomic_write_json(self.processed_file, deduped)

    def get_logs(self) -> list[dict[str, Any]]:
        return normalize_records(atomic_read_json(self.log_file, []))

    def save_logs(self, logs: list[dict[str, Any]]) -> None:
        trimmed = logs[-MAX_LOG_ENTRIES:] if len(logs) > MAX_LOG_ENTRIES else logs
        atomic_write_json(self.log_file, trimmed)

    def append_log(self, entry: dict[str, Any]) -> None:
        with file_lock(_lock_path(self.log_file)):
            logs = self.get_logs()
            logs.append(entry)
            self.save_logs(logs)

    def get_recurring_schedules(self) -> list[dict[str, Any]]:
        return normalize_records(atomic_read_json(self.recurring_file, []))

    def save_recurring_schedules(self, schedules: list[dict[str, Any]]) -> None:
        atomic_write_json(self.recurring_file, schedules)

    def get_checkouts(self) -> list[dict[str, Any]]:
        return normalize_records(atomic_read_json(self.checkouts_file, []))

    def save_checkouts(self, checkouts: list[dict[str, Any]]) -> None:
        atomic_write_json(self.checkouts_file, checkouts)

    def reserve_next_invoice_id(self, prefix: str = "INV-REC-") -> str:
        with file_lock(_lock_path(self.invoices_file)):
            invoices = self.get_invoices()
            existing = {str(i.get("invoice_id", "")) for i in invoices}
            num = 101
            while f"{prefix}{num}" in existing:
                num += 1
            return f"{prefix}{num}"


class SupabaseStorageBackend:
    """Persistent PostgreSQL backend via Supabase PostgREST API using stdlib urllib."""

    name = "Supabase PostgreSQL"

    TABLE_MAP = {
        "invoices": "finnova_invoices",
        "drafts": "finnova_reminder_drafts",
        "processed_ids": "finnova_processed_ids",
        "logs": "finnova_execution_logs",
        "recurring": "finnova_recurring_schedules",
        "checkouts": "finnova_checkouts",
    }

    def __init__(self, url: str, key: str, timeout: float = 15.0) -> None:
        self.url = url.rstrip("/")
        self.key = key
        self.timeout = timeout

    def _request(
        self,
        method: str,
        table: str,
        query: str = "",
        payload: Any = None,
        extra_headers: dict[str, str] | None = None,
    ) -> Any:
        endpoint = f"{self.url}/rest/v1/{table}"
        if query:
            endpoint = f"{endpoint}?{query}"

        headers = {
            "apikey": self.key,
            "Authorization": f"Bearer {self.key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if extra_headers:
            headers.update(extra_headers)

        data = None if payload is None else json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(endpoint, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else []
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Supabase HTTP {exc.code} on {table}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Supabase connection error on {table}: {exc.reason}") from exc

    def _fetch_all(self, table: str, order_col: str = "id") -> list[dict[str, Any]]:
        rows = self._request("GET", table, f"select=*&order={urllib.parse.quote(order_col)}.asc")
        return rows if isinstance(rows, list) else []

    def _replace_collection(self, table: str, rows: list[dict[str, Any]], key_col: str) -> None:
        if not rows:
            self._request("DELETE", table, f"{key_col}=not.is.null")
            return

        # Upsert current rows first so transient failures never wipe existing records
        self._request(
            "POST",
            table,
            extra_headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
            payload=rows,
        )
        current_keys = [str(r[key_col]) for r in rows if key_col in r]
        if current_keys:
            encoded = ",".join(urllib.parse.quote(f'"{k}"', safe="") for k in current_keys)
            self._request("DELETE", table, f"{key_col}=not.in.({encoded})")

    def get_invoices(self) -> list[dict[str, Any]]:
        return self._fetch_all(self.TABLE_MAP["invoices"], "invoice_id")

    def save_invoices(self, invoices: list[dict[str, Any]]) -> None:
        self._replace_collection(self.TABLE_MAP["invoices"], invoices, "invoice_id")

    def get_drafts(self) -> list[dict[str, Any]]:
        return self._fetch_all(self.TABLE_MAP["drafts"], "invoice_id")

    def save_drafts(self, drafts: list[dict[str, Any]]) -> None:
        self._replace_collection(self.TABLE_MAP["drafts"], drafts, "invoice_id")

    def get_processed_ids(self) -> list[str]:
        rows = self._fetch_all(self.TABLE_MAP["processed_ids"], "invoice_id")
        return [str(r["invoice_id"]) for r in rows if "invoice_id" in r]

    def save_processed_ids(self, processed_ids: list[str]) -> None:
        deduped = list(dict.fromkeys(str(x) for x in processed_ids))
        rows = [{"invoice_id": pid} for pid in deduped]
        self._replace_collection(self.TABLE_MAP["processed_ids"], rows, "invoice_id")

    def get_logs(self) -> list[dict[str, Any]]:
        return self._fetch_all(self.TABLE_MAP["logs"], "timestamp")

    def save_logs(self, logs: list[dict[str, Any]]) -> None:
        trimmed = logs[-MAX_LOG_ENTRIES:] if len(logs) > MAX_LOG_ENTRIES else logs
        self._replace_collection(self.TABLE_MAP["logs"], trimmed, "timestamp")

    def append_log(self, entry: dict[str, Any]) -> None:
        self._request(
            "POST",
            self.TABLE_MAP["logs"],
            extra_headers={"Prefer": "return=minimal"},
            payload=[entry],
        )

    def get_recurring_schedules(self) -> list[dict[str, Any]]:
        return self._fetch_all(self.TABLE_MAP["recurring"], "schedule_id")

    def save_recurring_schedules(self, schedules: list[dict[str, Any]]) -> None:
        self._replace_collection(self.TABLE_MAP["recurring"], schedules, "schedule_id")

    def get_checkouts(self) -> list[dict[str, Any]]:
        return self._fetch_all(self.TABLE_MAP["checkouts"], "checkout_id")

    def save_checkouts(self, checkouts: list[dict[str, Any]]) -> None:
        self._replace_collection(self.TABLE_MAP["checkouts"], checkouts, "checkout_id")

    def reserve_next_invoice_id(self, prefix: str = "INV-REC-") -> str:
        existing = {str(i.get("invoice_id", "")) for i in self.get_invoices()}
        num = 101
        while f"{prefix}{num}" in existing:
            num += 1
        return f"{prefix}{num}"


def resolve_supabase_credentials() -> tuple[str | None, str | None]:
    """Read Supabase credentials from environment variables or Streamlit secrets."""
    url = os.environ.get("SUPABASE_URL")
    key = os.environ.get("SUPABASE_KEY") or os.environ.get("SUPABASE_ANON_KEY")
    if url and key:
        return url, key

    try:
        import streamlit as st

        if "supabase" in st.secrets:
            sec = st.secrets["supabase"]
            url = url or sec.get("url")
            key = key or sec.get("key") or sec.get("anon_key")
        url = url or st.secrets.get("SUPABASE_URL")
        key = key or st.secrets.get("SUPABASE_KEY")
    except Exception:
        pass

    return (url, key) if (url and key) else (None, None)


def get_storage(
    data_dir: Path | str = DEFAULT_DATA_DIR,
    output_dir: Path | str = DEFAULT_OUTPUT_DIR,
) -> JsonStorageBackend | SupabaseStorageBackend:
    """Return Supabase backend when configured, otherwise local atomic JSON backend."""
    url, key = resolve_supabase_credentials()
    if url and key:
        return SupabaseStorageBackend(url=url, key=key)
    return JsonStorageBackend(data_dir=data_dir, output_dir=output_dir)


def export_backup_bundle(backend: JsonStorageBackend | SupabaseStorageBackend) -> dict[str, Any]:
    """Export all FINNOVA collections into a single portable backup dictionary."""
    return {
        "exported_at": datetime.now().isoformat(),
        "backend": backend.name,
        "invoices": backend.get_invoices(),
        "reminder_drafts": backend.get_drafts(),
        "processed_invoice_ids": backend.get_processed_ids(),
        "execution_logs": backend.get_logs(),
        "recurring_schedules": backend.get_recurring_schedules(),
        "checkouts": backend.get_checkouts(),
    }


def restore_backup_bundle(
    backend: JsonStorageBackend | SupabaseStorageBackend,
    bundle: dict[str, Any],
) -> dict[str, int]:
    """Validate and restore collections from a backup bundle."""
    if not isinstance(bundle, dict):
        raise ValueError("Backup bundle must be a JSON object.")

    invoices = normalize_records(bundle.get("invoices", []))
    drafts = normalize_records(bundle.get("reminder_drafts", []))
    processed = [str(x) for x in bundle.get("processed_invoice_ids", []) if x is not None]
    logs = normalize_records(bundle.get("execution_logs", []))
    recurring = normalize_records(bundle.get("recurring_schedules", []))
    checkouts = normalize_records(bundle.get("checkouts", []))

    backend.save_invoices(invoices)
    backend.save_drafts(drafts)
    backend.save_processed_ids(processed)
    backend.save_logs(logs)
    backend.save_recurring_schedules(recurring)
    backend.save_checkouts(checkouts)

    return {
        "invoices": len(invoices),
        "reminder_drafts": len(drafts),
        "processed_invoice_ids": len(set(processed)),
        "execution_logs": len(logs),
        "recurring_schedules": len(recurring),
        "checkouts": len(checkouts),
    }


def migrate_json_to_supabase(
    json_backend: JsonStorageBackend,
    supabase_backend: SupabaseStorageBackend,
) -> dict[str, int]:
    """Migrate existing local JSON records into Supabase PostgreSQL without losing data."""
    bundle = export_backup_bundle(json_backend)
    return restore_backup_bundle(supabase_backend, bundle)
