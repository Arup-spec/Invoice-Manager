-- FINNOVA Invoice Manager — Supabase PostgreSQL Schema
-- Run this SQL in the Supabase SQL Editor before connecting Streamlit Cloud.

create table if not exists public.finnova_invoices (
    invoice_id text primary key,
    customer_name text not null,
    customer_email text not null,
    amount numeric(14, 2) not null check (amount > 0),
    currency text not null default 'INR',
    due_date date not null,
    payment_status text not null check (payment_status in ('paid', 'unpaid', 'pending')),
    updated_at timestamptz not null default now()
);

create table if not exists public.finnova_reminder_drafts (
    invoice_id text primary key,
    customer_name text not null,
    customer_email text not null,
    email_subject text not null,
    email_body text not null,
    days_overdue integer not null default 0,
    reminder_status text not null default 'PENDING_APPROVAL',
    external_action boolean not null default false,
    updated_at timestamptz not null default now()
);

create table if not exists public.finnova_processed_ids (
    invoice_id text primary key,
    processed_at timestamptz not null default now()
);

create table if not exists public.finnova_execution_logs (
    id bigint generated always as identity primary key,
    timestamp text not null,
    invoice_id text not null,
    status text not null,
    action text not null,
    details jsonb
);

create table if not exists public.finnova_recurring_schedules (
    schedule_id text primary key,
    customer_name text not null,
    customer_email text not null,
    amount numeric(14, 2) not null check (amount > 0),
    currency text not null default 'INR',
    frequency text not null check (frequency in ('Weekly', 'Monthly', 'Quarterly')),
    next_billing_date date not null,
    status text not null check (status in ('active', 'paused')),
    last_generated date
);

create table if not exists public.finnova_checkouts (
    checkout_id text primary key,
    invoice_id text not null,
    customer_name text not null,
    customer_email text not null,
    amount numeric(14, 2) not null check (amount > 0),
    currency text not null default 'INR',
    checkout_url text not null,
    status text not null check (status in ('PENDING', 'PAID', 'EXPIRED')),
    created_at date not null,
    expires_at date not null
);

create index if not exists idx_finnova_invoices_status on public.finnova_invoices (payment_status);
create index if not exists idx_finnova_logs_timestamp on public.finnova_execution_logs (timestamp desc);
create index if not exists idx_finnova_checkouts_invoice on public.finnova_checkouts (invoice_id);
