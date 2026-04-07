"""
api/main.py — The FastAPI server.

FastAPI is a Python framework for building APIs.
An API is like a waiter in a restaurant:
  - You (or N8N) send a request: "Please extract this document"
  - The waiter (FastAPI) takes your request to the kitchen (extractor.py)
  - The kitchen does the work and sends back the result
  - The waiter delivers the result back to you

This server runs at http://localhost:8000
You can see all available endpoints at http://localhost:8000/docs
"""

import os
import json
import logging
import sys
from datetime import datetime, date
from pathlib import Path
from typing import Optional, List

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import psycopg2
import psycopg2.extras

# Add parent directory to path so we can import extraction module
sys.path.insert(0, str(Path(__file__).parent.parent))
from extraction.extractor import extract_document

# ─── Logging setup ────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)
logger = logging.getLogger(__name__)

# ─── FastAPI app ──────────────────────────────────────────────────────────────
app = FastAPI(
    title="AI Document Intelligence Pipeline",
    description="Extracts structured data from PDFs, invoices, emails, and images using GenAI",
    version="1.0.0"
)

# Allow the Streamlit dashboard to talk to this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Database connection ──────────────────────────────────────────────────────
def get_db():
    """
    Connect to PostgreSQL.
    psycopg2 is the Python library that talks to PostgreSQL —
    it's the "phone line" between our Python code and the database.
    """
    db_url = os.getenv(
        "DATABASE_URL",
        "postgresql://admin:admin123@localhost:5432/docpipeline"
    )
    conn = psycopg2.connect(db_url)
    conn.autocommit = True
    return conn


def serialize(obj):
    """Helper to convert dates/datetimes to strings for JSON responses."""
    if isinstance(obj, (date, datetime)):
        return obj.isoformat()
    return str(obj)


# ─── Request/Response models ──────────────────────────────────────────────────
class ExtractRequest(BaseModel):
    """What N8N (or anyone) sends us when requesting extraction."""
    file_path: str                  # path to the file to process
    trigger_source: str = "api"     # where did this request come from?


class DocumentFilter(BaseModel):
    """Filters for querying documents."""
    vendor_name: Optional[str] = None
    document_type: Optional[str] = None
    min_amount: Optional[float] = None
    max_amount: Optional[float] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    limit: int = 50


# ─── ENDPOINT 1: Health check ─────────────────────────────────────────────────
@app.get("/")
def health_check():
    """
    The simplest possible endpoint — just confirms the API is running.
    Like knocking on a door and getting an answer.
    """
    return {
        "status": "running",
        "service": "AI Document Intelligence Pipeline",
        "version": "1.0.0",
        "docs": "/docs"
    }


