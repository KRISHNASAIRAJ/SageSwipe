from fastapi import APIRouter, Depends, File, UploadFile, HTTPException
from app import metrics
from app.db import get_user_client
from app.deps import user_token, user_id_from_token
from app.ingestion.pdf import read_pages, classify_document, chunk_terms, statement_text
from app.rag.pinecone_store import upsert_chunks
from app.llm.groq_client import extract_statement

router = APIRouter()


@router.post("/ingest/pdfs")
async def ingest_pdfs(
    files: list[UploadFile] = File(...),
    token: str = Depends(user_token),
) -> dict:
    """Upload your own statement and T&C PDFs; raw bytes are discarded here."""
    supa = get_user_client(token)
    uid = user_id_from_token(token)
    summary = {"terms_chunks": 0, "statement_rows": 0, "documents": []}

    for f in files:
        raw = await f.read()
        try:
            pages = read_pages(raw)
            text = "\n".join(t for _, t in pages)
            doc_type = classify_document(text)
            key = (f.filename or "doc").replace(" ", "_").rsplit(".", 1)[0][:40]
            if doc_type == "terms":
                chunks = chunk_terms(pages, doc_key=key)
                n = upsert_chunks(chunks)
                summary["terms_chunks"] += n
                summary["documents"].append({"name": f.filename, "type": "terms", "chunks": n})
            else:
                period = (text[:200].lower().split("statement period") + [""])[1][:7].strip() or "unknown"
                out = extract_statement(statement_text(pages), period)
                rows = []
                for t in out.transactions:
                    rows.append({
                        "user_id": uid, "merchant": t.merchant,
                        "mcc": t.mcc or "0000", "category": "general",
                        "amount_paise": t.amount_paise, "tx_date": t.tx_date,
                        "review_required": t.confidence < 0.75,
                    })
                if rows:
                    supa.table("transactions").insert(rows).execute()
                summary["statement_rows"] += len(rows)
                summary["documents"].append(
                    {"name": f.filename, "type": "statement", "rows": len(rows),
                     "review_count": sum(r["review_required"] for r in rows)}
                )
            metrics.DOCUMENTS_INGESTED.labels(type=doc_type).inc()
        except Exception:
            metrics.PDF_PARSE_FAILURES.inc()
            raise HTTPException(status_code=422, detail=f"Could not parse {f.filename}")
        finally:
            del raw  # raw PDF never stored
    return summary


@router.post("/cards")
def create_card(payload: dict, token: str = Depends(user_token)) -> dict:
    """Register one of your cards (issuer, last4, annual_fee_paise)."""
    supa = get_user_client(token)
    uid = user_id_from_token(token)
    row = {
        "user_id": uid,
        "issuer": payload["issuer"],
        "network": payload.get("network", "Visa"),
        "last4": payload["last4"],
        "annual_fee_paise": int(payload.get("annual_fee_paise", 0)),
        "fee_waiver_paise": int(payload.get("fee_waiver_paise", 0)),
    }
    return supa.table("cards").insert(row).execute().data[0]
