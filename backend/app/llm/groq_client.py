"""Groq client: structured extraction and citation-grounded answers.

GOLDEN RULE: this module returns text and Pydantic models, never money.
JSON mode (response_format=json_object) + Pydantic validation means a malformed
LLM reply raises an exception instead of silently corrupting the database.
"""
from __future__ import annotations
import json
import re
from typing import TypeVar
from groq import Groq
from pydantic import BaseModel, ValidationError
from app import metrics
from app.config import get_settings
from app.models.schemas import CitedAnswer, StatementExtraction
from app.rag.pinecone_store import Hit

T = TypeVar("T", bound=BaseModel)


def client() -> Groq:
    s = get_settings()
    if not s.groq_api_key:
        raise RuntimeError("GROQ_API_KEY missing from .env")
    return Groq(api_key=s.groq_api_key)


def structured_json(system: str, user: str, schema: type[T], retries: int = 2) -> T:
    """Call Groq in JSON mode and validate the reply against a Pydantic schema."""
    s = get_settings()
    last_err: Exception | None = None
    for _ in range(retries + 1):
        resp = client().chat.completions.create(
            model=s.groq_model,
            temperature=0,
            response_format={"type": "json_object"},
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        )
        raw = resp.choices[0].message.content or "{}"
        try:
            return schema.model_validate_json(raw)
        except (ValidationError, json.JSONDecodeError) as e:
            last_err = e
    raise RuntimeError(f"Groq failed to produce valid {schema.__name__}: {last_err}")


def extract_statement(text: str, period: str) -> StatementExtraction:
    """Turn raw statement text into validated transaction rows."""
    system = (
        "You extract credit card transactions from a statement. "
        "Return ONLY JSON matching: {\"period\": str, \"transactions\": ["
        "{\"merchant\": str, \"mcc\": str, \"amount_paise\": int, "
        "\"tx_date\": str, \"confidence\": float, \"raw_line\": str}]}. "
        "amount_paise is rupees * 100 as an INTEGER. mcc is a 4-digit string, "
        "'0000' if unknown. Confidence is 0.0-1.0. Never invent rows."
    )
    out = structured_json(system, f"Statement period {period}:\n{text[:24000]}", StatementExtraction)
    if out.transactions:
        avg = sum(t.confidence for t in out.transactions) / len(out.transactions)
        metrics.EXTRACTION_CONFIDENCE.set(avg)
    return out


_CITE = re.compile(r"\[([A-Za-z0-9_#.\-]+)\]")
_SENT = re.compile(r"(?<=[.!?])\s+")


def validate_citations(answer: str, valid_ids: set[str]) -> tuple[str, int]:
    """Citation contract enforcement.

    Split into sentences; keep a sentence ONLY if it cites a retrieved chunk ID.
    Returns (cleaned_answer, dropped_sentence_count).
    """
    kept: list[str] = []
    dropped = 0
    for sentence in _SENT.split(answer.strip()):
        if not sentence.strip():
            continue
        cited = set(_CITE.findall(sentence))
        if cited & valid_ids:
            kept.append(sentence.strip())
        else:
            dropped += 1
    return " ".join(kept), dropped


def cited_answer(question: str, hits: list[Hit]) -> CitedAnswer:
    """Answer a T&C question with mandatory, validated clause citations."""
    if not hits:
        return CitedAnswer(answer="No relevant clause found.", clause_ids=[], confidence=0.0, grounded=False)

    valid_ids = {h.chunk_id for h in hits}
    packed = "\n\n".join(
        f"[{h.chunk_id}] (page {h.page}, clause {h.clause_no})\n{h.text[:1400]}"
        for h in hits
    )
    system = (
        "You are a strict card-terms assistant. Answer ONLY from the numbered clauses below. "
        "Every factual sentence MUST end with its clause ID in square brackets, e.g. [CARD-TNC#c012]. "
        "If the clauses do not answer the question, reply exactly: "
        "'Not covered in the provided clauses.' Do not use outside knowledge. "
        "Do not calculate rewards or rupee amounts."
    )
    user = f"Clauses:\n{packed}\n\nQuestion: {question}\n\nJSON: {{\"answer\": str, \"clause_ids\": [str], \"confidence\": float}}"

    out = structured_json(system, user, CitedAnswer)
    clean, dropped = validate_citations(out.answer, valid_ids)
    metrics.CITATION_INVALID.inc(dropped)
    used = sorted(set(_CITE.findall(clean)) & valid_ids)
    grounded = bool(used) and len(dropped) <= 1
    if not grounded:
        clean = "Not covered in the provided clauses."
    return CitedAnswer(answer=clean, clause_ids=used, confidence=out.confidence, grounded=grounded)