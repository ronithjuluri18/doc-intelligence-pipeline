# AI Document Intelligence Pipeline

> Drop any PDF, invoice, email, or image. The AI reads it, extracts every field, and makes it queryable in seconds — fully automated, zero human intervention.

![Python](https://img.shields.io/badge/Python-3.11-blue?style=flat-square&logo=python)
![FastAPI](https://img.shields.io/badge/FastAPI-0.111-green?style=flat-square)
![Docker](https://img.shields.io/badge/Docker-Compose-blue?style=flat-square&logo=docker)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-15-blue?style=flat-square&logo=postgresql)
![License](https://img.shields.io/badge/License-MIT-green?style=flat-square)

---

## What this project does

80% of enterprise data is trapped inside unstructured documents — PDFs, invoices, scanned receipts, emails, contracts. Traditional databases and analytics tools cannot see inside them.

This pipeline solves that. It:

1. **Watches** a folder automatically using N8N
2. **Reads** any document format (PDF, image, email, plain text)
3. **Extracts** every key field using GPT-4 or Claude AI
4. **Stores** clean, structured data in PostgreSQL
5. **Serves** a searchable dashboard built with Streamlit

**Processing time:** ~3 seconds per document
**Infrastructure cost:** $0 (fully open-source)
**LLM cost:** ~$0.001 per document (GPT-4o-mini)

---

## Demo

```
Drop invoice.pdf → AI reads it → vendor, amount, date, line items appear in dashboard
Drop receipt.png → OCR reads it → same structured output
Drop email.eml  → parser reads it → sender, action items, amounts extracted
```

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│  Layer 1 — Ingestion                                        │
│  N8N watches /files → logs to PostgreSQL → triggers API     │
├─────────────────────────────────────────────────────────────┤
│  Layer 2 — Reading                                          │
│  PyMuPDF (PDF) │ Tesseract OCR (images) │ text reader (eml)│
├─────────────────────────────────────────────────────────────┤
│  Layer 3 — GenAI Extraction                                 │
│  Prompt + document text → GPT-4o-mini → structured JSON    │
├─────────────────────────────────────────────────────────────┤
│  Layer 4 — Storage                                          │
│  PostgreSQL (normalised) │ JSONB (raw) │ Delta Lake (archive│
├─────────────────────────────────────────────────────────────┤
│  Layer 5 — Serving                                          │
│  FastAPI REST API → Streamlit dashboard                     │
└─────────────────────────────────────────────────────────────┘
```

---

## Tech stack

| Tool | Purpose | Why chosen |
|------|---------|------------|
| **N8N** | File watching & automation | Open-source, self-hosted, visual workflow builder |
| **FastAPI** | Python API server | Auto-docs, async support, Pydantic validation |
| **GPT-4o-mini / Claude** | AI extraction engine | $0.001/doc, JSON mode, swappable via env variable |
| **PyMuPDF** | PDF text extraction | Fastest Python PDF library, handles corrupted files |
| **Tesseract OCR** | Image text reading | Google's OCR engine, industry standard |
| **PostgreSQL** | Structured data store | JSONB columns make raw JSON queryable via SQL |
| **Delta Lake** | Long-term Parquet archive | Time-travel queries, open table format |
| **dbt** | SQL transformations | Version-controlled aggregations, industry standard |
| **Streamlit** | Dashboard UI | Python → web app, zero HTML/CSS needed |
| **Docker Compose** | Service orchestration | One command runs everything |

---

## Quick start

### Prerequisites
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) installed and running
- An OpenAI API key from [platform.openai.com](https://platform.openai.com/api-keys)
  *(or Anthropic key from [console.anthropic.com](https://console.anthropic.com))*

### 3-command setup

```bash
# 1. Clone the repo
git clone https://github.com/YOUR_USERNAME/doc-intelligence-pipeline.git
cd doc-intelligence-pipeline

# 2. Add your API key
cp .env.example .env
# Open .env in any text editor and paste your OPENAI_API_KEY

# 3. Start everything
docker-compose up --build
```

That's it. Four services start automatically:

| Service | URL | What it is |
|---------|-----|------------|
| Streamlit Dashboard | http://localhost:8501 | Upload docs, view results |
| FastAPI docs | http://localhost:8000/docs | API explorer |
| N8N workflows | http://localhost:5678 | Automation editor |
| PostgreSQL | localhost:5432 | Database |

### Test it immediately

```bash
# Drop the sample invoice into the watched folder
cp ingestion/sample_docs/sample_invoice.txt ingestion/sample_docs/test_invoice.txt

# Watch N8N pick it up and the dashboard update
# Open http://localhost:8501 to see the result
```

---

## Project structure

```
doc-intelligence-pipeline/
├── docker-compose.yml          ← starts all 4 services
├── .env.example                ← copy to .env, add your API key
├── .gitignore
├── README.md
│
├── api/                        ← FastAPI extraction server
│   ├── main.py                 ← all REST endpoints
│   ├── requirements.txt
│   └── Dockerfile
│
├── dashboard/                  ← Streamlit web UI
│   ├── app.py                  ← 4-page dashboard
│   ├── requirements.txt
│   └── Dockerfile
│
├── extraction/                 ← AI extraction logic
│   ├── extractor.py            ← reads docs, calls LLM, parses JSON
│   └── prompts.py              ← all LLM prompts
│
├── ingestion/
│   ├── n8n_workflows/
│   │   └── file_watcher.json   ← import this into N8N
│   └── sample_docs/            ← drop test files here
│
├── storage/
│   ├── schema.sql              ← PostgreSQL tables (auto-runs on startup)
│   ├── monthly_vendor_spend.sql
│   └── dbt/                   ← dbt transformation models
│       └── models/
│           ├── vendor_spend.sql
│           └── doc_type_summary.sql
│
├── scripts/
│   ├── run_local.sh            ← run without Docker (dev mode)
│   └── test_pipeline.sh        ← end-to-end test script
│
└── tests/
    └── test_extractor.py       ← pytest unit tests
```

---

## API reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/` | Health check |
| `POST` | `/extract` | Extract a document by file path |
| `GET` | `/documents` | List documents with optional filters |
| `GET` | `/stats` | Dashboard summary metrics |
| `GET` | `/vendors` | Vendor spend breakdown |
| `GET` | `/ingestion-log` | File processing history |

### Example extraction request

```bash
curl -X POST http://localhost:8000/extract \
  -H "Content-Type: application/json" \
  -d '{"file_path": "/files/invoice.pdf"}'
```

### Example response

```json
{
  "document_type": "invoice",
  "vendor_name": "Acme Corporation",
  "vendor_email": "billing@acme.com",
  "doc_date": "2024-03-15",
  "due_date": "2024-04-15",
  "total_amount": 9072.00,
  "currency": "USD",
  "summary": "Invoice from Acme for web development and cloud setup services",
  "line_items": [
    {"description": "Web Development", "quantity": 40, "unit_price": 150.00, "total": 6000.00}
  ],
  "key_entities": ["INV-2024-0042", "TechStartup Inc", "First National Bank"]
}
```

---

## Running tests

```bash
# From the project root
pip install pytest
pytest tests/ -v
```

---

## Supported document types

| Format | Reader | Examples |
|--------|--------|---------|
| `.pdf` | PyMuPDF | Invoices, contracts, reports, statements |
| `.png` `.jpg` `.jpeg` | Tesseract OCR | Scanned receipts, photos of documents |
| `.eml` | Text reader | Emails with payment reminders, notifications |
| `.txt` | Text reader | Plain text invoices, data exports |

---

## Environment variables

| Variable | Required | Description |
|----------|----------|-------------|
| `LLM_PROVIDER` | No | `openai` (default) or `anthropic` |
| `OPENAI_API_KEY` | If using OpenAI | From platform.openai.com |
| `ANTHROPIC_API_KEY` | If using Anthropic | From console.anthropic.com |
| `DATABASE_URL` | No | Defaults to Docker PostgreSQL |

---

## LinkedIn post template

```
I built a pipeline that turns messy PDFs, invoices, emails, and 
scanned images into clean, searchable structured data — automatically.

Drop any document in → AI reads it → every field extracted in 3 seconds.

How it works:
→ N8N watches a folder 24/7
→ PyMuPDF / Tesseract reads any format
→ GPT-4 extracts vendor, amount, date, line items
→ PostgreSQL stores it — queryable by SQL instantly
→ Streamlit dashboard lets you search, filter, download

Zero infrastructure cost. Fully open-source.

Tech: Python · FastAPI · N8N · GPT-4 · PostgreSQL · dbt · Delta Lake · Streamlit · Docker

GitHub: [link]

#DataEngineering #GenAI #Python #OpenToWork
```

---

## License

MIT — use it, extend it, deploy it, own it.
