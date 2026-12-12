import calendar
import html
import importlib
import json
import os
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
_BASE_DIR_STR = str(BASE_DIR)
if sys.path[:1] != [_BASE_DIR_STR]:
    if _BASE_DIR_STR in sys.path:
        sys.path.remove(_BASE_DIR_STR)
    sys.path.insert(0, _BASE_DIR_STR)


def _ensure_local_module(module_name: str, required_attrs: tuple[str, ...] = ()):
    """Guard against third-party module shadowing or stale Streamlit hot-reload caches."""
    expected_path = (BASE_DIR / f"{module_name}.py").resolve()
    mod = sys.modules.get(module_name)
    if mod is not None:
        mod_file = getattr(mod, "__file__", None)
        if not mod_file or Path(mod_file).resolve() != expected_path:
            del sys.modules[module_name]
            mod = None
        elif any(not hasattr(mod, attr) for attr in required_attrs):
            return importlib.reload(mod)
    if mod is None:
        return importlib.import_module(module_name)
    return mod


_ensure_local_module("logger", ("log_event",))
_ensure_local_module("storage", ("get_storage", "export_backup_bundle", "restore_backup_bundle"))
_ensure_local_module("validator", ("validate_invoice", "validate_recurring_schedule"))

import pandas as pd
import streamlit as st

import logger
from storage import (
    export_backup_bundle,
    file_lock,
    get_storage,
    normalize_records,
    resolve_supabase_credentials,
    restore_backup_bundle,
)
from validator import validate_invoice, validate_recurring_schedule


# =========================================================
# CONFIG
# =========================================================

st.set_page_config(
    page_title="FINNOVA | Invoice Management",
    page_icon="🧾",
    layout="wide",
    initial_sidebar_state="collapsed",
)

DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"
LOG_FILE = OUTPUT_DIR / "execution_log.json"
AUTOMATION_LOCK = OUTPUT_DIR / "automation.lock"

logger.LOG_FILE = str(LOG_FILE)

CURRENCY_SYMBOLS = {
    "INR": "₹",
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
}

today = date.today()


# =========================================================
# RESPONSIVE CSS & DESIGN SYSTEM
# =========================================================

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

*, *::before, *::after {
    font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    box-sizing: border-box;
}

html, body, .stApp {
    background: #EDECF7;
    overflow-x: hidden;
    max-width: 100vw;
}

.block-container {
    max-width: 1440px;
    padding: 1rem 1.25rem 2.25rem;
}

#MainMenu, footer {
    visibility: hidden;
}

header[data-testid="stHeader"] {
    background: transparent;
}

/* Subtle tab transition */
@keyframes tabFadeSlide {
    0% {
        opacity: 0;
        transform: translateY(8px);
    }
    100% {
        opacity: 1;
        transform: translateY(0);
    }
}

div[class*="st-key-page_"] {
    animation: tabFadeSlide 0.28s cubic-bezier(0.22, 1, 0.36, 1) both;
}

/* Global light text contrast */
.stApp,
.stApp p,
.stApp h1,
.stApp h2,
.stApp h3,
.stApp h4,
.stApp label,
.stApp .stMarkdown,
div[data-testid="stCaptionContainer"] p {
    color: #202033;
}

div[data-testid="stCaptionContainer"] p {
    color: #6B6B82 !important;
}

/* Brand */
.brand {
    display: flex;
    align-items: center;
    gap: 10px;
}

