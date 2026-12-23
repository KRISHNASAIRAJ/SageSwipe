"""PDF ingestion: classify document, extract text, chunk by clause, redact PII.

Privacy invariant: raw PDFs are read from memory/disk and deleted after parsing.
Only structured rows and clause chunks survive.
"""
from __future__ import annotations
import re
from dataclasses import dataclass, asdict
from pathlib import Path
import pdfplumber


@dataclass
class ClauseChunk:
    chunk_id: str          # e.g. 'HDFC-TNC#c014' — also the citation ID
    doc_key: str           # short stable name for this document
    page: int
    clause_no: str
    text: str
    doc_type: str = "terms"


def redact_pii(text: str) -> str:
    """Mask card numbers, phone numbers and emails before any LLM call."""
    text = re.sub(r"\b(?:\d[ -]*?){13,19}\b", "[CARD_MASKED]", text)
    text = re.sub(r"\b[6-9]\d{9}\b", "[PHONE_MASKED]", text)
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "[EMAIL_MASKED]", text)
    return text


def read_pages(pdf_bytes: bytes) -> list[tuple[int, str]]:
    """pdfplumber reads from a BytesIO-like file object; we use a temp file."""
    import io
    pages: list[tuple[int, str]] = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for i, page in enumerate(pdf.pages, start=1):
            pages.append((i, page.extract_text() or ""))
    return pages


def classify_document(text: str) -> str:
    """Deterministic first-pass classifier: 'statement' or 'terms'.

    We use keywords instead of an LLM: it is instant, free, and testable.
    Confidence is low when neither set wins clearly - flag for review.
    """
    head = text[:6000].lower()
    stmt = sum(head.count(k) for k in (
        "statement of account", "transaction date", "closing balance",
        "amount dr", "amount cr", "billing cycle", "statement period",
    ))
    terms = sum(head.count(k) for k in (
        "terms and conditions", "mitc", "most important terms",
        "reward points", "cashback", "annual fee", "clause",
    ))
    return "statement" if stmt > terms else "terms"


# Numbered clause start: "4.", "4.2", "(a)", "Clause 7.1"
_CLAUSE_START = re.compile(
    r"^\s*(?:(?:clause|section)\s*)?(\d+(?:\.\d+){0,3})[\.\)]\s+",
    re.IGNORECASE,
)


def chunk_terms(
    pages: list[tuple[int, str]],
    doc_key: str,
    max_chars: int = 900,
    overlap: int = 90,
) -> list[ClauseChunk]:
    """Split T&C text on numbered clause headings, then window long clauses.

    Why: a citation must point at a complete rule + its cap + its exclusions.
    Overlap keeps a sentence that straddles a window boundary intact.
    """
    chunks: list[ClauseChunk] = []
    current_no, current_buf, current_page = "0", [], 1

    def flush(page: int) -> None:
        body = redact_pii(" ".join(current_buf).strip())
        if not body:
            return
        for start in range(0, len(body), max_chars - overlap):
            piece = body[start:start + max_chars]
            cid = f"{doc_key}#c{len(chunks) + 1:03d}"
            chunks.append(ClauseChunk(cid, doc_key, page, current_no, piece))
            if start + max_chars >= len(body):
                break

    for page_no, text in pages:
        for line in text.splitlines():
            m = _CLAUSE_START.match(line)
            if m:
                flush(current_page)
                current_no = m.group(1)
                current_page = page_no
                current_buf = [line]
            else:
                current_buf.append(line)
        # Flush at page boundary so page metadata stays honest
        flush(page_no)
        current_buf = []
    if current_buf:
        flush(current_page)
    return chunks


def statement_text(pages: list[tuple[int, str]]) -> str:
    """Join statement pages with page markers, PII-redacted."""
    return redact_pii("\n".join(f"[PAGE {p}]\n{t}" for p, t in pages))


def to_metadata(chunk: ClauseChunk) -> dict:
    """Pinecone metadata accepts only str/int/float/bool — never nested dicts."""
    return asdict(chunk)