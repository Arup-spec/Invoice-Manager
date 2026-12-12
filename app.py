
import calendar
import html
import json
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

import logger
from validator import validate_invoice

# =========================================================
# CONFIG
# =========================================================

st.set_page_config(
    page_title="FINNOVA | Invoice Management",
    page_icon="🧾",
    layout="wide",
    initial_sidebar_state="collapsed"
)

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"

INVOICES_FILE = DATA_DIR / "invoices.json"
DRAFTS_FILE = OUTPUT_DIR / "reminder_drafts.json"
PROCESSED_FILE = OUTPUT_DIR / "processed_invoice_ids.json"
LOG_FILE = OUTPUT_DIR / "execution_log.json"
RECURRING_FILE = DATA_DIR / "recurring_schedules.json"
CHECKOUTS_FILE = DATA_DIR / "checkouts.json"

logger.LOG_FILE = str(LOG_FILE)

today = date.today()


# =========================================================
# CSS
# =========================================================

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

* {
    font-family: Inter, sans-serif;
}

.stApp {
    background: #EDECF7;
}

.block-container {
    max-width: 1500px;
    padding: 1rem 1.2rem 2rem;
}

#MainMenu, footer {
    visibility: hidden;
}

header[data-testid="stHeader"] {
    background: transparent;
}

/* Smooth tab transition */
@keyframes tabFadeSlide {
    0% {
        opacity: 0;
        transform: translateY(10px) scale(0.995);
    }
    100% {
        opacity: 1;
        transform: translateY(0) scale(1);
    }
}

div[class*="st-key-page_"] {
    animation: tabFadeSlide 0.36s cubic-bezier(0.22, 1, 0.36, 1) both;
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
    width: 38px;
    height: 38px;
    border-radius: 12px;
    display: flex;
    align-items: center;
    justify-content: center;
}

.brand-name {
    color: #1E1E30;
    font-size: 18px;
    font-weight: 800;
}

.brand-subtitle {
    color: #88889B;
    font-size: 9px;
}

/* Navigation */
div[data-testid="stRadio"] > div {
    gap: 4px;
    background: #222338;
    border-radius: 30px;
    padding: 5px;
    box-shadow: 0 6px 18px rgba(25, 26, 45, 0.14);
}

div[data-testid="stRadio"] label,
div[data-testid="stRadio"] label p,
div[data-testid="stRadio"] label span {
    color: #E2E0F5 !important;
    -webkit-text-fill-color: #E2E0F5 !important;
    font-size: 12px !important;
    font-weight: 500 !important;
}

div[data-testid="stRadio"] label {
    padding: 8px 16px !important;
    border-radius: 25px !important;
    cursor: pointer !important;
    transition: all 0.28s cubic-bezier(0.22, 1, 0.36, 1) !important;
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
    letter-spacing: -1px;
}

.page-subtitle {
    color: #89899D;
    font-size: 11px;
    margin-top: 4px;
}

/* Metrics */
.metric-card {
    background: white;
    border: 1px solid #EBEAF4;
    border-radius: 18px;
    padding: 17px;
    min-height: 145px;
    box-shadow: 0 4px 15px rgba(40,35,90,0.04);
    transition: transform 0.24s cubic-bezier(0.34, 1.56, 0.64, 1), box-shadow 0.24s ease;
}

.metric-card:hover {
    transform: translateY(-3px);
    box-shadow: 0 10px 24px rgba(40,35,90,0.09);
}

.metric-label {
    color: #6D6D82;
    font-size: 11px;
    font-weight: 600;
}

.metric-value {
    color: #252538;
    font-size: 23px;
    font-weight: 800;
    margin-top: 14px;
}

.metric-foot {
    color: #8B8BA0;
    font-size: 10px;
    margin-top: 7px;
}

/* Panels */
.st-key-left_invoice_panel,
.panel {
    background: #191A2D;
    border-radius: 22px;
    padding: 20px;
    color: white;
    box-shadow: 0 10px 28px rgba(25, 26, 45, 0.14);
}

.panel-title {
    font-size: 15px;
    font-weight: 700;
    color: white !important;
}

.panel-subtitle {
    font-size: 11px;
    color: #A4A4BD !important;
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
    transition: transform 0.22s cubic-bezier(0.34, 1.56, 0.64, 1), box-shadow 0.22s ease, border-color 0.22s ease;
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
    transition: transform 0.22s cubic-bezier(0.34, 1.56, 0.64, 1), box-shadow 0.22s ease;
}

.invoice-card-selected:hover {
    transform: translateY(-2px);
}

.invoice-card-title {
    font-size: 11px;
    color: white;
    font-weight: 700;
}

.invoice-card-sub {
    font-size: 9px;
    color: #C3C2D7;
    margin-top: 4px;
}