.brand-logo {
    background: linear-gradient(135deg, #7868F5, #4C35D8);
    color: white;
    font-size: 22px;
    font-weight: 800;
    width: 40px;
    height: 40px;
    border-radius: 12px;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.brand-name {
    color: #1E1E30;
    font-size: 18px;
    font-weight: 800;
    line-height: 1.1;
}

.brand-subtitle {
    color: #6B6B82;
    font-size: 10px;
    margin-top: 2px;
}

.storage-pill {
    display: inline-block;
    margin-top: 4px;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 10px;
    font-weight: 600;
    background: #E2DFF7;
    color: #4635C6;
}

/* Navigation */
div[data-testid="stRadio"] > div {
    display: flex !important;
    flex-wrap: wrap !important;
    gap: 4px !important;
    background: #222338;
    border-radius: 26px;
    padding: 5px;
    box-shadow: 0 6px 18px rgba(25, 26, 45, 0.14);
}

div[data-testid="stRadio"] label,
div[data-testid="stRadio"] label p,
div[data-testid="stRadio"] label span {
    color: #E2E0F5 !important;
    -webkit-text-fill-color: #E2E0F5 !important;
    font-size: 13px !important;
    font-weight: 500 !important;
}

div[data-testid="stRadio"] label {
    min-height: 44px !important;
    padding: 8px 16px !important;
    border-radius: 22px !important;
    cursor: pointer !important;
    display: inline-flex !important;
    align-items: center !important;
    justify-content: center !important;
    transition: background 0.22s ease, transform 0.22s ease, box-shadow 0.22s ease !important;
}

div[data-testid="stRadio"] label:hover {
    background: rgba(255, 255, 255, 0.12) !important;
    transform: translateY(-1px);
}

div[data-testid="stRadio"] label:hover,
div[data-testid="stRadio"] label:hover p,
div[data-testid="stRadio"] label:hover span {
    color: #FFFFFF !important;
    -webkit-text-fill-color: #FFFFFF !important;
}

div[data-testid="stRadio"] label:has(input:checked) {
    background: linear-gradient(135deg, #6954F1, #4F39DA) !important;
    box-shadow: 0 6px 16px rgba(96, 75, 236, 0.45);
    transform: translateY(-1px);
}

div[data-testid="stRadio"] label:has(input:checked),
div[data-testid="stRadio"] label:has(input:checked) p,
div[data-testid="stRadio"] label:has(input:checked) span {
    color: #FFFFFF !important;
    -webkit-text-fill-color: #FFFFFF !important;
    font-weight: 600 !important;
}

div[data-testid="stRadio"] input,
div[data-testid="stRadio"] label > div:first-child {
    display: none !important;
}

/* Headings */
.page-title {
    font-size: 30px;
    font-weight: 800;
    color: #202033;
    letter-spacing: -0.6px;
    line-height: 1.15;
}

.page-subtitle {
    color: #6B6B82;
    font-size: 13px;
    margin-top: 4px;
}

/* Metrics */
.metric-card {
    background: white;
    border: 1px solid #EBEAF4;
    border-radius: 18px;
    padding: 17px;
    min-height: 132px;
    box-shadow: 0 4px 15px rgba(40, 35, 90, 0.04);
    transition: transform 0.22s cubic-bezier(0.34, 1.56, 0.64, 1), box-shadow 0.22s ease;
}

.metric-card:hover {
    transform: translateY(-3px);
    box-shadow: 0 10px 24px rgba(40, 35, 90, 0.09);
}

.metric-label {
    color: #5E5E75;
    font-size: 12px;
    font-weight: 600;
}

.metric-value {
    color: #202033;
    font-size: 23px;
    font-weight: 800;
    margin-top: 12px;
    word-break: break-word;
}

.metric-foot {
    color: #6F6F87;
    font-size: 11px;
    margin-top: 6px;
}

/* Panels */
.st-key-left_invoice_panel,
.panel {
    background: #191A2D;
    border-radius: 22px;
    padding: 18px;
    color: white;
    box-shadow: 0 10px 28px rgba(25, 26, 45, 0.14);
}

.panel-title {
    font-size: 16px;
    font-weight: 700;
    color: white !important;
}

.panel-subtitle {
    font-size: 12px;
    color: #B4B4CC !important;
    margin-top: 2px;
    margin-bottom: 10px;
}

/* Invoice cards */
.invoice-card {
    background: #25263B;
    border: 1px solid #303148;
    border-radius: 13px;
    padding: 12px;
    margin-bottom: 8px;
    transition: transform 0.2s cubic-bezier(0.34, 1.56, 0.64, 1), box-shadow 0.2s ease, border-color 0.2s ease;
}

.invoice-card:hover {
    transform: translateY(-2px);
    border-color: #5C4EE8;
    box-shadow: 0 6px 16px rgba(0, 0, 0, 0.25);
}

.invoice-card-selected {
    background: linear-gradient(110deg, #6C58F3, #5140D8);
    border: 1px solid #8877FF;
    border-radius: 13px;
    padding: 12px;
    margin-bottom: 8px;
    box-shadow: 0 8px 20px rgba(96, 76, 238, 0.35);
    transition: transform 0.2s cubic-bezier(0.34, 1.56, 0.64, 1), box-shadow 0.2s ease;
}

.invoice-card-selected:hover {
    transform: translateY(-2px);
}

.invoice-card-title {
    font-size: 13px;
    color: white;
    font-weight: 700;
}

.invoice-card-sub {
    font-size: 11px;
    color: #D2D1E5;
    margin-top: 4px;
    overflow-wrap: anywhere;
}

.invoice-card-amount {
    font-size: 13px;
    font-weight: 700;
    color: white;
    margin-top: 5px;
}

/* Details */
.details-panel {
    background: linear-gradient(135deg, #6557CE, #7770C8);
    border: 1px solid #8980DB;
    border-radius: 20px;
    padding: 22px;
    color: white;
}

.details-header-grid {
    display: flex;
    justify-content: space-between;
    gap: 15px;
    flex-wrap: wrap;
}

.details-cards-grid {
    display: flex;
    gap: 10px;
    flex-wrap: wrap;
}

.details-label {
    color: #E2DFFA;
    font-size: 11px;
}

.details-value {
    color: white;
    font-size: 15px;
    font-weight: 700;
    margin-top: 4px;
    overflow-wrap: anywhere;
}

.details-amount-card {
    background: rgba(255, 255, 255, 0.16);
    border: 1px solid rgba(255, 255, 255, 0.16);
    border-radius: 13px;
    padding: 14px;
    min-height: 82px;
    flex: 1 1 160px;
}

.details-amount {
    font-size: 16px;
    font-weight: 800;
    color: white;
    margin-top: 4px;
}

.details-caption {
    color: #EAE7FC;
    font-size: 11px;
    margin-top: 6px;
}

/* Touch-accessible Pop-up Buttons */
.stButton > button,
.stDownloadButton > button,
.stFormSubmitButton > button {
    border-radius: 12px !important;
    border: 1px solid #DFDCF2 !important;
    background: #FFFFFF !important;
    color: #2B2A42 !important;
    font-size: 13px !important;
    font-weight: 600 !important;
    min-height: 44px !important;
    padding: 0.45rem 0.9rem !important;
    box-shadow: 0 4px 12px rgba(40, 35, 90, 0.08) !important;
    transition: transform 0.22s cubic-bezier(0.34, 1.56, 0.64, 1),
                box-shadow 0.22s ease,
                background 0.22s ease,
                border-color 0.22s ease,
                color 0.22s ease !important;
}

.stButton > button:hover,
.stDownloadButton > button:hover,
.stFormSubmitButton > button:hover {
    background: #F3F0FF !important;
    color: #533CE6 !important;
    border-color: #C7BDFD !important;
    transform: translateY(-2px) scale(1.015) !important;
    box-shadow: 0 10px 22px rgba(88, 66, 235, 0.20) !important;
}

.stButton > button:active,
.stDownloadButton > button:active,
.stFormSubmitButton > button:active {
    transform: translateY(0px) scale(0.98) !important;
    box-shadow: 0 3px 8px rgba(88, 66, 235, 0.15) !important;
}

.stButton > button[kind="primary"],
.stButton > button[data-testid="stBaseButton-primary"],
.stFormSubmitButton > button[kind="primary"],
.stFormSubmitButton > button[data-testid="stBaseButton-primaryFormSubmit"] {
    background: linear-gradient(135deg, #6852EF, #5038DB) !important;
    color: #FFFFFF !important;
    border: none !important;
    box-shadow: 0 6px 18px rgba(88, 66, 235, 0.35) !important;
}

.stButton > button[kind="primary"]:hover,
.stButton > button[data-testid="stBaseButton-primary"]:hover,
.stFormSubmitButton > button[kind="primary"]:hover,
.stFormSubmitButton > button[data-testid="stBaseButton-primaryFormSubmit"]:hover {
    background: linear-gradient(135deg, #7460F7, #5941E6) !important;
    color: #FFFFFF !important;
    transform: translateY(-2px) scale(1.015) !important;
    box-shadow: 0 12px 26px rgba(88, 66, 235, 0.45) !important;
}

/* Inputs & Selects */
.stSelectbox label,
.stTextInput label,
.stDateInput label,
.stNumberInput label,
.stTextArea label,
.stFileUploader label {
    color: #46465E !important;
    font-size: 12px !important;
    font-weight: 600 !important;
}

div[data-baseweb="input"],
div[data-baseweb="base-input"],
div[data-baseweb="select"] > div {
    min-height: 44px !important;
    border-radius: 11px !important;
    border: 1px solid #DFDCF0 !important;
    background: #FFFFFF !important;
    color: #202033 !important;
}

div[data-baseweb="input"] input,
div[data-baseweb="base-input"] input,
div[data-baseweb="textarea"] textarea,
div[data-baseweb="select"] span,
div[data-baseweb="select"] div {
    color: #202033 !important;
    -webkit-text-fill-color: #202033 !important;
}

div[data-baseweb="input"] input::placeholder,
div[data-baseweb="textarea"] textarea::placeholder {
    color: #8C8CA3 !important;
    -webkit-text-fill-color: #8C8CA3 !important;
}

div[data-baseweb="select"] svg,
div[data-baseweb="input"] svg {
    fill: #4A4A68 !important;
    color: #4A4A68 !important;
}

div[data-baseweb="popover"],
ul[role="listbox"] {
    background: #FFFFFF !important;
    color: #202033 !important;
    border-radius: 12px !important;
}

li[role="option"] {
    color: #202033 !important;
    background: #FFFFFF !important;
    min-height: 40px !important;
}

li[role="option"]:hover,
li[role="option"][aria-selected="true"] {
    background: #F0EDFF !important;
    color: #5038DB !important;
}

div[data-testid="stTextArea"] textarea {
    background: #FFFFFF !important;
    color: #202033 !important;
    -webkit-text-fill-color: #202033 !important;
    border-radius: 12px !important;
    border: 1px solid #E4E1F2 !important;
}

div[data-testid="stForm"],
div[data-testid="stVerticalBlockBorderWrapper"] {
    background: #FFFFFF;
    border-color: #E4E1F2 !important;
    border-radius: 18px !important;
}

div[data-testid="stExpander"] {
    background: #FFFFFF !important;
    border: 1px solid #E8E6F2 !important;
    border-radius: 14px !important;
}

div[data-testid="stExpander"] summary {
    min-height: 44px !important;
}

div[data-testid="stExpander"] summary,
div[data-testid="stExpander"] summary p,
div[data-testid="stExpander"] summary svg {
    color: #202033 !important;
    fill: #202033 !important;
}

div[data-testid="stMetric"] {
    background: #FFFFFF;
    border: 1px solid #EBEAF4;
    border-radius: 16px;
    padding: 14px 18px;
}

div[data-testid="stMetric"] label,
div[data-testid="stMetricValue"] {
    color: #202033 !important;
}

div[data-testid="stDataFrame"] {
    max-width: 100% !important;
    overflow-x: auto !important;
    border-radius: 14px;
}

.schedule-meta {
    font-size: 13px;
    color: #2E2E45;
    line-height: 1.5;
    overflow-wrap: anywhere;
}

hr {
    border-color: #E8E6F2;
}

/* =========================================================
   RESPONSIVE BREAKPOINTS
   ========================================================= */

/* Large Screens (1441px+) */
@media (min-width: 1441px) {
    .block-container {
        max-width: 1520px;
        padding: 1.25rem 2rem 2.5rem;
    }
}

/* Small Laptops (769px - 1024px) */
@media (max-width: 1024px) {
    .block-container {
        padding: 0.9rem 1rem 2rem;
    }
    .page-title {
        font-size: 26px;
    }
    .metric-value {
        font-size: 20px;
    }
    div[data-testid="stRadio"] label {
        padding: 8px 12px !important;
        font-size: 12px !important;
    }
}

/* Tablets (481px - 768px) */
@media (max-width: 768px) {
    .block-container {
        padding: 0.75rem 0.85rem 1.75rem;
    }
    div[data-testid="stHorizontalBlock"] {
        flex-wrap: wrap !important;
        gap: 0.75rem !important;
    }
    div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {
        min-width: calc(50% - 0.75rem) !important;
        flex: 1 1 calc(50% - 0.75rem) !important;
    }
    div[data-testid="stRadio"] > div {
        border-radius: 18px !important;
        padding: 6px !important;
        justify-content: center !important;
    }
    div[data-testid="stRadio"] label {
        flex: 1 1 auto !important;
        min-width: 96px !important;
    }
    .details-panel {
        padding: 16px;
    }
    .details-amount-card {
        flex: 1 1 140px;
    }
}

/* Standard Phones (376px - 480px) */
@media (max-width: 480px) {
    .block-container {
        padding: 0.65rem 0.7rem 1.5rem;
    }
    div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {
        min-width: 100% !important;
        flex: 1 1 100% !important;
    }
    .page-title {
        font-size: 23px;
    }
    .metric-card {
        min-height: auto;
        padding: 14px;
    }
    .metric-value {
        font-size: 20px;
        margin-top: 8px;
    }
    div[data-testid="stRadio"] label {
        flex: 1 1 calc(50% - 6px) !important;
        font-size: 12px !important;
        padding: 8px 10px !important;
    }
    .details-amount-card {
        flex: 1 1 100%;
        min-height: auto;
    }
}

/* Small Phones (320px - 375px) */
@media (max-width: 375px) {
    .block-container {
        padding: 0.55rem 0.55rem 1.25rem;
    }
    .brand-name {
        font-size: 16px;
    }
    .page-title {
        font-size: 21px;
    }
    .st-key-left_invoice_panel,
    .panel {
        padding: 14px;
        border-radius: 16px;
    }
    .details-panel {
        padding: 14px;
        border-radius: 16px;
    }
}

/* Accessibility: Reduced Motion */
@media (prefers-reduced-motion: reduce) {
    *, *::before, *::after {
        animation-duration: 0.001ms !important;
        animation-iteration-count: 1 !important;
        transition-duration: 0.001ms !important;
    }
    .stButton > button:hover,
    .stDownloadButton > button:hover,
    .stFormSubmitButton > button:hover,
    .metric-card:hover,
    .invoice-card:hover,
    .invoice-card-selected:hover {
        transform: none !important;
    }
}
</style>
""", unsafe_allow_html=True)


# =========================================================
# HELPERS
# =========================================================

storage = get_storage(DATA_DIR, OUTPUT_DIR)


def safe(value):
    return html.escape(str(value))


def format_currency(amount, currency="INR"):
    symbol = CURRENCY_SYMBOLS.get(str(currency or "INR").upper(), f"{str(currency).upper()} ")
    prefix = f"{symbol} " if len(symbol) == 1 else symbol
    try:
        return f"{prefix}{float(amount):,.2f}"
    except (ValueError, TypeError):
        return f"{prefix}0.00"


def parse_date(value):
    try:
        return date.fromisoformat(str(value))
    except (ValueError, TypeError):
        return None


def get_email(draft):
    return draft.get("customer_email", draft.get("email", "N/A"))


def get_subject(draft):
    return draft.get("email_subject", draft.get("subject", "Payment Reminder"))


def get_body(draft):
    return draft.get("email_body", draft.get("body", ""))


def render_html(content):
    cleaned = "\n".join(line.strip() for line in content.splitlines() if line.strip())
    st.markdown(cleaned, unsafe_allow_html=True)


def record_log(invoice_id, status, action, details=None):
    entry = {
        "timestamp": pd.Timestamp.now().isoformat(),
        "invoice_id": invoice_id,
        "status": status,
        "action": action,
        "details": details,
    }
    storage.append_log(entry)


def advance_billing_date(current_due, frequency):
    if frequency == "Weekly":
        return current_due + timedelta(days=7)

    months = 3 if frequency == "Quarterly" else 1
    total_months = (current_due.month - 1) + months
    year = current_due.year + (total_months // 12)
    month = (total_months % 12) + 1
    day = min(current_due.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def next_checkout_id(checkouts_list):
    existing = {str(c.get("checkout_id", "")) for c in checkouts_list}
    num = 101
    while f"CHK-{num}" in existing:
        num += 1
    return f"CHK-{num}"


def generate_invoice_from_schedule(schedule, invoices_list):
    new_id = storage.reserve_next_invoice_id("INV-REC-")
    while any(str(i.get("invoice_id", "")) == new_id for i in invoices_list):
        suffix = int(new_id.split("-")[-1]) + 1
        new_id = f"INV-REC-{suffix}"

    due_obj = parse_date(schedule.get("next_billing_date")) or today
    new_invoice = {
        "invoice_id": new_id,
        "customer_name": schedule["customer_name"],
        "customer_email": schedule["customer_email"],
        "amount": float(schedule["amount"]),
        "currency": schedule.get("currency", "INR"),
        "due_date": due_obj.isoformat(),
        "payment_status": "unpaid",
    }

    invoices_list.append(new_invoice)
    next_due = advance_billing_date(due_obj, schedule.get("frequency", "Monthly"))
    schedule["next_billing_date"] = next_due.isoformat()
    schedule["last_generated"] = today.isoformat()

    record_log(
        new_id,
        "CREATED",
        "RECURRING_INVOICE_GENERATED",
        {
            "schedule_id": schedule.get("schedule_id"),
            "next_billing_date": schedule["next_billing_date"],
        },
    )
    return new_invoice


def run_automation():
    if st.session_state.get("automation_running"):
        st.session_state["automation_error"] = "Automation is already running. Please wait."
        return

    st.session_state["automation_running"] = True
    before_logs = len(storage.get_logs())
    try:
        sub_env = os.environ.copy()
        sb_url, sb_key = resolve_supabase_credentials()
        if sb_url and sb_key:
            sub_env["SUPABASE_URL"] = sb_url
            sub_env["SUPABASE_KEY"] = sb_key

        with file_lock(AUTOMATION_LOCK, timeout=5.0):
            result = subprocess.run(
                [sys.executable, str(BASE_DIR / "main.py")],
                cwd=str(BASE_DIR),
                env=sub_env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=120,
            )

        if result.returncode == 0:
            all_logs = storage.get_logs()
            new_logs = all_logs[before_logs:]

            created = sum(1 for entry in new_logs if entry.get("action") == "REMINDER_DRAFT_CREATED")
            skipped = sum(1 for entry in new_logs if entry.get("status") == "SKIPPED")
            invalid = sum(1 for entry in new_logs if entry.get("status") == "INVALID")
            failed = sum(1 for entry in new_logs if entry.get("status") == "FAILED")

            st.session_state["automation_success"] = (
                f"Automation completed: {created} new draft(s) created, "
                f"{skipped} skipped, {invalid} invalid, {failed} failed."
            )
            st.session_state["automation_output"] = result.stdout.strip()
            st.session_state["automation_error"] = None
        else:
            st.session_state["automation_success"] = None
            st.session_state["automation_output"] = (result.stderr or result.stdout or "").strip()
            st.session_state["automation_error"] = (
                result.stderr or result.stdout or "Automation failed."
            )

    except TimeoutError:
        st.session_state["automation_success"] = None
        st.session_state["automation_output"] = None
        st.session_state["automation_error"] = (
            "Another automation run is currently in progress."
        )

    except subprocess.TimeoutExpired:
        st.session_state["automation_success"] = None
        st.session_state["automation_output"] = None
        st.session_state["automation_error"] = (
            "Automation timed out after 120 seconds."
        )

    except Exception as error:
        st.session_state["automation_success"] = None
        st.session_state["automation_output"] = None
        st.session_state["automation_error"] = str(error)

    finally:
        st.session_state["automation_running"] = False


def render_automation_feedback():
    if st.session_state.get("automation_success"):
        st.success(st.session_state["automation_success"])

    if st.session_state.get("automation_error"):
        st.error(st.session_state["automation_error"])

    if st.session_state.get("automation_output"):
        with st.expander("📄 View Automation Run Log Output", expanded=False):
            st.code(st.session_state["automation_output"], language="text")


def render_metric_cards(cards):
    cols = st.columns(len(cards))
    for col, item in zip(cols, cards):
        with col:
            render_html(f"""
            <div class="metric-card">
                <div class="metric-label">{safe(item[0])} {safe(item[2])}</div>
                <div class="metric-value">{safe(item[1])}</div>
                <div class="metric-foot">{safe(item[3])}</div>
            </div>
            """)


# =========================================================
# LOAD DATA (single read per script rerun)
# =========================================================

invoices = storage.get_invoices()
drafts = storage.get_drafts()
logs = storage.get_logs()
processed_ids = storage.get_processed_ids()
recurring_schedules = storage.get_recurring_schedules()
checkouts = storage.get_checkouts()


# =========================================================
# HEADER / NAVIGATION
# =========================================================

header_col, nav_col = st.columns([1.2, 3.2], vertical_alignment="center")

with header_col:
    render_html(f"""
    <div class="brand">
        <div class="brand-logo">F</div>
        <div>
            <div class="brand-name">FINNOVA</div>
            <div class="brand-subtitle">Smart Finance. Better Business.</div>
            <span class="storage-pill">Storage: {safe(storage.name)}</span>
        </div>
    </div>
    """)

with nav_col:
    page = st.radio(
        "Navigation",
        ["Overview", "Invoices", "Payments", "Recurring", "Checkouts"],
        horizontal=True,
        label_visibility="collapsed",
        key="main_navigation",
    )

st.markdown("<br>", unsafe_allow_html=True)


# =========================================================
# METRICS
# =========================================================

overdue = [
    inv for inv in invoices
    if str(inv.get("payment_status", "")).lower() in ["unpaid", "pending"]
    and parse_date(inv.get("due_date")) is not None
    and parse_date(inv.get("due_date")) < today
]

due_next_month = [
    inv for inv in invoices
    if str(inv.get("payment_status", "")).lower() in ["unpaid", "pending"]
    and parse_date(inv.get("due_date")) is not None
    and today <= parse_date(inv.get("due_date")) <= today + timedelta(days=30)
]

paid = [
    inv for inv in invoices
    if str(inv.get("payment_status", "")).lower() == "paid"
]

unpaid = [
    inv for inv in invoices
    if str(inv.get("payment_status", "")).lower() in ["unpaid", "pending"]
]

overdue_amount = sum(float(i.get("amount", 0) or 0) for i in overdue)
due_next_month_amount = sum(float(i.get("amount", 0) or 0) for i in due_next_month)
paid_amount = sum(float(i.get("amount", 0) or 0) for i in paid)

metric_data = [
    ("Overdue", format_currency(overdue_amount), "🔴", f"{len(overdue)} overdue invoice(s)"),
    ("Due Within Next 30 Days", format_currency(due_next_month_amount), "📅", f"{len(unpaid)} total unpaid/pending"),
    ("Pending Reminder Drafts", str(sum(1 for d in drafts if d.get("reminder_status") == "PENDING_APPROVAL")), "📩", f"{len(drafts)} total draft(s)"),
    ("Paid Invoices Total", format_currency(paid_amount), "💳", f"{len(paid)} paid invoice(s)"),
]


# =========================================================
# PAGE: OVERVIEW
# =========================================================

if page == "Overview":
    with st.container(key=f"page_{page}"):
        render_html("""
        <div class="page-title">Overview</div>
        <div class="page-subtitle">Your invoice workflow, reminders, and automation summary at a glance.</div>
        """)
        st.markdown("<br>", unsafe_allow_html=True)

        render_metric_cards(metric_data)
        st.markdown("<br>", unsafe_allow_html=True)

        run_col, reset_col = st.columns([1.4, 1.2])

        with run_col:
            if st.button("▶ Run Automation", type="primary", width="stretch", key="overview_run_btn"):
                with st.spinner("Running workflow..."):
                    run_automation()
                st.rerun()

        with reset_col:
            if st.button("🔄 Reset Processed History", width="stretch", key="overview_reset_btn"):
                st.session_state["confirm_reset_processed"] = True

        if st.session_state.get("confirm_reset_processed", False):
            with st.container(border=True):
                st.warning(
                    "Confirm clearing processed invoice history? Existing overdue invoices will be "
                    "re-evaluated on the next automation run."
                )
                rconf1, rconf2 = st.columns(2)
                with rconf1:
                    if st.button("✅ Confirm Reset", type="primary", width="stretch", key="confirm_reset_yes"):
                        storage.save_processed_ids([])
                        record_log("SYSTEM", "RESET", "PROCESSED_HISTORY_CLEARED")
                        st.session_state["confirm_reset_processed"] = False
                        st.session_state["automation_success"] = (
                            "Processed invoice history cleared. Click 'Run Automation' to re-evaluate overdue invoices."
                        )
                        st.session_state["automation_output"] = None
                        st.session_state["automation_error"] = None
                        st.rerun()
                with rconf2:
                    if st.button("❌ Cancel", width="stretch", key="confirm_reset_no"):
                        st.session_state["confirm_reset_processed"] = False
                        st.rerun()

        render_automation_feedback()

        st.subheader("Invoice Summary")

        if invoices:
            st.dataframe(
                pd.DataFrame(invoices),
                width="stretch",
                hide_index=True,
            )
        else:
            st.info("No invoice records found. Create an invoice in the Invoices tab.")

        with st.expander("💾 Backup & Restore Data"):
            backup_payload = json.dumps(
                export_backup_bundle(storage),
                indent=2,
                ensure_ascii=False,
            ).encode("utf-8")

            st.download_button(
                "⬇ Download Full Backup JSON",
                data=backup_payload,
                file_name=f"finnova_backup_{today.isoformat()}.json",
                mime="application/json",
                key="download_backup_btn",
            )

            uploaded_backup = st.file_uploader(
                "Restore from Backup JSON",
                type=["json"],
                key="restore_backup_uploader",
            )
            if uploaded_backup is not None:
                if st.button("⚠️ Restore Backup Now", type="primary", key="confirm_restore_btn"):
                    try:
                        bundle = json.loads(uploaded_backup.getvalue().decode("utf-8"))
                        counts = restore_backup_bundle(storage, bundle)
                        st.success(
                            f"Restored {counts['invoices']} invoices, "
                            f"{counts['recurring_schedules']} schedules, "
                            f"{counts['checkouts']} checkouts."
                        )
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Could not restore backup: {exc}")


# =========================================================
# PAGE: INVOICES
# =========================================================

elif page == "Invoices":
    with st.container(key=f"page_{page}"):
        title_col, create_col = st.columns([3, 1], vertical_alignment="center")

        with title_col:
            render_html("""
            <div class="page-title">Invoices</div>
            <div class="page-subtitle">
                Create, edit, filter, and manage all your invoices in one place.
            </div>
            """)

        with create_col:
            if st.button(
                "＋ Create an Invoice",
                type="primary",
                width="stretch",
                key="open_create_invoice_btn",
            ):
                st.session_state["show_create_invoice"] = True
                st.session_state["editing_invoice_id"] = None
                st.session_state["confirm_delete_invoice_id"] = None

        # ---------------- CREATE INVOICE FORM ----------------

        if st.session_state.get("show_create_invoice", False):
            with st.container(border=True):
                st.subheader("Create New Invoice")

                with st.form("create_invoice_form"):
                    col1, col2 = st.columns(2)

                    with col1:
                        new_invoice_id = st.text_input("Invoice ID")
                        customer_name = st.text_input("Customer Name")
                        customer_email = st.text_input("Customer Email")
                        currency = st.selectbox("Currency", ["INR", "USD", "EUR", "GBP"])

                    with col2:
                        amount = st.number_input(
                            "Invoice Amount",
                            min_value=0.01,
                            value=1000.00,
                            step=100.00,
                        )
                        due_date = st.date_input("Due Date", value=today)
                        payment_status = st.selectbox(
                            "Payment Status",
                            ["unpaid", "paid", "pending"],
                        )

                    save_col, cancel_col = st.columns(2)
                    with save_col:
                        save_invoice = st.form_submit_button("Save Invoice", type="primary")
                    with cancel_col:
                        cancel_invoice = st.form_submit_button("Cancel")

                    if save_invoice:
                        new_invoice = {
                            "invoice_id": new_invoice_id.strip(),
                            "customer_name": customer_name.strip(),
                            "customer_email": customer_email.strip(),
                            "amount": float(amount),
                            "currency": currency,
                            "due_date": due_date.isoformat(),
                            "payment_status": payment_status,
                        }

                        is_valid, validation_errors = validate_invoice(new_invoice)
                        if not is_valid:
                            for err in validation_errors:
                                st.error(err)
                        elif any(i.get("invoice_id") == new_invoice["invoice_id"] for i in invoices):
                            st.error("This invoice ID already exists.")
                        else:
                            invoices.append(new_invoice)
                            storage.save_invoices(invoices)
                            record_log(new_invoice["invoice_id"], "CREATED", "INVOICE_CREATED")
                            st.session_state["show_create_invoice"] = False
                            st.success("Invoice created successfully!")
                            st.rerun()

                    if cancel_invoice:
                        st.session_state["show_create_invoice"] = False
                        st.rerun()

        st.markdown("<br>", unsafe_allow_html=True)
        render_metric_cards(metric_data)
        st.markdown("<br>", unsafe_allow_html=True)

        filter_cols = st.columns([1.2, 1.2, 1.2, 1.2, 2])

        with filter_cols[0]:
            status_filter = st.selectbox(
                "Invoice Status",
                ["All Invoices", "Unpaid", "Paid", "Pending"],
                key="invoice_status_filter",
            )

        with filter_cols[1]:
            customers = sorted({str(i.get("customer_name", "Unknown")) for i in invoices})
            customer_filter = st.selectbox(
                "Customer",
                ["All Customers"] + customers,
                key="invoice_customer_filter",
            )

        with filter_cols[2]:
            from_date = st.date_input("From Date", value=None, key="invoice_from_date")

        with filter_cols[3]:
            to_date = st.date_input("To Date", value=None, key="invoice_to_date")

        with filter_cols[4]:
            search = st.text_input(
                "Search Invoice",
                placeholder="Enter invoice ID or customer...",
                key="invoice_search",
            )

        filtered = []
        for invoice in invoices:
            status = str(invoice.get("payment_status", "")).lower()
            if status_filter != "All Invoices" and status != status_filter.lower():
                continue
            if customer_filter != "All Customers" and invoice.get("customer_name") != customer_filter:
                continue

            invoice_due_date = parse_date(invoice.get("due_date"))
            if from_date and (invoice_due_date is None or invoice_due_date < from_date):
                continue
            if to_date and (invoice_due_date is None or invoice_due_date > to_date):
                continue

            searchable = (
                str(invoice.get("invoice_id", ""))
                + " "
                + str(invoice.get("customer_name", ""))
                + " "
                + str(invoice.get("customer_email", ""))
            ).lower()
            if search and search.strip().lower() not in searchable:
                continue

            filtered.append(invoice)

        left_panel, right_panel = st.columns([1.05, 2.3], gap="medium")

        with left_panel:
            with st.container(key="left_invoice_panel"):
                panel_heading = (
                    "All Invoices"
                    if status_filter == "All Invoices"
                    else f"{status_filter} Invoices"
                )
                render_html(f"""
                <div class="panel-title">{safe(panel_heading)}</div>
                <div class="panel-subtitle">
                    Select an invoice to view, edit, or delete.
                </div>
                """)

                if not filtered:
                    st.info("No invoices match the filters.")
                    selected_invoice = None
                else:
                    options = [
                        f"{i.get('invoice_id', 'N/A')} | "
                        f"{i.get('customer_name', 'Unknown')} | "
                        f"{format_currency(i.get('amount', 0), i.get('currency', 'INR'))}"
                        for i in filtered
                    ]

                    selected_option = st.selectbox(
                        "Choose invoice",
                        options,
                        label_visibility="collapsed",
                        key="selected_invoice_option",
                    )

                    selected_invoice = filtered[options.index(selected_option)]

                    for invoice in filtered:
                        inv_id = invoice.get("invoice_id", "N/A")
                        customer = invoice.get("customer_name", "Unknown")
                        inv_curr = invoice.get("currency", "INR")
                        amount = format_currency(invoice.get("amount", 0), inv_curr)
                        payment_status_val = str(invoice.get("payment_status", "")).lower()
                        due = parse_date(invoice.get("due_date"))

                        if payment_status_val == "paid":
                            due_text = "Paid"
                        elif due:
                            days = (due - today).days
                            if days < 0:
                                due_text = f"Overdue by {abs(days)} days"
                            elif days == 0:
                                due_text = "Due today"
                            else:
                                due_text = f"Due in {days} days"
                        else:
                            due_text = "Due date unavailable"

                        selected = inv_id == selected_invoice.get("invoice_id")
                        card_class = "invoice-card-selected" if selected else "invoice-card"

                        render_html(f"""
                        <div class="{card_class}">
                            <div class="invoice-card-title">{safe(inv_id)}</div>
                            <div class="invoice-card-sub">{safe(customer)} · {safe(due_text)}</div>
                            <div class="invoice-card-amount">{safe(amount)}</div>
                        </div>
                        """)

        with right_panel:
            if selected_invoice is not None:
                invoice = selected_invoice
                invoice_id = invoice.get("invoice_id", "N/A")
                customer = invoice.get("customer_name", "Unknown")
                email = invoice.get("customer_email", invoice.get("email", "N/A"))
                inv_curr = invoice.get("currency", "INR")
                amount = format_currency(invoice.get("amount", 0), inv_curr)
                due_date = invoice.get("due_date", "N/A")
                status = str(invoice.get("payment_status") or "Unknown")

                matching_drafts = [
                    d for d in drafts if d.get("invoice_id") == invoice_id
                ]
                reminder_status = (
                    matching_drafts[-1].get("reminder_status", "PENDING_APPROVAL")
                    if matching_drafts
                    else "No Reminder Draft"
                )

                render_html(f"""
                <div class="details-panel">
                    <div class="details-header-grid">
                        <div>
                            <div class="details-label">Invoice Details</div>
                            <div class="details-value" style="font-size:24px;"># {safe(invoice_id)}</div>
                        </div>
                        <div>
                            <div class="details-label">Company</div>
                            <div class="details-value">{safe(customer)}</div>
                        </div>
                        <div>
                            <div class="details-label">Customer Email</div>
                            <div class="details-value" style="font-size:12px;">{safe(email)}</div>
                        </div>
                    </div>
                    <br>
                    <div class="details-cards-grid">
                        <div class="details-amount-card">
                            <div class="details-label">Invoice Amount</div>
                            <div class="details-amount">{safe(amount)}</div>
                            <div class="details-caption">Currency: {safe(inv_curr)}</div>
                        </div>
                        <div class="details-amount-card">
                            <div class="details-label">Due Date</div>
                            <div class="details-amount">{safe(due_date)}</div>
                            <div class="details-caption">Payment deadline</div>
                        </div>
                        <div class="details-amount-card">
                            <div class="details-label">Payment Status</div>
                            <div class="details-amount">{safe(status.upper())}</div>
                            <div class="details-caption">Current payment status</div>
                        </div>
                    </div>
                    <br>
                    <div class="details-label">Reminder Workflow Status</div>
                    <div class="details-value">{safe(reminder_status)}</div>
                </div>
                """)

                st.markdown("<br>", unsafe_allow_html=True)

                b1, b2, b3, b4 = st.columns(4)

                with b1:
                    if st.button("✏️ Edit", width="stretch", key="open_edit_invoice_btn"):
                        st.session_state["editing_invoice_id"] = invoice_id
                        st.session_state["confirm_delete_invoice_id"] = None

                with b2:
                    if st.button("🗑 Delete", width="stretch", key="open_delete_invoice_btn"):
                        st.session_state["confirm_delete_invoice_id"] = invoice_id
                        st.session_state["editing_invoice_id"] = None

                with b3:
                    if st.button("✉️ Draft", width="stretch", key="view_draft_btn"):
                        if matching_drafts:
                            st.session_state["selected_draft_invoice"] = invoice_id
                            st.success("Draft opened below.")
                        else:
                            st.warning("No draft exists for this invoice.")

                with b4:
                    if st.button("▶ Automate", type="primary", width="stretch", key="invoices_run_btn"):
                        with st.spinner("Running automation..."):
                            run_automation()
                        st.rerun()

                # ---------------- CONFIRM DELETE INVOICE ----------------

                if st.session_state.get("confirm_delete_invoice_id") == invoice_id:
                    with st.container(border=True):
                        st.warning(
                            f"Delete invoice **{invoice_id}** ({customer})? "
                            "This removes the invoice record and any pending checkout/processed reference."
                        )
                        dc1, dc2 = st.columns(2)
                        with dc1:
                            if st.button("✅ Confirm Delete", type="primary", width="stretch", key="confirm_delete_inv_yes"):
                                remaining_invoices = [
                                    inv for inv in invoices if inv.get("invoice_id") != invoice_id
                                ]
                                storage.save_invoices(remaining_invoices)

                                remaining_drafts = [
                                    d for d in drafts if d.get("invoice_id") != invoice_id
                                ]
                                storage.save_drafts(remaining_drafts)

                                remaining_processed = [
                                    pid for pid in processed_ids if pid != invoice_id
                                ]
                                storage.save_processed_ids(remaining_processed)

                                remaining_checkouts = [
                                    chk for chk in checkouts if chk.get("invoice_id") != invoice_id
                                ]
                                storage.save_checkouts(remaining_checkouts)

                                record_log(invoice_id, "DELETED", "INVOICE_DELETED")
                                st.session_state["confirm_delete_invoice_id"] = None
                                if st.session_state.get("selected_draft_invoice") == invoice_id:
                                    st.session_state["selected_draft_invoice"] = None
                                st.success(f"Invoice {invoice_id} deleted.")
                                st.rerun()
                        with dc2:
                            if st.button("❌ Cancel", width="stretch", key="confirm_delete_inv_no"):
                                st.session_state["confirm_delete_invoice_id"] = None
                                st.rerun()

                # ---------------- EDIT SAVED INVOICE FORM ----------------

                if st.session_state.get("editing_invoice_id") == invoice_id:
                    st.markdown("<br>", unsafe_allow_html=True)

                    with st.container(border=True):
                        st.subheader(f"Edit Invoice: {invoice_id}")

                        currency_options = ["INR", "USD", "EUR", "GBP"]
                        current_currency = str(inv_curr or "INR").upper()
                        if current_currency not in currency_options:
                            currency_options = [current_currency] + currency_options

                        status_options = ["unpaid", "paid", "pending"]
                        current_status = status.lower()
                        if current_status not in status_options:
                            current_status = "unpaid"

                        try:
                            current_amount = max(0.01, float(invoice.get("amount", 100.0)))
                        except (ValueError, TypeError):
                            current_amount = 100.0

                        current_due = parse_date(due_date) or today

                        with st.form(f"edit_invoice_form_{invoice_id}"):
                            ecol1, ecol2 = st.columns(2)

                            with ecol1:
                                edit_invoice_id = st.text_input("Invoice ID", value=str(invoice_id))
                                edit_customer_name = st.text_input("Customer Name", value=str(customer))
                                edit_customer_email = st.text_input("Customer Email", value=str(email))
                                edit_currency = st.selectbox(
                                    "Currency",
                                    currency_options,
                                    index=currency_options.index(current_currency),
                                )

                            with ecol2:
                                edit_amount = st.number_input(
                                    "Invoice Amount",
                                    min_value=0.01,
                                    value=current_amount,
                                    step=100.00,
                                )
                                edit_due_date = st.date_input("Due Date", value=current_due)
                                edit_status = st.selectbox(
                                    "Payment Status",
                                    status_options,
                                    index=status_options.index(current_status),
                                )
                                reevaluate = st.checkbox(
                                    "Re-evaluate in next automation run",
                                    value=(invoice_id in processed_ids),
                                )

                            esave_col, ecancel_col = st.columns(2)
                            with esave_col:
                                save_edit = st.form_submit_button("Save Changes", type="primary")
                            with ecancel_col:
                                cancel_edit = st.form_submit_button("Cancel")

                            if save_edit:
                                new_id = edit_invoice_id.strip()
                                updated_invoice = {
                                    "invoice_id": new_id,
                                    "customer_name": edit_customer_name.strip(),
                                    "customer_email": edit_customer_email.strip(),
                                    "amount": float(edit_amount),
                                    "currency": edit_currency,
                                    "due_date": edit_due_date.isoformat(),
                                    "payment_status": edit_status,
                                }

                                is_valid, validation_errors = validate_invoice(updated_invoice)
                                duplicate_id = (
                                    new_id != invoice_id
                                    and any(i.get("invoice_id") == new_id for i in invoices)
                                )

                                if duplicate_id:
                                    st.error("Another invoice already uses this Invoice ID.")
                                elif not is_valid:
                                    for err in validation_errors:
                                        st.error(err)
                                else:
                                    target_idx = invoices.index(invoice)
                                    invoices[target_idx] = updated_invoice
                                    storage.save_invoices(invoices)

                                    if new_id != invoice_id:
                                        for d in drafts:
                                            if d.get("invoice_id") == invoice_id:
                                                d["invoice_id"] = new_id
                                        storage.save_drafts(drafts)

                                        for chk in checkouts:
                                            if chk.get("invoice_id") == invoice_id:
                                                chk["invoice_id"] = new_id
                                        storage.save_checkouts(checkouts)

                                        processed_ids = [
                                            new_id if pid == invoice_id else pid
                                            for pid in processed_ids
                                        ]

                                    if reevaluate:
                                        processed_ids = [pid for pid in processed_ids if pid != new_id]
                                    storage.save_processed_ids(processed_ids)

                                    record_log(
                                        new_id,
                                        "UPDATED",
                                        "INVOICE_EDITED",
                                        {"previous_id": invoice_id} if new_id != invoice_id else None,
                                    )

                                    st.session_state["editing_invoice_id"] = None
                                    st.success(f"Invoice {new_id} updated.")
                                    st.rerun()

                            if cancel_edit:
                                st.session_state["editing_invoice_id"] = None
                                st.rerun()

            else:
                st.info("No invoice selected. Adjust filters or create a new invoice.")

        render_automation_feedback()

        selected_draft_invoice = st.session_state.get("selected_draft_invoice")
        if selected_draft_invoice:
            selected_drafts = [
                d for d in drafts if d.get("invoice_id") == selected_draft_invoice
            ]
            if selected_drafts:
                draft = selected_drafts[-1]
                st.markdown("<br>", unsafe_allow_html=True)
                st.subheader(f"Reminder Draft: {selected_draft_invoice}")
                st.write(f"**To:** {get_email(draft)}")
                st.write(f"**Subject:** {get_subject(draft)}")
                st.text_area(
                    "Message",
                    value=get_body(draft),
                    height=160,
                    disabled=True,
                    key="opened_reminder_body",
                )
                if st.button("Close Reminder Draft", key="close_opened_draft_btn"):
                    st.session_state["selected_draft_invoice"] = None
                    st.rerun()


# =========================================================
# PAGE: PAYMENTS
# =========================================================

elif page == "Payments":
    with st.container(key=f"page_{page}"):
        render_html("""
        <div class="page-title">Payments</div>
        <div class="page-subtitle">Track paid and pending/unpaid invoice balances.</div>
        """)
        st.markdown("<br>", unsafe_allow_html=True)

        if invoices:
            payments_df = pd.DataFrame(invoices)
            if "payment_status" in payments_df.columns:
                statuses = payments_df["payment_status"].fillna("").astype(str).str.lower()
                paid_df = payments_df[statuses == "paid"]
                pending_df = payments_df[statuses.isin(["unpaid", "pending"])]

                pay_metrics = [
                    ("Paid Invoices", str(len(paid_df)), "✅", format_currency(paid_amount)),
                    ("Unpaid / Pending", str(len(pending_df)), "⏳", format_currency(sum(float(i.get("amount", 0) or 0) for i in unpaid))),
                ]
                render_metric_cards(pay_metrics)
                st.markdown("<br>", unsafe_allow_html=True)

            st.dataframe(
                payments_df,
                width="stretch",
                hide_index=True,
            )
        else:
            st.info("No payment records available.")


# =========================================================
# PAGE: RECURRING
# =========================================================

elif page == "Recurring":
    with st.container(key=f"page_{page}"):
        title_col, add_col = st.columns([3, 1], vertical_alignment="center")

        with title_col:
            render_html("""
            <div class="page-title">Recurring</div>
            <div class="page-subtitle">
                Create, edit, pause, and generate recurring invoices directly into the workflow.
            </div>
            """)

        with add_col:
            if st.button(
                "＋ New Schedule",
                type="primary",
                width="stretch",
                key="show_create_recurring_btn",
            ):
                st.session_state["show_create_recurring"] = True
                st.session_state["editing_schedule_id"] = None
                st.session_state["confirm_delete_schedule_id"] = None

        if st.session_state.get("show_create_recurring", False):
            with st.container(border=True):
                st.subheader("Create Recurring Billing Schedule")

                with st.form("create_recurring_form"):
                    rcol1, rcol2 = st.columns(2)

                    with rcol1:
                        rec_customer = st.text_input("Customer Name")
                        rec_email = st.text_input("Customer Email")
                        rec_currency = st.selectbox("Currency", ["INR", "USD", "EUR", "GBP"])

                    with rcol2:
                        rec_amount = st.number_input(
                            "Recurring Amount",
                            min_value=0.01,
                            value=5000.00,
                            step=100.00,
                        )
                        rec_frequency = st.selectbox("Billing Frequency", ["Monthly", "Weekly", "Quarterly"])
                        rec_next_date = st.date_input("Next Billing Date", value=today)

                    rsave_col, rcancel_col = st.columns(2)
                    with rsave_col:
                        save_rec = st.form_submit_button("Save Schedule", type="primary")
                    with rcancel_col:
                        cancel_rec = st.form_submit_button("Cancel")

                    if save_rec:
                        existing_sids = {str(s.get("schedule_id", "")) for s in recurring_schedules}
                        sid_num = len(recurring_schedules) + 1
                        while f"REC-{sid_num:03d}" in existing_sids:
                            sid_num += 1
                        new_sid = f"REC-{sid_num:03d}"

                        candidate = {
                            "schedule_id": new_sid,
                            "customer_name": rec_customer.strip(),
                            "customer_email": rec_email.strip(),
                            "amount": float(rec_amount),
                            "currency": rec_currency,
                            "frequency": rec_frequency,
                            "next_billing_date": rec_next_date.isoformat(),
                            "status": "active",
                            "last_generated": None,
                        }
                        is_valid, errs = validate_recurring_schedule(candidate)

                        if not is_valid:
                            for err in errs:
                                st.error(err)
                        else:
                            recurring_schedules.append(candidate)
                            storage.save_recurring_schedules(recurring_schedules)
                            record_log(new_sid, "CREATED", "RECURRING_SCHEDULE_CREATED")
                            st.session_state["show_create_recurring"] = False
                            st.success(f"Recurring schedule {new_sid} created.")
                            st.rerun()

                    if cancel_rec:
                        st.session_state["show_create_recurring"] = False
                        st.rerun()

        st.markdown("<br>", unsafe_allow_html=True)

        active_schedules = [s for s in recurring_schedules if s.get("status") == "active"]
        paused_schedules = [s for s in recurring_schedules if s.get("status") != "active"]
        due_schedules = [
            s for s in active_schedules
            if parse_date(s.get("next_billing_date")) is not None
            and parse_date(s.get("next_billing_date")) <= today
        ]
        recurring_total = sum(float(s.get("amount", 0) or 0) for s in active_schedules)

        rec_metrics = [
            ("Active Schedules", str(len(active_schedules)), "🔁", "Currently enabled"),
            ("Recurring Value", format_currency(recurring_total), "💰", "Active schedule total"),
            ("Due to Bill", str(len(due_schedules)), "📅", "Next billing date <= today"),
            ("Paused Schedules", str(len(paused_schedules)), "⏸️", "Temporarily paused"),
        ]
        render_metric_cards(rec_metrics)
        st.markdown("<br>", unsafe_allow_html=True)

        if due_schedules:
            if st.button(
                f"⚡ Generate Invoices for {len(due_schedules)} Due Schedule(s)",
                type="primary",
                key="generate_all_due_btn",
            ):
                generated_ids = []
                for sched in due_schedules:
                    inv = generate_invoice_from_schedule(sched, invoices)
                    generated_ids.append(inv["invoice_id"])
                storage.save_invoices(invoices)
                storage.save_recurring_schedules(recurring_schedules)
                st.success(f"Generated invoices: {', '.join(generated_ids)}")
                st.rerun()

        if not recurring_schedules:
            st.info("No recurring schedules configured yet. Click '＋ New Schedule' to add one.")
        else:
            for idx, sched in enumerate(recurring_schedules):
                sid = sched.get("schedule_id", f"REC-{idx + 1}")
                status_badge = str(sched.get("status", "active")).upper()
                sched_curr = sched.get("currency", "INR")

                with st.container(border=True):
                    info_col, act_col1, act_col2, act_col3, act_col4 = st.columns(
                        [2.4, 1.2, 0.9, 0.9, 0.85],
                        vertical_alignment="center",
                    )

                    with info_col:
                        render_html(f"""
                        <div class="schedule-meta">
                            <strong>{safe(sid)}</strong> · {safe(sched.get('customer_name', 'Unknown'))}<br>
                            {safe(format_currency(sched.get('amount', 0), sched_curr))} · {safe(sched.get('frequency', 'Monthly'))} ·
                            Next billing: <code>{safe(sched.get('next_billing_date', 'N/A'))}</code> ·
                            Status: <strong>{safe(status_badge)}</strong>
                        </div>
                        """)

                    with act_col1:
                        if st.button("⚡ Generate", type="primary", width="stretch", key=f"gen_rec_{idx}"):
                            inv = generate_invoice_from_schedule(sched, invoices)
                            storage.save_invoices(invoices)
                            storage.save_recurring_schedules(recurring_schedules)
                            st.success(f"Created invoice {inv['invoice_id']} in Invoices.")
                            st.rerun()

                    with act_col2:
                        if st.button("✏️ Edit", width="stretch", key=f"edit_rec_{idx}"):
                            st.session_state["editing_schedule_id"] = sid
                            st.session_state["confirm_delete_schedule_id"] = None

                    with act_col3:
                        toggle_label = "⏸ Pause" if sched.get("status") == "active" else "▶ Resume"
                        if st.button(toggle_label, width="stretch", key=f"toggle_rec_{idx}"):
                            sched["status"] = "paused" if sched.get("status") == "active" else "active"
                            storage.save_recurring_schedules(recurring_schedules)
                            record_log(sid, "UPDATED", f"RECURRING_{sched['status'].upper()}")
                            st.rerun()

                    with act_col4:
                        if st.button("🗑 Delete", width="stretch", key=f"del_rec_{idx}"):
                            st.session_state["confirm_delete_schedule_id"] = sid
                            st.session_state["editing_schedule_id"] = None

                if st.session_state.get("confirm_delete_schedule_id") == sid:
                    with st.container(border=True):
                        st.warning(f"Confirm deleting recurring schedule **{sid}**?")
                        sd1, sd2 = st.columns(2)
                        with sd1:
                            if st.button("✅ Confirm Delete", type="primary", width="stretch", key=f"confirm_del_rec_yes_{idx}"):
                                recurring_schedules.pop(idx)
                                storage.save_recurring_schedules(recurring_schedules)
                                record_log(sid, "DELETED", "RECURRING_SCHEDULE_DELETED")
                                st.session_state["confirm_delete_schedule_id"] = None
                                st.rerun()
                        with sd2:
                            if st.button("❌ Cancel", width="stretch", key=f"confirm_del_rec_no_{idx}"):
                                st.session_state["confirm_delete_schedule_id"] = None
                                st.rerun()

                if st.session_state.get("editing_schedule_id") == sid:
                    with st.container(border=True):
                        st.subheader(f"Edit Schedule: {sid}")
                        curr_opts = ["INR", "USD", "EUR", "GBP"]
                        if sched_curr not in curr_opts:
                            curr_opts = [sched_curr] + curr_opts
                        freq_opts = ["Monthly", "Weekly", "Quarterly"]
                        cur_freq = sched.get("frequency", "Monthly")
                        if cur_freq not in freq_opts:
                            cur_freq = "Monthly"

                        with st.form(f"edit_rec_form_{sid}"):
                            er1, er2 = st.columns(2)
                            with er1:
                                ed_cust = st.text_input("Customer Name", value=str(sched.get("customer_name", "")))
                                ed_email = st.text_input("Customer Email", value=str(sched.get("customer_email", "")))
                                ed_curr = st.selectbox("Currency", curr_opts, index=curr_opts.index(sched_curr))
                            with er2:
                                ed_amt = st.number_input(
                                    "Recurring Amount",
                                    min_value=0.01,
                                    value=max(0.01, float(sched.get("amount", 100.0))),
                                    step=100.0,
                                )
                                ed_freq = st.selectbox("Frequency", freq_opts, index=freq_opts.index(cur_freq))
                                ed_date = st.date_input(
                                    "Next Billing Date",
                                    value=parse_date(sched.get("next_billing_date")) or today,
                                )

                            es1, es2 = st.columns(2)
                            with es1:
                                save_rec_edit = st.form_submit_button("Save Schedule", type="primary")
                            with es2:
                                cancel_rec_edit = st.form_submit_button("Cancel")

                            if save_rec_edit:
                                updated_sched = {
                                    **sched,
                                    "customer_name": ed_cust.strip(),
                                    "customer_email": ed_email.strip(),
                                    "amount": float(ed_amt),
                                    "currency": ed_curr,
                                    "frequency": ed_freq,
                                    "next_billing_date": ed_date.isoformat(),
                                }
                                ok, errs = validate_recurring_schedule(updated_sched)
                                if not ok:
                                    for err in errs:
                                        st.error(err)
                                else:
                                    recurring_schedules[idx] = updated_sched
                                    storage.save_recurring_schedules(recurring_schedules)
                                    record_log(sid, "UPDATED", "RECURRING_SCHEDULE_UPDATED")
                                    st.session_state["editing_schedule_id"] = None
                                    st.success(f"Schedule {sid} updated.")
                                    st.rerun()

                            if cancel_rec_edit:
                                st.session_state["editing_schedule_id"] = None
                                st.rerun()


# =========================================================
# PAGE: CHECKOUTS
# =========================================================

elif page == "Checkouts":
    with st.container(key=f"page_{page}"):
        title_col, create_chk_col = st.columns([3, 1], vertical_alignment="center")

        with title_col:
            render_html("""
            <div class="page-title">Checkouts</div>
            <div class="page-subtitle">
                Create simulated checkout payment links and sync payment status back to invoices.
            </div>
            """)

        with create_chk_col:
            if st.button(
                "＋ Create Checkout Link",
                type="primary",
                width="stretch",
                key="show_create_checkout_btn",
            ):
                st.session_state["show_create_checkout"] = True
                st.session_state["confirm_delete_checkout_id"] = None

        st.info("Simulation only: Checkout links and payments are simulated locally. No real payment is collected.")

        if st.session_state.get("show_create_checkout", False):
            with st.container(border=True):
                st.subheader("Create Checkout Link")

                payable_invoices = [
                    i for i in invoices
                    if str(i.get("payment_status", "")).lower() in ["unpaid", "pending"]
                ]

                if not payable_invoices:
                    st.info("All invoices are already paid.")
                    if st.button("Close", key="close_empty_checkout_btn"):
                        st.session_state["show_create_checkout"] = False
                        st.rerun()
                else:
                    with st.form("create_checkout_form"):
                        inv_labels = [
                            f"{i.get('invoice_id')} | {i.get('customer_name')} | {format_currency(i.get('amount', 0), i.get('currency', 'INR'))}"
                            for i in payable_invoices
                        ]
                        chosen_label = st.selectbox("Select Unpaid/Pending Invoice", inv_labels)
                        expiry_date = st.date_input("Link Expiry Date", value=today + timedelta(days=7))

                        csave_col, ccancel_col = st.columns(2)
                        with csave_col:
                            save_chk = st.form_submit_button("Generate Link", type="primary")
                        with ccancel_col:
                            cancel_chk = st.form_submit_button("Cancel")

                        if save_chk:
                            target_inv = payable_invoices[inv_labels.index(chosen_label)]
                            chk_id = next_checkout_id(checkouts)
                            new_chk = {
                                "checkout_id": chk_id,
                                "invoice_id": target_inv.get("invoice_id"),
                                "customer_name": target_inv.get("customer_name"),
                                "customer_email": target_inv.get("customer_email", "N/A"),
                                "amount": float(target_inv.get("amount", 0) or 0),
                                "currency": target_inv.get("currency", "INR"),
                                "checkout_url": f"https://pay.finnova.local/checkout/{chk_id}",
                                "status": "PENDING",
                                "created_at": today.isoformat(),
                                "expires_at": expiry_date.isoformat(),
                            }
                            checkouts.append(new_chk)
                            storage.save_checkouts(checkouts)
                            record_log(
                                target_inv.get("invoice_id", "UNKNOWN"),
                                "CREATED",
                                "CHECKOUT_LINK_CREATED",
                                {"checkout_id": chk_id},
                            )
                            st.session_state["show_create_checkout"] = False
                            st.success(f"Checkout link {chk_id} created.")
                            st.rerun()

                        if cancel_chk:
                            st.session_state["show_create_checkout"] = False
                            st.rerun()

        st.markdown("<br>", unsafe_allow_html=True)

        pending_chks = [c for c in checkouts if c.get("status") == "PENDING"]
        paid_chks = [c for c in checkouts if c.get("status") == "PAID"]
        collected_amount = sum(float(c.get("amount", 0) or 0) for c in paid_chks)

        chk_metrics = [
            ("Total Checkout Links", str(len(checkouts)), "🔗", "All simulated sessions"),
            ("Pending Checkouts", str(len(pending_chks)), "⏳", "Awaiting simulated payment"),
            ("Paid Checkouts", str(len(paid_chks)), "✅", "Marked paid in simulation"),
            ("Simulated Paid Total", format_currency(collected_amount), "💳", "Simulated checkout total"),
        ]
        render_metric_cards(chk_metrics)
        st.markdown("<br>", unsafe_allow_html=True)

        if not checkouts:
            st.info("No checkout links created yet. Click '＋ Create Checkout Link' to create one.")
        else:
            for idx, chk in enumerate(checkouts):
                chk_id = chk.get("checkout_id", f"CHK-{idx + 1}")
                linked_inv_id = chk.get("invoice_id", "N/A")
                chk_status = str(chk.get("status", "PENDING")).upper()
                chk_curr = chk.get("currency", "INR")

                with st.container(border=True):
                    cinfo_col, cact_col1, cact_col2, cact_col3 = st.columns(
                        [2.6, 1.3, 1.0, 0.9],
                        vertical_alignment="center",
                    )

                    with cinfo_col:
                        render_html(f"""
                        <div class="schedule-meta">
                            <strong>{safe(chk_id)}</strong> · Invoice <code>{safe(linked_inv_id)}</code> · {safe(chk.get('customer_name', 'Unknown'))}<br>
                            {safe(format_currency(chk.get('amount', 0), chk_curr))} · Status: <strong>{safe(chk_status)}</strong> ·
                            Expires: <code>{safe(chk.get('expires_at', 'N/A'))}</code><br>
                            <code>{safe(chk.get('checkout_url', ''))}</code>
                        </div>
                        """)

                    with cact_col1:
                        if chk_status == "PENDING":
                            if st.button(
                                "💳 Simulate Paid",
                                type="primary",
                                width="stretch",
                                key=f"pay_chk_{idx}",
                            ):
                                chk["status"] = "PAID"
                                for inv in invoices:
                                    if inv.get("invoice_id") == linked_inv_id:
                                        inv["payment_status"] = "paid"
                                storage.save_checkouts(checkouts)
                                storage.save_invoices(invoices)
                                record_log(
                                    linked_inv_id,
                                    "PAID",
                                    "CHECKOUT_PAYMENT_SIMULATED",
                                    {"checkout_id": chk_id},
                                )
                                st.success(
                                    f"Simulated payment recorded for {chk_id}. Invoice {linked_inv_id} marked paid."
                                )
                                st.rerun()
                        else:
                            st.caption(f"Status: {chk_status}")

                    with cact_col2:
                        if chk_status == "PENDING":
                            if st.button("🚫 Expire", width="stretch", key=f"exp_chk_{idx}"):
                                chk["status"] = "EXPIRED"
                                storage.save_checkouts(checkouts)
                                record_log(
                                    linked_inv_id,
                                    "EXPIRED",
                                    "CHECKOUT_EXPIRED",
                                    {"checkout_id": chk_id},
                                )
                                st.rerun()

                    with cact_col3:
                        if st.button("🗑 Delete", width="stretch", key=f"del_chk_{idx}"):
                            st.session_state["confirm_delete_checkout_id"] = chk_id

                if st.session_state.get("confirm_delete_checkout_id") == chk_id:
                    with st.container(border=True):
                        st.warning(f"Confirm deleting checkout link **{chk_id}**?")
                        cd1, cd2 = st.columns(2)
                        with cd1:
                            if st.button("✅ Confirm Delete", type="primary", width="stretch", key=f"confirm_del_chk_yes_{idx}"):
                                checkouts.pop(idx)
                                storage.save_checkouts(checkouts)
                                record_log(linked_inv_id, "DELETED", "CHECKOUT_DELETED", {"checkout_id": chk_id})
                                st.session_state["confirm_delete_checkout_id"] = None
                                st.rerun()
                        with cd2:
                            if st.button("❌ Cancel", width="stretch", key=f"confirm_del_chk_no_{idx}"):
                                st.session_state["confirm_delete_checkout_id"] = None
                                st.rerun()


# =========================================================
# REMINDER DRAFTS MANAGEMENT
# =========================================================

st.markdown("<br>", unsafe_allow_html=True)

render_html("""
<div class="page-title" style="font-size:22px;">Reminder Drafts</div>
<div class="page-subtitle">Review, approve, or reject generated payment reminders (simulation only).</div>
""")
st.markdown("<br>", unsafe_allow_html=True)

if not drafts:
    st.info("No reminder drafts available. Run automation first.")
else:
    for index, draft in enumerate(drafts):
        d_inv_id = draft.get("invoice_id", "N/A")
        d_customer = draft.get("customer_name", "Unknown")
        d_status = draft.get("reminder_status", "PENDING_APPROVAL")

        with st.expander(f"📩 {d_inv_id} | {d_customer} | {d_status}"):
            st.write(f"**Customer Email:** {get_email(draft)}")
            st.write(f"**Subject:** {get_subject(draft)}")
            st.text_area(
                "Reminder Message",
                value=get_body(draft),
                height=150,
                disabled=True,
                key=f"reminder_body_{index}",
            )
            st.caption("Simulation only. No real email is sent.")

            if d_status == "PENDING_APPROVAL":
                approve_col, reject_col = st.columns(2)

                with approve_col:
                    if st.button("✅ Approve", type="primary", width="stretch", key=f"approve_draft_{index}"):
                        drafts[index]["reminder_status"] = "APPROVED_FOR_SIMULATION"
                        drafts[index]["external_action"] = False
                        storage.save_drafts(drafts)
                        record_log(d_inv_id, "APPROVED", "HUMAN_APPROVAL_GRANTED")
                        st.success("Reminder approved for simulation.")
                        st.rerun()

                with reject_col:
                    if st.button("❌ Reject", width="stretch", key=f"reject_draft_{index}"):
                        drafts[index]["reminder_status"] = "REJECTED"
                        drafts[index]["external_action"] = False
                        storage.save_drafts(drafts)
                        record_log(d_inv_id, "REJECTED", "HUMAN_APPROVAL_DENIED")
                        st.warning("Reminder rejected.")
                        st.rerun()
            else:
                st.info(f"Status: {d_status}")


# =========================================================
# EXECUTION LOGS
# =========================================================

with st.expander("📝 Execution Logs"):
    if logs:
        recent_logs = list(reversed(logs[-200:]))
        log_df = pd.DataFrame(recent_logs)
        all_log_df = pd.DataFrame(logs)

        if len(logs) > 200:
            st.caption(f"Showing the most recent 200 of {len(logs)} log entries. Download CSV for full history.")

        st.dataframe(
            log_df,
            width="stretch",
            hide_index=True,
        )

        st.download_button(
            "⬇ Download Logs CSV",
            data=all_log_df.to_csv(index=False).encode("utf-8"),
            file_name="execution_logs.csv",
            mime="text/csv",
            key="download_logs_csv_btn",
        )
    else:
        st.info("No execution logs available.")


# =========================================================
# FOOTER
# =========================================================

st.markdown("<br>", unsafe_allow_html=True)

render_html(f"""
<div style="text-align:center; color:#777790; font-size:11px; padding:12px;">
    FINNOVA · AI Invoice Reminder Automation · AUTO-011
    <br>
    Python · Streamlit · {safe(storage.name)}
</div>
""")