# ─── ENDPOINT 2: Extract a document ──────────────────────────────────────────
@app.post("/extract")
def extract(request: ExtractRequest):
    """
    THE MAIN ENDPOINT — this is what N8N calls.

    Steps:
    1. Log the file as 'processing' in ingestion_log
    2. Read the file and send to AI
    3. Save extracted data to documents table
    4. Return the extracted JSON

    N8N sends: {"file_path": "/files/invoice.pdf"}
    We return: {"vendor_name": "Acme", "total_amount": 500.00, ...}
    """
    file_path = request.file_path

    # Check the file actually exists
    if not Path(file_path).exists():
        raise HTTPException(status_code=404, detail=f"File not found: {file_path}")

    conn = get_db()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    # ── Log the file as 'processing' ──────────────────────────────────────
    filename = Path(file_path).name
    file_size_kb = round(Path(file_path).stat().st_size / 1024, 2)
    file_type = Path(file_path).suffix.lstrip('.').lower()

    cur.execute("""
        INSERT INTO ingestion_log (filename, file_type, file_path, file_size_kb, status)
        VALUES (%s, %s, %s, %s, 'processing')
        RETURNING id
    """, (filename, file_type, file_path, file_size_kb))

    ingestion_id = cur.fetchone()["id"]
    logger.info(f"Processing file: {filename} (ingestion_id={ingestion_id})")

    try:
        # ── Call the AI extractor ──────────────────────────────────────────
        extracted = extract_document(file_path)
        meta = extracted.pop("_meta", {})

        # ── Save to documents table ────────────────────────────────────────
        cur.execute("""
            INSERT INTO documents (
                ingestion_id, filename, document_type,
                vendor_name, vendor_email,
                doc_date, due_date,
                total_amount, currency,
                summary, line_items, key_entities, raw_json,
                model_used, tokens_used, processing_ms
            ) VALUES (
                %s, %s, %s,
                %s, %s,
                %s::date, %s::date,
                %s, %s,
                %s, %s::jsonb, %s::jsonb, %s::jsonb,
                %s, %s, %s
            ) RETURNING id
        """, (
            ingestion_id,
            filename,
            extracted.get("document_type"),
            extracted.get("vendor_name"),
            extracted.get("vendor_email"),
            extracted.get("doc_date"),
            extracted.get("due_date"),
            extracted.get("total_amount"),
            extracted.get("currency", "USD"),
            extracted.get("summary"),
            json.dumps(extracted.get("line_items", [])),
            json.dumps(extracted.get("key_entities", [])),
            json.dumps(extracted),
            meta.get("model_used"),
            meta.get("tokens_used"),
            meta.get("processing_ms"),
        ))

        doc_id = cur.fetchone()["id"]

        # ── Update ingestion log to 'done' ────────────────────────────────
        cur.execute(
            "UPDATE ingestion_log SET status='done' WHERE id=%s",
            (ingestion_id,)
        )

        # ── Refresh the monthly spend summary ────────────────────────────
        _refresh_monthly_spend(cur)

        logger.info(f"Extraction saved: doc_id={doc_id}, vendor={extracted.get('vendor_name')}")
        extracted["_id"] = doc_id
        extracted["_meta"] = meta
        return extracted

    except Exception as e:
        # If anything goes wrong, mark the ingestion as failed
        cur.execute(
            "UPDATE ingestion_log SET status='failed', error_msg=%s WHERE id=%s",
            (str(e), ingestion_id)
        )
        logger.error(f"Extraction failed for {filename}: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        cur.close()
        conn.close()


# ─── ENDPOINT 3: Get all documents (with optional filters) ────────────────────
@app.get("/documents")
def get_documents(
    vendor_name: Optional[str] = None,
    document_type: Optional[str] = None,
    min_amount: Optional[float] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    limit: int = 100
):
    """
    Fetch documents from the database with optional filters.
    The Streamlit dashboard calls this to show the searchable table.
    """
    conn = get_db()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    # Build query dynamically based on which filters are provided
    conditions = ["1=1"]    # always true — a safe starting point
    params = []

    if vendor_name:
        conditions.append("LOWER(vendor_name) LIKE LOWER(%s)")
        params.append(f"%{vendor_name}%")
    if document_type:
        conditions.append("document_type = %s")
        params.append(document_type)
    if min_amount:
        conditions.append("total_amount >= %s")
        params.append(min_amount)
    if date_from:
        conditions.append("doc_date >= %s::date")
        params.append(date_from)
    if date_to:
        conditions.append("doc_date <= %s::date")
        params.append(date_to)

    params.append(limit)
    query = f"""
        SELECT id, filename, document_type, vendor_name, vendor_email,
               doc_date, due_date, total_amount, currency,
               summary, model_used, tokens_used, processing_ms, processed_at
        FROM documents
        WHERE {' AND '.join(conditions)}
        ORDER BY processed_at DESC
        LIMIT %s
    """

    cur.execute(query, params)
    rows = cur.fetchall()
    cur.close()
    conn.close()

    # Convert to regular dicts and handle date serialization
    return [
        {k: serialize(v) if isinstance(v, (date, datetime)) else v
         for k, v in dict(row).items()}
        for row in rows
    ]


# ─── ENDPOINT 4: Get dashboard stats ──────────────────────────────────────────
@app.get("/stats")
def get_stats():
    """
    Returns the 4 big numbers shown at the top of the Streamlit dashboard:
    total documents, total spend, unique vendors, avg processing time.
    """
    conn = get_db()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    cur.execute("""
        SELECT
            COUNT(*)                              AS total_documents,
            COUNT(DISTINCT vendor_name)           AS unique_vendors,
            COALESCE(SUM(total_amount), 0)        AS total_spend,
            COALESCE(AVG(processing_ms), 0)       AS avg_processing_ms,
            COUNT(CASE WHEN document_type='invoice'  THEN 1 END) AS invoices,
            COUNT(CASE WHEN document_type='receipt'  THEN 1 END) AS receipts,
            COUNT(CASE WHEN document_type='contract' THEN 1 END) AS contracts,
            COUNT(CASE WHEN document_type='email'    THEN 1 END) AS emails
        FROM documents
    """)

    stats = dict(cur.fetchone())
    cur.close()
    conn.close()

    # Convert Decimal to float for JSON serialization
    for key in ["total_spend", "avg_processing_ms"]:
        if stats[key] is not None:
            stats[key] = float(stats[key])

    return stats


# ─── ENDPOINT 5: Get vendor spend summary ─────────────────────────────────────
@app.get("/vendors")
def get_vendors():
    """
    Returns spend by vendor — used for the bar chart in the dashboard.
    """
    conn = get_db()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    cur.execute("""
        SELECT
            vendor_name,
            COUNT(*)              AS doc_count,
            SUM(total_amount)     AS total_spend,
            MIN(doc_date)         AS first_seen,
            MAX(doc_date)         AS last_seen
        FROM documents
        WHERE vendor_name IS NOT NULL
          AND total_amount IS NOT NULL
        GROUP BY vendor_name
        ORDER BY total_spend DESC
        LIMIT 20
    """)

    rows = cur.fetchall()
    cur.close()
    conn.close()

    return [
        {k: serialize(v) if isinstance(v, (date, datetime)) else
             float(v) if hasattr(v, '__float__') else v
         for k, v in dict(row).items()}
        for row in rows
    ]


# ─── ENDPOINT 6: Get ingestion log ────────────────────────────────────────────
@app.get("/ingestion-log")
def get_ingestion_log(limit: int = 20):
    """Returns the most recent file processing events — shown in the activity feed."""
    conn = get_db()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    cur.execute("""
        SELECT id, filename, file_type, file_size_kb, status, error_msg, detected_at
        FROM ingestion_log
        ORDER BY detected_at DESC
        LIMIT %s
    """, (limit,))

    rows = cur.fetchall()
    cur.close()
    conn.close()

    return [
        {k: serialize(v) if isinstance(v, (date, datetime)) else v
         for k, v in dict(row).items()}
        for row in rows
    ]


# ─── Helper: refresh monthly vendor spend ─────────────────────────────────────
def _refresh_monthly_spend(cur):
    """
    Rebuild the monthly_vendor_spend summary table.
    This runs after every document is processed.
    It's like recounting the totals in a cashbook after adding a new entry.
    """
    cur.execute("DELETE FROM monthly_vendor_spend")
    cur.execute("""
        INSERT INTO monthly_vendor_spend (vendor_name, month, document_count, total_spend, currency)
        SELECT
            vendor_name,
            DATE_TRUNC('month', doc_date)::date AS month,
            COUNT(*)                             AS document_count,
            SUM(total_amount)                    AS total_spend,
            currency
        FROM documents
        WHERE vendor_name IS NOT NULL
          AND doc_date IS NOT NULL
          AND total_amount IS NOT NULL
        GROUP BY vendor_name, DATE_TRUNC('month', doc_date), currency
    """)