.invoice-card-amount {
    font-size: 11px;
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

.details-label {
    color: #DAD7F9;
    font-size: 10px;
}

.details-value {
    color: white;
    font-size: 14px;
    font-weight: 700;
    margin-top: 6px;
}

.details-amount-card {
    background: rgba(255,255,255,0.16);
    border: 1px solid rgba(255,255,255,0.12);
    border-radius: 13px;
    padding: 15px;
    min-height: 80px;
}

.details-amount {
    font-size: 16px;
    font-weight: 800;
    color: white;
}

.details-caption {
    color: #E1DDFB;
    font-size: 9px;
    margin-top: 7px;
}

/* Buttons (pop-up elevation & spring hover) */
.stButton > button,
.stDownloadButton > button,
.stFormSubmitButton > button {
    border-radius: 12px !important;
    border: 1px solid #E1DEF2 !important;
    background: #FFFFFF !important;
    color: #2B2A42 !important;
    font-size: 12px !important;
    font-weight: 600 !important;
    min-height: 40px !important;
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
    transform: translateY(-3px) scale(1.02) !important;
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
    transform: translateY(-3px) scale(1.02) !important;
    box-shadow: 0 12px 26px rgba(88, 66, 235, 0.45) !important;
}

/* Inputs & Selects (high-contrast light styling) */
.stSelectbox label,
.stTextInput label,
.stDateInput label,
.stNumberInput label,
.stTextArea label {
    color: #46465E !important;
    font-size: 11px !important;
    font-weight: 600 !important;
}

div[data-baseweb="input"],
div[data-baseweb="base-input"],
div[data-baseweb="select"] > div {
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
    transition: transform 0.2s ease, box-shadow 0.2s ease;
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

hr {
    border-color: #E8E6F2;
}

</style>
""", unsafe_allow_html=True)


# =========================================================
# HELPERS
# =========================================================

def load_json(path, default=None):
    if default is None:
        default = []

    try:
        if path.exists():
            with open(path, "r", encoding="utf-8") as file:
                return json.load(file)
    except Exception:
        st.error(f"Could not read {path.name}")

    return default


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)

    with open(path, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4, ensure_ascii=False)


def normalize_records(data):
    if isinstance(data, list):
        return data

    if isinstance(data, dict):
        if isinstance(data.get("records"), list):
            return data["records"]
        return [data]

    return []


def safe(value):
    return html.escape(str(value))


def format_currency(amount):
    try:
        return f"₹ {float(amount):,.2f}"
    except (ValueError, TypeError):
        return "₹ 0.00"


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
    # Strip leading whitespace on every line and drop blank lines
    # so Markdown never parses nested HTML as a code block.
    cleaned = "\n".join(
        line.strip() for line in content.splitlines() if line.strip()
    )
    st.markdown(cleaned, unsafe_allow_html=True)


def advance_billing_date(current_due, frequency):
    if frequency == "Weekly":
        return current_due + timedelta(days=7)

    months = 3 if frequency == "Quarterly" else 1
    total_months = (current_due.month - 1) + months
    year = current_due.year + (total_months // 12)
    month = (total_months % 12) + 1
    day = min(current_due.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def next_generated_invoice_id(invoices_list, prefix="INV-REC-"):
    existing = {str(i.get("invoice_id", "")) for i in invoices_list}
    num = 101
    while f"{prefix}{num}" in existing:
        num += 1
    return f"{prefix}{num}"


def next_checkout_id(checkouts_list):
    existing = {str(c.get("checkout_id", "")) for c in checkouts_list}
    num = 101
    while f"CHK-{num}" in existing:
        num += 1
    return f"CHK-{num}"


def generate_invoice_from_schedule(schedule, invoices_list):
    new_id = next_generated_invoice_id(invoices_list)
    due_str = schedule.get("next_billing_date") or today.isoformat()
    due_obj = parse_date(due_str) or today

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

    logger.log_event(
        new_id,
        "CREATED",
        "RECURRING_INVOICE_GENERATED",
        {"schedule_id": schedule.get("schedule_id"), "next_billing_date": schedule["next_billing_date"]}
    )
    return new_invoice


def run_automation():
    before_logs = len(normalize_records(load_json(LOG_FILE)))
    try:
        result = subprocess.run(
            [sys.executable, str(BASE_DIR / "main.py")],
            cwd=str(BASE_DIR),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=120
        )

        if result.returncode == 0:
            all_logs = normalize_records(load_json(LOG_FILE))
            new_logs = all_logs[before_logs:]

            created = sum(1 for l in new_logs if l.get("action") == "REMINDER_DRAFT_CREATED")
            skipped = sum(1 for l in new_logs if l.get("status") == "SKIPPED")
            invalid = sum(1 for l in new_logs if l.get("status") == "INVALID")
            failed = sum(1 for l in new_logs if l.get("status") == "FAILED")

            summary = (
                f"Automation completed: {created} new draft(s) created, "
                f"{skipped} skipped, {invalid} invalid, {failed} failed."
            )
            st.session_state["automation_success"] = summary
            st.session_state["automation_output"] = result.stdout.strip()
            st.session_state["automation_error"] = None
        else:
            st.session_state["automation_success"] = None
            st.session_state["automation_output"] = (result.stderr or result.stdout or "").strip()
            st.session_state["automation_error"] = (
                result.stderr or result.stdout or "Automation failed."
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


def render_automation_feedback():
    if st.session_state.get("automation_success"):
        st.success(st.session_state["automation_success"])

    if st.session_state.get("automation_error"):
        st.error(st.session_state["automation_error"])

    if st.session_state.get("automation_output"):
        with st.expander("📄 View Automation Run Log Output", expanded=False):
            st.code(st.session_state["automation_output"], language="text")


# =========================================================
# LOAD DATA
# =========================================================

invoices = normalize_records(load_json(INVOICES_FILE))
drafts = normalize_records(load_json(DRAFTS_FILE))
logs = normalize_records(load_json(LOG_FILE))
processed_ids = normalize_records(load_json(PROCESSED_FILE))
recurring_schedules = normalize_records(load_json(RECURRING_FILE))
checkouts = normalize_records(load_json(CHECKOUTS_FILE))


# =========================================================
# HEADER / NAVIGATION
# =========================================================

header_col, nav_col = st.columns([1.1, 3.2], vertical_alignment="center")

with header_col:
    render_html("""
    <div class="brand">
        <div class="brand-logo">F</div>
        <div>
            <div class="brand-name">FINNOVA</div>
            <div class="brand-subtitle">Smart Finance. Better Business.</div>
        </div>
    </div>
    """)

with nav_col:
    page = st.radio(
        "Navigation",
        ["Overview", "Invoices", "Payments", "Recurring", "Checkouts"],
        horizontal=True,
        label_visibility="collapsed",
        key="main_navigation"
    )

st.markdown("<br>", unsafe_allow_html=True)


# =========================================================
# METRICS
# =========================================================

overdue = [
    invoice for invoice in invoices
    if invoice.get("payment_status", "").lower() == "unpaid"
    and parse_date(invoice.get("due_date")) is not None
    and parse_date(invoice.get("due_date")) < today
]

paid = [
    invoice for invoice in invoices
    if invoice.get("payment_status", "").lower() == "paid"
]

unpaid = [
    invoice for invoice in invoices
    if invoice.get("payment_status", "").lower() in ["unpaid", "pending"]
]

overdue_amount = sum(
    float(i.get("amount", 0) or 0) for i in overdue
)

unpaid_amount = sum(
    float(i.get("amount", 0) or 0) for i in unpaid
)

paid_amount = sum(
    float(i.get("amount", 0) or 0) for i in paid
)

metric_data = [
    ("Overdue", format_currency(overdue_amount), "🔴",
     f"{len(overdue)} overdue invoices"),
    ("Due Within Next Month", format_currency(unpaid_amount), "📅",
     f"{len(unpaid)} unpaid invoices"),
    ("Average Time to Get Paid", "16 days", "⏱️",
     "Illustrative metric"),
    ("Available for Instant Payout", format_currency(paid_amount), "💳",
     "Paid invoice amount")
]


# =========================================================
# PAGE: OVERVIEW
# =========================================================

if page == "Overview":
    with st.container(key=f"page_{page}"):
        st.markdown(
            '<div class="page-title">Overview</div>',
            unsafe_allow_html=True
        )
        st.caption("Your invoice workflow at a glance.")

        cols = st.columns(4)

        for col, item in zip(cols, metric_data):
            with col:
                render_html(f"""
                <div class="metric-card">
                    <div class="metric-label">{safe(item[0])} {item[2]}</div>
                    <div class="metric-value">{safe(item[1])}</div>
                    <div class="metric-foot">{safe(item[3])}</div>
                </div>
                """)

        st.markdown("<br>", unsafe_allow_html=True)

        run_col, reset_col = st.columns([1.4, 1.2])

        with run_col:
            if st.button("▶ Run Automation", type="primary", width="stretch", key="overview_run_btn"):
                with st.spinner("Running workflow..."):
                    run_automation()
                st.rerun()

        with reset_col:
            if st.button("🔄 Reset Processed History", width="stretch", key="overview_reset_btn"):
                save_json(PROCESSED_FILE, [])
                st.session_state["automation_success"] = (
                    "Processed invoice history cleared. Click 'Run Automation' to re-evaluate overdue invoices."
                )
                st.session_state["automation_output"] = None
                st.session_state["automation_error"] = None
                st.rerun()

        render_automation_feedback()

        st.subheader("Invoice Summary")

        if invoices:
            st.dataframe(
                pd.DataFrame(invoices),
                width="stretch",
                hide_index=True
            )
        else:
            st.info("No invoice records found.")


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
                Manage and track all your invoices in one place.
            </div>
            """)

        with create_col:
            if st.button(
                "＋ Create an Invoice",
                type="primary",
                width="stretch"
            ):
                st.session_state["show_create_invoice"] = True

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
                        currency = st.selectbox(
                            "Currency",
                            ["INR", "USD", "EUR", "GBP"]
                        )

                    with col2:
                        amount = st.number_input(
                            "Invoice Amount (₹)",
                            min_value=0.01,
                            value=1000.00,
                            step=100.00
                        )

                        due_date = st.date_input(
                            "Due Date",
                            value=today
                        )

                        payment_status = st.selectbox(
                            "Payment Status",
                            ["unpaid", "paid", "pending"]
                        )

                    save_col, cancel_col = st.columns(2)

                    with save_col:
                        save_invoice = st.form_submit_button(
                            "Save Invoice",
                            type="primary"
                        )

                    with cancel_col:
                        cancel_invoice = st.form_submit_button("Cancel")

                    if save_invoice:

                        new_invoice = {
                            "invoice_id": new_invoice_id.strip(),
                            "customer_name": customer_name.strip(),
                            "customer_email": customer_email.strip(),
                            "amount": amount,
                            "currency": currency,
                            "due_date": due_date.isoformat(),
                            "payment_status": payment_status
                        }

                        is_valid, validation_errors = validate_invoice(new_invoice)

                        if not is_valid:
                            for err in validation_errors:
                                st.error(err)

                        elif any(
                            i.get("invoice_id") == new_invoice_id.strip()
                            for i in invoices
                        ):
                            st.error("This invoice ID already exists.")

                        else:
                            invoices.append(new_invoice)
                            save_json(INVOICES_FILE, invoices)

                            logger.log_event(
                                new_invoice["invoice_id"],
                                "CREATED",
                                "INVOICE_CREATED"
                            )

                            st.session_state["show_create_invoice"] = False

                            st.success("Invoice created successfully!")
                            st.rerun()

                    if cancel_invoice:
                        st.session_state["show_create_invoice"] = False
                        st.rerun()

        st.markdown("<br>", unsafe_allow_html=True)

        cols = st.columns(4)

        for col, item in zip(cols, metric_data):
            with col:
                render_html(f"""
                <div class="metric-card">
                    <div class="metric-label">{safe(item[0])} {item[2]}</div>
                    <div class="metric-value">{safe(item[1])}</div>
                    <div class="metric-foot">{safe(item[3])}</div>
                </div>
                """)

        st.markdown("<br>", unsafe_allow_html=True)

        filter_cols = st.columns([1.2, 1.2, 1.2, 1.2, 2])

        with filter_cols[0]:
            status_filter = st.selectbox(
                "Invoice Status",
                ["All Invoices", "Unpaid", "Paid", "Pending"]
            )

        with filter_cols[1]:
            customers = sorted(set(
                str(i.get("customer_name", "Unknown"))
                for i in invoices
            ))

            customer_filter = st.selectbox(
                "Customer",
                ["All Customers"] + customers
            )

        with filter_cols[2]:
            from_date = st.date_input("From Date", value=None)

        with filter_cols[3]:
            to_date = st.date_input("To Date", value=None)

        with filter_cols[4]:
            search = st.text_input(
                "Search Invoice",
                placeholder="Enter invoice ID or customer..."
            )

        filtered = []

        for invoice in invoices:

            status = str(invoice.get("payment_status", "")).lower()

            if status_filter != "All Invoices":
                if status != status_filter.lower():
                    continue

            if customer_filter != "All Customers":
                if invoice.get("customer_name") != customer_filter:
                    continue

            invoice_due_date = parse_date(invoice.get("due_date"))

            if from_date and invoice_due_date and invoice_due_date < from_date:
                continue

            if to_date and invoice_due_date and invoice_due_date > to_date:
                continue

            searchable = (
                str(invoice.get("invoice_id", "")) +
                str(invoice.get("customer_name", ""))
            ).lower()

            if search and search.lower() not in searchable:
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
                    Select an invoice to view details.
                </div>
                """)

                if not filtered:
                    st.info("No invoices match the filters.")

                else:

                    options = [
                        f"{i.get('invoice_id', 'N/A')} | "
                        f"{i.get('customer_name', 'Unknown')} | "
                        f"{format_currency(i.get('amount', 0))}"
                        for i in filtered
                    ]

                    selected_option = st.selectbox(
                        "Choose invoice",
                        options,
                        label_visibility="collapsed"
                    )

                    selected_invoice = filtered[options.index(selected_option)]

                    for invoice in filtered:

                        invoice_id = invoice.get("invoice_id", "N/A")
                        customer = invoice.get("customer_name", "Unknown")
                        amount = format_currency(invoice.get("amount", 0))
                        payment_status_val = str(
                            invoice.get("payment_status", "")
                        ).lower()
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

                        selected = (
                            invoice_id == selected_invoice.get("invoice_id")
                        )

                        card_class = (
                            "invoice-card-selected"
                            if selected
                            else "invoice-card"
                        )

                        render_html(f"""
                        <div class="{card_class}">
                            <div class="invoice-card-title">
                                {safe(invoice_id)}
                            </div>
                            <div class="invoice-card-sub">
                                {safe(customer)} · {safe(due_text)}
                            </div>
                            <div class="invoice-card-amount">
                                {safe(amount)}
                            </div>
                        </div>
                        """)

        with right_panel:

            if filtered:

                invoice = selected_invoice

                invoice_id = invoice.get("invoice_id", "N/A")
                customer = invoice.get("customer_name", "Unknown")
                email = invoice.get("customer_email", invoice.get("email", "N/A"))
                amount = format_currency(invoice.get("amount", 0))
                due_date = invoice.get("due_date", "N/A")
                status = str(invoice.get("payment_status") or "Unknown")

                matching_drafts = [
                    draft for draft in drafts
                    if draft.get("invoice_id") == invoice_id
                ]

                reminder_status = (
                    matching_drafts[-1].get(
                        "reminder_status", "PENDING_APPROVAL"
                    )
                    if matching_drafts
                    else "No Reminder Draft"
                )

                render_html(f"""
                <div class="details-panel">
                    <div style="display:flex; justify-content:space-between; gap:15px; flex-wrap:wrap;">
                        <div>
                            <div class="details-label">Invoice Details</div>
                            <div class="details-value" style="font-size:24px;"># {safe(invoice_id)}</div>
                        </div>
                        <div>
                            <div class="details-label">Company</div>
                            <div class="details-value">{safe(customer)}</div>
                        </div>
                        <div>
                            <div class="details-label">Customer</div>
                            <div class="details-value" style="font-size:11px;">{safe(email)}</div>
                        </div>
                    </div>
                    <br>
                    <div style="display:flex; gap:10px; flex-wrap:wrap;">
                        <div class="details-amount-card" style="flex:1;">
                            <div class="details-label">Invoice Amount</div>
                            <div class="details-amount">{safe(amount)}</div>
                            <div class="details-caption">Total billed amount</div>
                        </div>
                        <div class="details-amount-card" style="flex:1;">
                            <div class="details-label">Due Date</div>
                            <div class="details-amount">{safe(due_date)}</div>
                            <div class="details-caption">Payment deadline</div>
                        </div>
                        <div class="details-amount-card" style="flex:1;">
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

                button_col1, button_col2, button_col3 = st.columns(3)

                with button_col1:

                    if st.button(
                        "✏️ Edit Invoice",
                        width="stretch",
                        key="open_edit_invoice_btn"
                    ):
                        st.session_state["editing_invoice_id"] = invoice_id

                with button_col2:

                    if st.button(
                        "✉️ View Reminder Draft",
                        width="stretch",
                        key="view_draft_btn"
                    ):

                        if matching_drafts:
                            st.session_state["selected_draft_invoice"] = invoice_id
                            st.success("Draft opened below.")
                        else:
                            st.warning("No draft exists for this invoice.")

                with button_col3:

                    if st.button(
                        "▶ Run Automation",
                        type="primary",
                        width="stretch",
                        key="invoices_run_btn"
                    ):

                        with st.spinner("Running automation..."):
                            run_automation()

                        st.rerun()

                # ---------------- EDIT SAVED INVOICE FORM ----------------

                if st.session_state.get("editing_invoice_id") == invoice_id:

                    st.markdown("<br>", unsafe_allow_html=True)

                    with st.container(border=True):

                        st.subheader(f"Edit Invoice: {invoice_id}")

                        currency_options = ["INR", "USD", "EUR", "GBP"]
                        current_currency = str(invoice.get("currency", "INR") or "INR")
                        if current_currency not in currency_options:
                            currency_options = [current_currency] + currency_options

                        status_options = ["unpaid", "paid", "pending"]
                        current_status = str(invoice.get("payment_status", "unpaid") or "unpaid").lower()
                        if current_status not in status_options:
                            current_status = "unpaid"

                        try:
                            current_amount = max(0.01, float(invoice.get("amount", 100.0)))
                        except (ValueError, TypeError):
                            current_amount = 100.0

                        current_due = parse_date(invoice.get("due_date")) or today

                        with st.form(f"edit_invoice_form_{invoice_id}"):

                            ecol1, ecol2 = st.columns(2)

                            with ecol1:
                                edit_invoice_id = st.text_input(
                                    "Invoice ID",
                                    value=str(invoice_id)
                                )
                                edit_customer_name = st.text_input(
                                    "Customer Name",
                                    value=str(customer)
                                )
                                edit_customer_email = st.text_input(
                                    "Customer Email",
                                    value=str(email)
                                )
                                edit_currency = st.selectbox(
                                    "Currency",
                                    currency_options,
                                    index=currency_options.index(current_currency)
                                )

                            with ecol2:
                                edit_amount = st.number_input(
                                    "Invoice Amount",
                                    min_value=0.01,
                                    value=current_amount,
                                    step=100.00
                                )
                                edit_due_date = st.date_input(
                                    "Due Date",
                                    value=current_due
                                )
                                edit_status = st.selectbox(
                                    "Payment Status",
                                    status_options,
                                    index=status_options.index(current_status)
                                )
                                reevaluate = st.checkbox(
                                    "Re-evaluate in next automation run",
                                    value=(invoice_id in processed_ids)
                                )

                            esave_col, ecancel_col = st.columns(2)

                            with esave_col:
                                save_edit = st.form_submit_button(
                                    "Save Changes",
                                    type="primary"
                                )

                            with ecancel_col:
                                cancel_edit = st.form_submit_button("Cancel")

                            if save_edit:
                                new_id = edit_invoice_id.strip()
                                updated_invoice = {
                                    "invoice_id": new_id,
                                    "customer_name": edit_customer_name.strip(),
                                    "customer_email": edit_customer_email.strip(),
                                    "amount": edit_amount,
                                    "currency": edit_currency,
                                    "due_date": edit_due_date.isoformat(),
                                    "payment_status": edit_status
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
                                    save_json(INVOICES_FILE, invoices)

                                    if new_id != invoice_id:
                                        for d in drafts:
                                            if d.get("invoice_id") == invoice_id:
                                                d["invoice_id"] = new_id
                                        save_json(DRAFTS_FILE, drafts)

                                        for chk in checkouts:
                                            if chk.get("invoice_id") == invoice_id:
                                                chk["invoice_id"] = new_id
                                        save_json(CHECKOUTS_FILE, checkouts)

                                        processed_ids = [
                                            new_id if pid == invoice_id else pid
                                            for pid in processed_ids
                                        ]

                                    if reevaluate:
                                        processed_ids = [
                                            pid for pid in processed_ids
                                            if pid != new_id
                                        ]
                                    save_json(PROCESSED_FILE, processed_ids)

                                    logger.log_event(
                                        new_id,
                                        "UPDATED",
                                        "INVOICE_EDITED",
                                        {"previous_id": invoice_id} if new_id != invoice_id else None
                                    )

                                    st.session_state["editing_invoice_id"] = None
                                    st.success(f"Invoice {new_id} updated.")
                                    st.rerun()

                            if cancel_edit:
                                st.session_state["editing_invoice_id"] = None
                                st.rerun()

            else:
                st.info("Select an invoice to view its details.")

        render_automation_feedback()

        # Open reminder draft when requested
        selected_draft_invoice = st.session_state.get(
            "selected_draft_invoice"
        )

        if selected_draft_invoice:

            drafts = normalize_records(load_json(DRAFTS_FILE))

            selected_drafts = [
                draft for draft in drafts
                if draft.get("invoice_id") == selected_draft_invoice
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
                    key="opened_reminder_body"
                )

                if st.button("Close Reminder Draft"):
                    st.session_state["selected_draft_invoice"] = None
                    st.rerun()


# =========================================================
# PAGE: PAYMENTS
# =========================================================

elif page == "Payments":
    with st.container(key=f"page_{page}"):
        st.markdown(
            '<div class="page-title">Payments</div>',
            unsafe_allow_html=True
        )

        st.caption("Track paid and pending invoice records.")

        if invoices:

            payments_df = pd.DataFrame(invoices)

            if "payment_status" in payments_df.columns:

                paid_df = payments_df[
                    payments_df["payment_status"].str.lower() == "paid"
                ]

                pending_df = payments_df[
                    payments_df["payment_status"].str.lower().isin(
                        ["unpaid", "pending"]
                    )
                ]

                col1, col2 = st.columns(2)

                col1.metric("Paid Invoices", len(paid_df))
                col2.metric("Pending Invoices", len(pending_df))

            st.dataframe(
                payments_df,
                width="stretch",
                hide_index=True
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
                Manage recurring billing schedules and generate invoices into the workflow.
            </div>
            """)

        with add_col:
            if st.button(
                "＋ New Schedule",
                type="primary",
                width="stretch",
                key="show_create_recurring_btn"
            ):
                st.session_state["show_create_recurring"] = True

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
                            step=100.00
                        )
                        rec_frequency = st.selectbox(
                            "Billing Frequency",
                            ["Monthly", "Weekly", "Quarterly"]
                        )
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

                        probe_invoice = {
                            "invoice_id": new_sid,
                            "customer_name": rec_customer.strip(),
                            "customer_email": rec_email.strip(),
                            "amount": rec_amount,
                            "currency": rec_currency,
                            "due_date": rec_next_date.isoformat(),
                            "payment_status": "unpaid"
                        }
                        is_valid, errs = validate_invoice(probe_invoice)

                        if not is_valid:
                            for err in errs:
                                st.error(err)
                        else:
                            recurring_schedules.append({
                                "schedule_id": new_sid,
                                "customer_name": rec_customer.strip(),
                                "customer_email": rec_email.strip(),
                                "amount": float(rec_amount),
                                "currency": rec_currency,
                                "frequency": rec_frequency,
                                "next_billing_date": rec_next_date.isoformat(),
                                "status": "active",
                                "last_generated": None
                            })
                            save_json(RECURRING_FILE, recurring_schedules)
                            logger.log_event(new_sid, "CREATED", "RECURRING_SCHEDULE_CREATED")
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

        rcols = st.columns(4)
        for col, item in zip(rcols, rec_metrics):
            with col:
                render_html(f"""
                <div class="metric-card">
                    <div class="metric-label">{safe(item[0])} {item[2]}</div>
                    <div class="metric-value">{safe(item[1])}</div>
                    <div class="metric-foot">{safe(item[3])}</div>
                </div>
                """)

        st.markdown("<br>", unsafe_allow_html=True)

        if due_schedules:
            if st.button(
                f"⚡ Generate Invoices for {len(due_schedules)} Due Schedule(s)",
                type="primary",
                key="generate_all_due_btn"
            ):
                generated_ids = []
                for sched in due_schedules:
                    inv = generate_invoice_from_schedule(sched, invoices)
                    generated_ids.append(inv["invoice_id"])
                save_json(INVOICES_FILE, invoices)
                save_json(RECURRING_FILE, recurring_schedules)
                st.success(f"Generated invoices: {', '.join(generated_ids)}")
                st.rerun()

        if not recurring_schedules:
            st.info("No recurring schedules configured yet. Click '＋ New Schedule' to add one.")
        else:
            for idx, sched in enumerate(recurring_schedules):
                sid = sched.get("schedule_id", f"REC-{idx+1}")
                status_badge = str(sched.get("status", "active")).upper()

                with st.container(border=True):
                    info_col, act_col1, act_col2, act_col3 = st.columns([2.6, 1.3, 1.0, 0.9], vertical_alignment="center")

                    with info_col:
                        st.markdown(
                            f"**{sid}** · {sched.get('customer_name', 'Unknown')}  \n"
                            f"{format_currency(sched.get('amount', 0))} · {sched.get('frequency', 'Monthly')} · "
                            f"Next billing: `{sched.get('next_billing_date', 'N/A')}` · Status: **{status_badge}**"
                        )

                    with act_col1:
                        if st.button(
                            "⚡ Generate Invoice",
                            type="primary",
                            width="stretch",
                            key=f"gen_rec_{idx}"
                        ):
                            inv = generate_invoice_from_schedule(sched, invoices)
                            save_json(INVOICES_FILE, invoices)
                            save_json(RECURRING_FILE, recurring_schedules)
                            st.success(f"Created invoice {inv['invoice_id']} in Invoices.")
                            st.rerun()

                    with act_col2:
                        toggle_label = "⏸ Pause" if sched.get("status") == "active" else "▶ Resume"
                        if st.button(toggle_label, width="stretch", key=f"toggle_rec_{idx}"):
                            sched["status"] = "paused" if sched.get("status") == "active" else "active"
                            save_json(RECURRING_FILE, recurring_schedules)
                            logger.log_event(sid, "UPDATED", f"RECURRING_{sched['status'].upper()}")
                            st.rerun()

                    with act_col3:
                        if st.button("🗑 Delete", width="stretch", key=f"del_rec_{idx}"):
                            recurring_schedules.pop(idx)
                            save_json(RECURRING_FILE, recurring_schedules)
                            logger.log_event(sid, "DELETED", "RECURRING_SCHEDULE_DELETED")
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
                Create simulated checkout payment links and sync payments back to invoices.
            </div>
            """)

        with create_chk_col:
            if st.button(
                "＋ Create Checkout Link",
                type="primary",
                width="stretch",
                key="show_create_checkout_btn"
            ):
                st.session_state["show_create_checkout"] = True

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
                            f"{i.get('invoice_id')} | {i.get('customer_name')} | {format_currency(i.get('amount', 0))}"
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
                                "expires_at": expiry_date.isoformat()
                            }
                            checkouts.append(new_chk)
                            save_json(CHECKOUTS_FILE, checkouts)
                            logger.log_event(
                                target_inv.get("invoice_id", "UNKNOWN"),
                                "CREATED",
                                "CHECKOUT_LINK_CREATED",
                                {"checkout_id": chk_id}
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
            ("Total Checkout Links", str(len(checkouts)), "🔗", "All checkout sessions"),
            ("Pending Checkouts", str(len(pending_chks)), "⏳", "Awaiting payment"),
            ("Paid Checkouts", str(len(paid_chks)), "✅", "Completed checkouts"),
            ("Collected Amount", format_currency(collected_amount), "💳", "Paid via checkout"),
        ]

        ccols = st.columns(4)
        for col, item in zip(ccols, chk_metrics):
            with col:
                render_html(f"""
                <div class="metric-card">
                    <div class="metric-label">{safe(item[0])} {item[2]}</div>
                    <div class="metric-value">{safe(item[1])}</div>
                    <div class="metric-foot">{safe(item[3])}</div>
                </div>
                """)

        st.markdown("<br>", unsafe_allow_html=True)

        if not checkouts:
            st.info("No checkout links created yet. Click '＋ Create Checkout Link' to create one.")
        else:
            for idx, chk in enumerate(checkouts):
                chk_id = chk.get("checkout_id", f"CHK-{idx+1}")
                linked_inv_id = chk.get("invoice_id", "N/A")
                chk_status = str(chk.get("status", "PENDING")).upper()

                with st.container(border=True):
                    cinfo_col, cact_col1, cact_col2, cact_col3 = st.columns([2.6, 1.3, 1.0, 0.9], vertical_alignment="center")

                    with cinfo_col:
                        st.markdown(
                            f"**{chk_id}** · Invoice `{linked_inv_id}` · {chk.get('customer_name', 'Unknown')}  \n"
                            f"{format_currency(chk.get('amount', 0))} · Status: **{chk_status}** · "
                            f"Expires: `{chk.get('expires_at', 'N/A')}`  \n"
                            f"`{chk.get('checkout_url', '')}`"
                        )

                    with cact_col1:
                        if chk_status == "PENDING":
                            if st.button(
                                "💳 Simulate Paid",
                                type="primary",
                                width="stretch",
                                key=f"pay_chk_{idx}"
                            ):
                                chk["status"] = "PAID"
                                for inv in invoices:
                                    if inv.get("invoice_id") == linked_inv_id:
                                        inv["payment_status"] = "paid"
                                save_json(CHECKOUTS_FILE, checkouts)
                                save_json(INVOICES_FILE, invoices)
                                logger.log_event(
                                    linked_inv_id,
                                    "PAID",
                                    "CHECKOUT_PAYMENT_COMPLETED",
                                    {"checkout_id": chk_id}
                                )
                                st.success(f"Checkout {chk_id} paid! Invoice {linked_inv_id} marked as paid.")
                                st.rerun()
                        else:
                            st.caption(f"Status: {chk_status}")

                    with cact_col2:
                        if chk_status == "PENDING":
                            if st.button("🚫 Expire", width="stretch", key=f"exp_chk_{idx}"):
                                chk["status"] = "EXPIRED"
                                save_json(CHECKOUTS_FILE, checkouts)
                                logger.log_event(
                                    linked_inv_id,
                                    "EXPIRED",
                                    "CHECKOUT_EXPIRED",
                                    {"checkout_id": chk_id}
                                )
                                st.rerun()

                    with cact_col3:
                        if st.button("🗑 Delete", width="stretch", key=f"del_chk_{idx}"):
                            checkouts.pop(idx)
                            save_json(CHECKOUTS_FILE, checkouts)
                            logger.log_event(
                                linked_inv_id,
                                "DELETED",
                                "CHECKOUT_DELETED",
                                {"checkout_id": chk_id}
                            )
                            st.rerun()


# =========================================================
# REMINDER DRAFTS MANAGEMENT
# =========================================================

st.markdown("<br><br>", unsafe_allow_html=True)

st.markdown(
    '<div class="page-title" style="font-size:22px;">Reminder Drafts</div>',
    unsafe_allow_html=True
)

st.markdown(
    '<div class="page-subtitle">'
    'Review, approve, or reject generated payment reminders.'
    '</div>',
    unsafe_allow_html=True
)

st.markdown("<br>", unsafe_allow_html=True)

drafts = normalize_records(load_json(DRAFTS_FILE))

if not drafts:

    st.info("No reminder drafts available. Run automation first.")

else:

    for index, draft in enumerate(drafts):

        invoice_id = draft.get("invoice_id", "N/A")
        customer = draft.get("customer_name", "Unknown")
        status = draft.get("reminder_status", "PENDING_APPROVAL")

        with st.expander(
            f"📩 {invoice_id} | {customer} | {status}"
        ):

            st.write(f"**Customer Email:** {get_email(draft)}")
            st.write(f"**Subject:** {get_subject(draft)}")

            st.text_area(
                "Reminder Message",
                value=get_body(draft),
                height=150,
                disabled=True,
                key=f"reminder_body_{index}"
            )

            st.caption(
                "Simulation only. No real email is sent."
            )

            if status == "PENDING_APPROVAL":

                approve_col, reject_col = st.columns(2)

                with approve_col:

                    if st.button(
                        "✅ Approve",
                        type="primary",
                        key=f"approve_draft_{index}"
                    ):

                        drafts[index]["reminder_status"] = (
                            "APPROVED_FOR_SIMULATION"
                        )

                        drafts[index]["external_action"] = False

                        save_json(DRAFTS_FILE, drafts)

                        st.success("Reminder approved for simulation.")
                        st.rerun()

                with reject_col:

                    if st.button(
                        "❌ Reject",
                        key=f"reject_draft_{index}"
                    ):

                        drafts[index]["reminder_status"] = "REJECTED"
                        drafts[index]["external_action"] = False

                        save_json(DRAFTS_FILE, drafts)

                        st.warning("Reminder rejected.")
                        st.rerun()

            else:
                st.info(f"Status: {status}")


# =========================================================
# EXECUTION LOGS
# =========================================================

with st.expander("📝 Execution Logs"):

    logs = normalize_records(load_json(LOG_FILE))

    if logs:

        log_df = pd.DataFrame(logs)

        st.dataframe(
            log_df,
            width="stretch",
            hide_index=True
        )

        st.download_button(
            "⬇ Download Logs CSV",
            data=log_df.to_csv(index=False).encode("utf-8"),
            file_name="execution_logs.csv",
            mime="text/csv"
        )

    else:
        st.info("No execution logs available.")


# =========================================================
# FOOTER
# =========================================================

st.markdown("<br>", unsafe_allow_html=True)

render_html("""
<div style="text-align:center; color:#9999AD; font-size:10px; padding:15px;">
    FINNOVA · AI Invoice Reminder Automation · AUTO-011
    <br>
    Python · Streamlit · Mock Workflow
</div>
""")
