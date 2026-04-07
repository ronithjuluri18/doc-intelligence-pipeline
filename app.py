"""
dashboard/app.py — The Streamlit visual dashboard.

Streamlit turns Python code into a web app automatically.
You write Python, it creates a webpage — no HTML or CSS needed.
This is what you'll screenshot and demo to recruiters.

Run it with: streamlit run dashboard/app.py
It opens automatically at http://localhost:8501
"""

import os
import time
import json
from datetime import datetime

import streamlit as st
import requests
import pandas as pd

# ─── Config ──────────────────────────────────────────────────────────────────
API_URL = os.getenv("API_URL", "http://localhost:8000")

st.set_page_config(
    page_title="AI Document Intelligence",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ─── Custom CSS — makes it look polished ─────────────────────────────────────
st.markdown("""
<style>
    .main-header {
        font-size: 2rem;
        font-weight: 700;
        margin-bottom: 0.25rem;
    }
    .sub-header {
        color: #666;
        font-size: 1rem;
        margin-bottom: 2rem;
    }
    .metric-label {
        font-size: 0.8rem;
        color: #888;
        text-transform: uppercase;
        letter-spacing: 0.05em;
    }
    .success-box {
        background: #f0fdf4;
        border: 1px solid #86efac;
        border-radius: 8px;
        padding: 1rem;
        margin: 0.5rem 0;
    }
    .error-box {
        background: #fef2f2;
        border: 1px solid #fca5a5;
        border-radius: 8px;
        padding: 1rem;
        margin: 0.5rem 0;
    }
    .tag {
        display: inline-block;
        padding: 2px 10px;
        border-radius: 999px;
        font-size: 0.75rem;
        font-weight: 500;
        margin: 2px;
    }
</style>
""", unsafe_allow_html=True)


# ─── Helper: safe API call ────────────────────────────────────────────────────
def api_get(endpoint: str, params: dict = None) -> dict | list | None:
    """Call the FastAPI backend and handle errors gracefully."""
    try:
        resp = requests.get(f"{API_URL}{endpoint}", params=params, timeout=10)
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.ConnectionError:
        st.error("Cannot connect to API. Make sure Docker is running: `docker-compose up`")
        return None
    except Exception as e:
        st.error(f"API error: {e}")
        return None


def api_post(endpoint: str, data: dict) -> dict | None:
    """POST request to the FastAPI backend."""
    try:
        resp = requests.post(f"{API_URL}{endpoint}", json=data, timeout=60)
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.Timeout:
        st.error("Request timed out — large file? Try again.")
        return None
    except Exception as e:
        st.error(f"API error: {e}")
        return None


# ─── Header ───────────────────────────────────────────────────────────────────
st.markdown('<div class="main-header">AI Document Intelligence Pipeline</div>', unsafe_allow_html=True)
st.markdown('<div class="sub-header">Drop any PDF, invoice, email, or image — the AI extracts everything automatically</div>', unsafe_allow_html=True)

# ─── Sidebar: navigation ─────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("### Navigation")
    page = st.radio(
        "Go to",
        ["Upload & Extract", "Browse Documents", "Analytics", "Activity Log"],
        label_visibility="collapsed"
    )
    st.divider()
    st.markdown("### Pipeline status")
    health = api_get("/")
    if health:
        st.success("API running")
    else:
        st.error("API offline")

    st.markdown("### Tech stack")
    for tool, purpose in [
        ("N8N", "File watching & automation"),
        ("FastAPI", "Python API server"),
        ("GPT-4o-mini", "AI extraction engine"),
        ("PostgreSQL", "Structured data store"),
        ("Streamlit", "This dashboard"),
        ("Docker", "Runs everything"),
    ]:
        st.markdown(f"**{tool}** — {purpose}")


# ═════════════════════════════════════════════════════════════════════════════
# PAGE 1: UPLOAD & EXTRACT
# ═════════════════════════════════════════════════════════════════════════════
if page == "Upload & Extract":

    # ── Stats row at top ───────────────────────────────────────────────────
    stats = api_get("/stats")
    if stats:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Documents processed", stats.get("total_documents", 0))
        c2.metric("Total spend extracted", f"${float(stats.get('total_spend', 0)):,.2f}")
        c3.metric("Unique vendors", stats.get("unique_vendors", 0))
        c4.metric("Avg processing time", f"{int(float(stats.get('avg_processing_ms', 0)))}ms")

    st.divider()

    # ── Upload panel ───────────────────────────────────────────────────────
    st.subheader("Upload a document")
    st.markdown("The AI will read it and extract: vendor, amount, date, line items, summary, and key entities.")

    uploaded_file = st.file_uploader(
        "Drop your file here",
        type=["pdf", "png", "jpg", "jpeg", "txt", "eml"],
        help="Supported: PDF, PNG, JPG (receipts/photos), TXT, EML (emails)"
    )

    if uploaded_file:
        # Save to the shared folder that N8N watches
        save_dir = "/files" if os.path.exists("/files") else "./ingestion/sample_docs"
        save_path = os.path.join(save_dir, uploaded_file.name)

        with open(save_path, "wb") as f:
            f.write(uploaded_file.getbuffer())

        st.info(f"File saved: {uploaded_file.name} ({uploaded_file.size / 1024:.1f} KB)")

        # ── Trigger extraction ─────────────────────────────────────────────
        with st.spinner("AI is reading your document... (usually 2–5 seconds)"):
            result = api_post("/extract", {
                "file_path": save_path,
                "trigger_source": "dashboard_upload"
            })

        if result:
            # ── Show extraction results ────────────────────────────────────
            st.markdown('<div class="success-box">Extraction complete!</div>', unsafe_allow_html=True)

            col1, col2, col3 = st.columns(3)
            col1.metric("Document type", result.get("document_type", "—").upper())
            col2.metric("Vendor", result.get("vendor_name") or "—")
            col3.metric(
                "Amount",
                f"{result.get('currency','USD')} {float(result.get('total_amount', 0) or 0):,.2f}"
            )

            col4, col5, col6 = st.columns(3)
            col4.metric("Date", result.get("doc_date") or "—")
            col5.metric("Due date", result.get("due_date") or "—")
            meta = result.get("_meta", {})
            col6.metric("Processing time", f"{meta.get('processing_ms', 0)}ms")

            st.markdown("**Summary**")
            st.info(result.get("summary", "No summary available"))

            # Line items
            line_items = result.get("line_items", [])
            if line_items:
                st.markdown("**Line items**")
                df_items = pd.DataFrame(line_items)
                st.dataframe(df_items, use_container_width=True)

            # Key entities
            entities = result.get("key_entities", [])
            if entities:
                st.markdown("**Key entities found**")
                st.markdown(" ".join([
                    f'<span class="tag" style="background:#e8f4fd;color:#1d6fa4">{e}</span>'
                    for e in entities
                ]), unsafe_allow_html=True)

            # Full JSON (expandable)
            with st.expander("Show full extracted JSON"):
                display_result = {k: v for k, v in result.items() if not k.startswith("_")}
                st.json(display_result)


# ═════════════════════════════════════════════════════════════════════════════
# PAGE 2: BROWSE DOCUMENTS
# ═════════════════════════════════════════════════════════════════════════════
elif page == "Browse Documents":
    st.subheader("Browse all processed documents")

    # ── Filters ────────────────────────────────────────────────────────────
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        vendor_filter = st.text_input("Vendor name contains", placeholder="e.g. Acme")
    with col2:
        type_filter = st.selectbox(
            "Document type",
            ["All", "invoice", "receipt", "contract", "email", "bank_statement", "other"]
        )
    with col3:
        min_amount = st.number_input("Min amount ($)", value=0.0, min_value=0.0)
    with col4:
        limit = st.slider("Max results", 10, 200, 50)

    # Build query params
    params = {"limit": limit}
    if vendor_filter:
        params["vendor_name"] = vendor_filter
    if type_filter != "All":
        params["document_type"] = type_filter
    if min_amount > 0:
        params["min_amount"] = min_amount

    docs = api_get("/documents", params)

    if docs is not None:
        if len(docs) == 0:
            st.info("No documents found. Upload some files on the 'Upload & Extract' page!")
        else:
            st.markdown(f"Showing **{len(docs)}** documents")
            df = pd.DataFrame(docs)

            # Format columns nicely
            if "total_amount" in df.columns:
                df["total_amount"] = df["total_amount"].apply(
                    lambda x: f"${float(x):,.2f}" if x is not None else "—"
                )
            if "processing_ms" in df.columns:
                df["processing_ms"] = df["processing_ms"].apply(
                    lambda x: f"{x}ms" if x else "—"
                )

            display_cols = [
                "filename", "document_type", "vendor_name",
                "total_amount", "currency", "doc_date",
                "summary", "model_used", "processing_ms"
            ]
            display_cols = [c for c in display_cols if c in df.columns]
            st.dataframe(df[display_cols], use_container_width=True)

            # Download as CSV button
            csv = df.to_csv(index=False)
            st.download_button(
                "Download as CSV",
                csv,
                "documents.csv",
                "text/csv"
            )


# ═════════════════════════════════════════════════════════════════════════════
# PAGE 3: ANALYTICS
# ═════════════════════════════════════════════════════════════════════════════
elif page == "Analytics":
    st.subheader("Spend analytics")

    stats = api_get("/stats")
    vendors = api_get("/vendors")

    if stats:
        # Document type breakdown
        col1, col2 = st.columns(2)
        with col1:
            st.markdown("**Document types processed**")
            type_data = {
                "Invoice": stats.get("invoices", 0),
                "Receipt": stats.get("receipts", 0),
                "Contract": stats.get("contracts", 0),
                "Email": stats.get("emails", 0),
            }
            type_df = pd.DataFrame(
                list(type_data.items()),
                columns=["Type", "Count"]
            )
            st.bar_chart(type_df.set_index("Type"))

        with col2:
            if vendors:
                st.markdown("**Top vendors by spend**")
                vendor_df = pd.DataFrame(vendors)
                if "total_spend" in vendor_df.columns and "vendor_name" in vendor_df.columns:
                    vendor_df["total_spend"] = vendor_df["total_spend"].apply(float)
                    st.bar_chart(
                        vendor_df[["vendor_name", "total_spend"]].set_index("vendor_name")
                    )


# ═════════════════════════════════════════════════════════════════════════════
# PAGE 4: ACTIVITY LOG
# ═════════════════════════════════════════════════════════════════════════════
elif page == "Activity Log":
    st.subheader("Pipeline activity log")
    st.markdown("Every file that passed through the pipeline — including failures.")

    if st.button("Refresh"):
        st.rerun()

    log = api_get("/ingestion-log", {"limit": 50})

    if log:
        for entry in log:
            status = entry.get("status", "")
            icon = {"done": "✅", "processing": "⏳", "failed": "❌", "pending": "🕐"}.get(status, "•")
            color = {"done": "#f0fdf4", "failed": "#fef2f2", "processing": "#fefce8"}.get(status, "#f9f9f9")

            st.markdown(f"""
            <div style="background:{color};border-radius:8px;padding:10px 14px;margin:4px 0;
                        border:0.5px solid #e2e8f0;font-size:13px">
                {icon} <b>{entry.get('filename','—')}</b>
                &nbsp;·&nbsp; {entry.get('file_type','?').upper()}
                &nbsp;·&nbsp; {entry.get('file_size_kb', '?')} KB
                &nbsp;·&nbsp; {status.upper()}
                &nbsp;·&nbsp; <span style="color:#888">{entry.get('detected_at','')}</span>
                {f"<br><span style='color:#e11d48;font-size:12px'>{entry.get('error_msg','')}</span>" if entry.get('error_msg') else ''}
            </div>
            """, unsafe_allow_html=True)
