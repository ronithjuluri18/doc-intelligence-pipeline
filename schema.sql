-- ─────────────────────────────────────────────────────────────────────────
-- AI Document Intelligence Pipeline — PostgreSQL Schema
-- This file runs automatically when PostgreSQL starts via Docker
-- ─────────────────────────────────────────────────────────────────────────

-- ─── Table 1: ingestion_log ───────────────────────────────────────────────
-- Think of this as the "postman's logbook"
-- Every file that lands in the watched folder gets a row here
-- ─────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS ingestion_log (
    id           SERIAL PRIMARY KEY,
    filename     TEXT NOT NULL,
    file_type    TEXT,                          -- 'pdf', 'image', 'email', 'text'
    file_path    TEXT,
    file_size_kb NUMERIC,
    detected_at  TIMESTAMP DEFAULT NOW(),
    status       TEXT DEFAULT 'pending',        -- pending / processing / done / failed
    error_msg    TEXT                           -- filled in if extraction fails
);

-- ─── Table 2: documents ───────────────────────────────────────────────────
-- This is where all extracted intelligence lives
-- Each row = one processed document with all its fields pulled out
-- ─────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS documents (
    id              SERIAL PRIMARY KEY,
    ingestion_id    INTEGER REFERENCES ingestion_log(id),
    filename        TEXT,

    -- What the AI figured out about the document
    document_type   TEXT,           -- invoice / receipt / contract / email / other
    vendor_name     TEXT,
    vendor_email    TEXT,
    doc_date        DATE,
    due_date        DATE,
    total_amount    NUMERIC(12,2),
    currency        TEXT DEFAULT 'USD',
    summary         TEXT,           -- one-sentence AI-generated summary

    -- Line items stored as JSON (e.g. [{item, qty, price}, ...])
    line_items      JSONB DEFAULT '[]',

    -- Key names, companies, dates the AI found
    key_entities    JSONB DEFAULT '[]',

    -- The complete raw JSON output from the AI (for debugging)
    raw_json        JSONB,

    -- Performance tracking
    model_used      TEXT,           -- which AI model processed this
    tokens_used     INTEGER,
    processing_ms   INTEGER,        -- how long extraction took in milliseconds
    processed_at    TIMESTAMP DEFAULT NOW()
);

-- ─── Table 3: monthly_vendor_spend (materialised view) ────────────────────
-- Pre-aggregated summary: how much spent per vendor per month
-- This is what dbt would normally build — we create it directly here
-- ─────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS monthly_vendor_spend (
    id             SERIAL PRIMARY KEY,
    vendor_name    TEXT,
    month          DATE,
    document_count INTEGER,
    total_spend    NUMERIC(12,2),
    currency       TEXT,
    refreshed_at   TIMESTAMP DEFAULT NOW()
);

-- ─── Indexes for fast filtering ───────────────────────────────────────────
CREATE INDEX IF NOT EXISTS idx_documents_vendor    ON documents(vendor_name);
CREATE INDEX IF NOT EXISTS idx_documents_type      ON documents(document_type);
CREATE INDEX IF NOT EXISTS idx_documents_date      ON documents(doc_date);
CREATE INDEX IF NOT EXISTS idx_documents_amount    ON documents(total_amount);
CREATE INDEX IF NOT EXISTS idx_ingestion_status    ON ingestion_log(status);

-- ─── Seed data: a few example rows so the dashboard isn't empty ───────────
INSERT INTO ingestion_log (filename, file_type, status) VALUES
    ('sample_invoice.pdf',  'pdf',   'done'),
    ('sample_receipt.png',  'image', 'done'),
    ('sample_contract.pdf', 'pdf',   'done')
ON CONFLICT DO NOTHING;
