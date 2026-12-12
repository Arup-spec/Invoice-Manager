# FINNOVA — Invoice Reminder Automation System

A Python and Streamlit application for managing invoices, recurring billing schedules, simulated checkout payment links, and automated overdue payment reminder drafts with human-in-the-loop approval.

> **Simulation Notice:** All email reminders and checkout payments are simulated locally. No real emails or external payment transactions are sent.

---

## Features

- **Overview Dashboard:** Displays key invoice metrics (Overdue, Due Within Next Month, Average Time to Get Paid, Available for Instant Payout), lets you trigger the automation workflow or reset processed history, and previews all invoice records.
- **Invoices Management:**
  - Filter invoices by status (`All Invoices`, `Unpaid`, `Paid`, `Pending`), customer, due-date range, or search query.
  - **Create** new invoices and **Edit** saved invoices with validation powered by `validator.py` and optional re-evaluation in the next automation run.
  - Inspect invoice details, reminder workflow status, and generated reminder drafts.
- **Payments Tracking:** View counts and tabular breakdowns of paid vs. pending/unpaid invoices.
- **Recurring Billing (`data/recurring_schedules.json`):** Create `Weekly`, `Monthly`, or `Quarterly` billing schedules, pause/resume or delete schedules, and generate invoices directly into `data/invoices.json` while advancing `next_billing_date`.
- **Checkout Links (`data/checkouts.json`):** Generate simulated checkout links for unpaid/pending invoices, simulate payment (automatically marking the linked invoice `paid`), or expire/delete links.
- **Reminder Drafts & Execution Logs:** Review, approve (`APPROVED_FOR_SIMULATION`), or reject (`REJECTED`) generated drafts, inspect execution logs (`output/execution_log.json`), and download logs as CSV.
- **CLI Automation Workflow (`main.py`):** Validates invoices, skips paid or duplicate-processed invoices, checks overdue days, generates reminder drafts, simulates email delivery with bounded retries (`MAX_RETRIES = 3`), and prompts for approval in interactive mode (leaving drafts as `PENDING_APPROVAL` in non-interactive runs).

---

## Project Structure

```text
.
├── .streamlit/
│   └── config.toml                # Light theme configuration
├── data/
│   ├── invoices.json              # Invoice records
│   ├── recurring_schedules.json   # Recurring billing schedules
│   └── checkouts.json             # Simulated checkout payment links
├── output/
│   ├── execution_log.json         # Workflow & UI audit logs
│   ├── processed_invoice_ids.json # Duplicate-prevention tracking
│   └── reminder_drafts.json       # Generated reminder drafts
├── tests/
│   ├── test_recovery.py           # Retry & recovery unit tests
│   └── test_workflow.py           # Validation, workflow, and edge-case tests
├── app.py                         # Streamlit web application
├── logger.py                      # JSON event logger
├── main.py                        # CLI automation workflow runner
├── mock_service.py                # Mock email service with bounded retries
├── overdue_checker.py             # Overdue date calculation
├── reminder_generator.py          # Payment reminder draft builder
├── validator.py                   # Invoice schema and field validator
├── requirements.txt               # Python dependencies
└── .gitignore
```

---

## Getting Started

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Run the Web App (Streamlit)

```bash
streamlit run app.py
```

### 3. Run the CLI Workflow Directly

```bash
python main.py
```

---

## Running Tests

Run the full unit test suite:

```bash
python -m unittest discover -s tests -v
```

---

## Deployment (Streamlit Community Cloud)

1. Push this repository (including `app.py`, `requirements.txt`, `.streamlit/config.toml`, and `data/`) to GitHub.
2. In [Streamlit Community Cloud](https://share.streamlit.io/), create a new app pointing to your repository and set the main file path to `app.py`.

> **Note:** Data is stored in local JSON files (`data/` and `output/`). On ephemeral hosting such as Streamlit Community Cloud, changes made in the UI persist during an active session and reset when the container restarts.
