"""
extractor.py — The AI brain of the pipeline.

This file does 3 things:
  1. READ the document (PDF, image, email, or text file)
  2. SEND it to the AI with instructions
  3. PARSE the AI's JSON response and return it

Think of it like a very smart reader who:
  - Can read any kind of document
  - Always writes down exactly the same fields
  - Works in 2-3 seconds
"""

import os
import json
import time
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# STEP 1: DOCUMENT READERS
# Each function reads a different file type and returns plain text
# ─────────────────────────────────────────────────────────────────────────────

def read_pdf(file_path: str) -> str:
    """
    Read a PDF and extract all the text from every page.
    PyMuPDF (fitz) is like a very fast page scanner — it opens
    the PDF and pulls out every word on every page.
    """
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(file_path)
        pages_text = []
        for page_num, page in enumerate(doc):
            text = page.get_text()
            if text.strip():
                pages_text.append(f"[Page {page_num + 1}]\n{text}")
        doc.close()
        full_text = "\n\n".join(pages_text)
        logger.info(f"PDF read: {len(full_text)} characters from {len(doc)} pages")
        return full_text
    except Exception as e:
        logger.error(f"PDF read failed: {e}")
        raise


def read_image(file_path: str) -> str:
    """
    Read text from an image using OCR (Optical Character Recognition).
    OCR = a technique that looks at a picture and figures out what words are in it.
    It's how your phone can read a photo of a receipt.
    pytesseract is the OCR engine — it's the same technology Google uses.
    """
    try:
        import pytesseract
        from PIL import Image
        img = Image.open(file_path)
        # Convert to RGB if needed (handles PNG transparency etc.)
        if img.mode not in ('RGB', 'L'):
            img = img.convert('RGB')
        text = pytesseract.image_to_string(img, lang='eng')
        logger.info(f"Image OCR: {len(text)} characters extracted")
        return text
    except ImportError:
        logger.warning("pytesseract not installed — returning empty string for image")
        return f"[Image file: {Path(file_path).name} — install pytesseract for OCR]"
    except Exception as e:
        logger.error(f"Image read failed: {e}")
        raise


def read_text_file(file_path: str) -> str:
    """
    Read a plain text file (.txt, .eml, .csv).
    .eml files are email files — plain text with headers like
    From:, To:, Subject:, followed by the email body.
    """
    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            text = f.read()
        logger.info(f"Text file read: {len(text)} characters")
        return text
    except Exception as e:
        logger.error(f"Text file read failed: {e}")
        raise


def read_document(file_path: str) -> tuple[str, str]:
    """
    Router function — looks at the file extension and
    calls the right reader. Returns (text, file_type).
    """
    path = Path(file_path)
    ext = path.suffix.lower()

    if ext == '.pdf':
        return read_pdf(file_path), 'pdf'
    elif ext in ('.png', '.jpg', '.jpeg', '.tiff', '.bmp', '.webp'):
        return read_image(file_path), 'image'
    elif ext in ('.txt', '.eml', '.csv', '.md'):
        return read_text_file(file_path), 'email' if ext == '.eml' else 'text'
    else:
        # Try reading as text anyway
        try:
            return read_text_file(file_path), 'text'
        except Exception:
            raise ValueError(f"Unsupported file type: {ext}")


# ─────────────────────────────────────────────────────────────────────────────
# STEP 2: LLM CALLER
# Sends the document text to the AI and gets back JSON
# ─────────────────────────────────────────────────────────────────────────────

def call_llm(prompt: str, provider: str = None) -> tuple[str, str, int]:
    """
    Send a prompt to the AI and get a text response back.
    Returns (response_text, model_name, tokens_used).

    Supports OpenAI (GPT-4) and Anthropic (Claude).
    The LLM_PROVIDER environment variable controls which one we use.
    """
    provider = provider or os.getenv("LLM_PROVIDER", "openai")

    if provider == "anthropic":
        return _call_anthropic(prompt)
    else:
        return _call_openai(prompt)


def _call_openai(prompt: str) -> tuple[str, str, int]:
    """Call OpenAI's GPT-4o-mini — cheap, fast, very capable."""
    from openai import OpenAI

    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        temperature=0,          # 0 = deterministic, no creativity — we want consistent JSON
        max_tokens=2000,
        response_format={"type": "json_object"}  # forces JSON output
    )
    text = response.choices[0].message.content
    tokens = response.usage.total_tokens
    return text, "gpt-4o-mini", tokens


