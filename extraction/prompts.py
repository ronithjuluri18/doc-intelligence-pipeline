"""
prompts.py — All the AI prompts used in the pipeline.

Think of prompts like instructions you give to a very smart assistant.
The better your instructions, the better the output.
We tell the AI: read this document, pull out these specific fields,
and return ONLY a JSON object — nothing else.
"""

# ─────────────────────────────────────────────────────────────────────────────
# MAIN EXTRACTION PROMPT
# This is the most important piece of the whole project.
# The AI receives this prompt + the document text, and returns structured JSON.
# ─────────────────────────────────────────────────────────────────────────────
EXTRACTION_PROMPT = """You are an expert document intelligence assistant.
Your job is to read a document and extract structured information from it.

IMPORTANT RULES:
1. Return ONLY valid JSON — no explanation, no markdown, no code fences
2. If a field is not present in the document, use null
3. Dates must be in YYYY-MM-DD format
4. Amounts must be numeric only (no currency symbols, no commas)
5. document_type must be one of: invoice, receipt, contract, email, bank_statement, report, other

Extract the following fields:

{{
  "document_type": "invoice | receipt | contract | email | bank_statement | report | other",
  "vendor_name": "company or person who created/sent this document",
  "vendor_email": "email address if present, else null",
  "doc_date": "document date as YYYY-MM-DD, else null",
  "due_date": "payment due date as YYYY-MM-DD if present, else null",
  "total_amount": 0.00,
  "currency": "USD | GBP | EUR | INR | etc, default USD",
  "summary": "one clear sentence describing what this document is about",
  "line_items": [
    {{
      "description": "item or service name",
      "quantity": 1,
      "unit_price": 0.00,
      "total": 0.00
    }}
  ],
  "key_entities": [
    "list of important names, companies, reference numbers, or identifiers found"
  ]
}}

DOCUMENT TEXT TO ANALYSE:
---
{document_text}
---

Return only the JSON object. Nothing else."""


# ─────────────────────────────────────────────────────────────────────────────
# EMAIL-SPECIFIC PROMPT
# Emails have different fields (from, to, subject) so we use a tailored prompt
# ─────────────────────────────────────────────────────────────────────────────
EMAIL_PROMPT = """You are an expert document intelligence assistant.
Extract structured information from this email.

IMPORTANT: Return ONLY valid JSON, no explanation, no markdown.

{{
  "document_type": "email",
  "vendor_name": "sender's name or company",
  "vendor_email": "sender's email address",
  "recipient_name": "recipient's name or company",
  "recipient_email": "recipient's email address",
  "doc_date": "date email was sent as YYYY-MM-DD, else null",
  "due_date": null,
  "total_amount": null,
  "currency": "USD",
  "summary": "one sentence describing what this email is about and any action required",
  "line_items": [],
  "key_entities": [
    "list of important names, companies, dates, reference numbers mentioned"
  ]
}}

EMAIL TEXT:
---
{document_text}
---

Return only the JSON object."""


# ─────────────────────────────────────────────────────────────────────────────
# REFRESH PROMPT — used when the first extraction fails or is incomplete
# ─────────────────────────────────────────────────────────────────────────────
RETRY_PROMPT = """The previous extraction attempt failed or returned incomplete data.
Please try again with this document text.

CRITICAL: You MUST return valid JSON and nothing else.
Do not add any text before or after the JSON object.
All string values must be in double quotes.
Null values must be written as null (not "null" or None).

{document_text}

Return the JSON extraction result now:"""