def _call_anthropic(prompt: str) -> tuple[str, str, int]:
    """Call Anthropic's Claude Haiku — fast and cost-effective."""
    import anthropic

    client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
    response = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=2000,
        messages=[{"role": "user", "content": prompt}]
    )
    text = response.content[0].text
    tokens = response.usage.input_tokens + response.usage.output_tokens
    return text, "claude-haiku", tokens


# ─────────────────────────────────────────────────────────────────────────────
# STEP 3: JSON PARSER
# Cleans up the AI's response and turns it into a Python dictionary
# ─────────────────────────────────────────────────────────────────────────────

def parse_json_response(raw_text: str) -> dict:
    """
    Parse the AI's response into a Python dictionary.
    Sometimes the AI adds extra text around the JSON — we strip that out.
    A Python dictionary is like a labelled box of values:
      {"vendor_name": "Acme Corp", "total_amount": 250.00}
    """
    # Remove markdown code fences if present (```json ... ```)
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        text = "\n".join(lines[1:-1]) if len(lines) > 2 else text

    # Try to find JSON object boundaries
    start = text.find("{")
    end = text.rfind("}") + 1
    if start != -1 and end > start:
        text = text[start:end]

    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        logger.error(f"JSON parse failed: {e}\nRaw text: {text[:500]}")
        # Return a safe fallback rather than crashing
        return {
            "document_type": "other",
            "vendor_name": None,
            "vendor_email": None,
            "doc_date": None,
            "due_date": None,
            "total_amount": None,
            "currency": "USD",
            "summary": "Extraction failed — JSON parse error",
            "line_items": [],
            "key_entities": [],
            "parse_error": str(e)
        }


# ─────────────────────────────────────────────────────────────────────────────
# MAIN FUNCTION: extract_document
# Orchestrates all three steps above for one file
# ─────────────────────────────────────────────────────────────────────────────

def extract_document(file_path: str) -> dict:
    """
    The main function — call this with a file path and get back
    a dictionary of everything the AI found in the document.

    Example return value:
    {
        "document_type": "invoice",
        "vendor_name": "Acme Corporation",
        "total_amount": 1250.00,
        "currency": "USD",
        "doc_date": "2024-01-15",
        "summary": "Invoice from Acme for web development services",
        ...
        "_meta": {
            "file_type": "pdf",
            "processing_ms": 1840,
            "model_used": "gpt-4o-mini",
            "tokens_used": 412
        }
    }
    """
    from extraction.prompts import EXTRACTION_PROMPT, EMAIL_PROMPT, RETRY_PROMPT

    start_time = time.time()
    logger.info(f"Starting extraction for: {file_path}")

    # ── Step 1: Read the document ──────────────────────────────────────────
    raw_text, file_type = read_document(file_path)

    # Truncate to ~4000 chars to stay within token limits
    # Most documents have their key info in the first 4000 characters
    document_text = raw_text[:4000]

    # ── Step 2: Choose the right prompt ───────────────────────────────────
    if file_type == 'email' or raw_text.startswith('From:'):
        prompt = EMAIL_PROMPT.format(document_text=document_text)
    else:
        prompt = EXTRACTION_PROMPT.format(document_text=document_text)

    # ── Step 3: Call the AI ────────────────────────────────────────────────
    raw_response, model_used, tokens_used = call_llm(prompt)

    # ── Step 4: Parse the JSON ─────────────────────────────────────────────
    extracted = parse_json_response(raw_response)

    # ── Step 5: Retry if extraction failed ────────────────────────────────
    if extracted.get("parse_error") or extracted.get("summary", "").startswith("Extraction failed"):
        logger.warning("First extraction failed, retrying...")
        retry_prompt = RETRY_PROMPT.format(document_text=document_text)
        raw_response2, model_used, tokens_used2 = call_llm(retry_prompt)
        extracted = parse_json_response(raw_response2)
        tokens_used += tokens_used2

    # ── Step 6: Add metadata ───────────────────────────────────────────────
    processing_ms = int((time.time() - start_time) * 1000)
    extracted["_meta"] = {
        "file_path":     file_path,
        "file_type":     file_type,
        "processing_ms": processing_ms,
        "model_used":    model_used,
        "tokens_used":   tokens_used,
        "char_count":    len(raw_text)
    }

    logger.info(
        f"Extraction complete in {processing_ms}ms | "
        f"model={model_used} | tokens={tokens_used} | "
        f"type={extracted.get('document_type')}"
    )
    return extracted
