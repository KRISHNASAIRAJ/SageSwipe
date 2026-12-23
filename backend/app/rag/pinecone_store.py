"""Pinecone hybrid store: dense + sparse upsert, two-way retrieval, RRF fusion.

Why two queries + RRF instead of trusting one native ranking:
it works on every Pinecone tier and makes the fusion formula visible/testable.
"""
from __future__ import annotations
from dataclasses import dataclass
from pinecone import Pinecone, ServerlessSpec
from app.config import get_settings
from app.ingestion.pdf import ClauseChunk, to_metadata
from app.rag.embeddings import embed_dense, embed_sparse


@dataclass
class Hit:
    chunk_id: str
    text: str
    clause_no: str
    page: int
    score: float = 0.0
    doc_key: str = ""


def get_index():
    s = get_settings()
    pc = Pinecone(api_key=s.pinecone_api_key)
    existing = [i.name for i in pc.list_indexes()]
    if s.pinecone_index not in existing:
        pc.create_index(
            name=s.pinecone_index,
            dimension=1024,           # bge-m3 output size
            metric="cosine",
            spec=ServerlessSpec(cloud="aws", region="us-east-1"),
        )
    return pc.Index(s.pinecone_index)


def upsert_chunks(chunks: list[ClauseChunk], namespace: str = "terms", batch: int = 64) -> int:
    """Upsert chunk text with dense AND sparse vectors in batches."""
    if not chunks:
        return 0
    index = get_index()
    dense = embed_dense([c.text for c in chunks])
    sparse = embed_sparse([c.text for c in chunks])
    for i in range(0, len(chunks), batch):
        vectors = [
            {
                "id": c.chunk_id,
                "values": d,
                "sparse_values": sp,
                "metadata": to_metadata(c),
            }
            for c, d, sp in zip(chunks[i:i + batch], dense[i:i + batch], sparse[i:i + batch])
        ]
        try:
            index.upsert(vectors=vectors, namespace=namespace)
        except Exception:
            # Fallback for indexes without sparse enabled: dense-only still works
            index.upsert(
                vectors=[{k: v for k, v in vec.items() if k != "sparse_values"} for vec in vectors],
                namespace=namespace,
            )
    return len(chunks)


def _to_hit(m: dict, score: float) -> Hit:
    md = m.get("metadata") or {}
    return Hit(
        chunk_id=m.get("id", ""),
        text=md.get("text", ""),
        clause_no=str(md.get("clause_no", "")),
        page=int(md.get("page", 0) or 0),
        score=float(score),
        doc_key=str(md.get("doc_key", "")),
    )


def rrf_fuse(
    dense_hits: list[Hit], sparse_hits: list[Hit], k: int = 60
) -> list[Hit]:
    """Reciprocal Rank Fusion: combine two rankings without score calibration.

    Score(h) = sum over lists of 1 / (k + rank_in_that_list).
    Why: cosine scores and BM25 weights live on different scales; ranks do not.
    """
    scores: dict[str, float] = {}
    by_id: dict[str, Hit] = {}
    for ranking in (dense_hits, sparse_hits):
        for rank, h in enumerate(ranking, start=1):
            scores[h.chunk_id] = scores.get(h.chunk_id, 0.0) + 1.0 / (k + rank)
            by_id.setdefault(h.chunk_id, h)
    ordered = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    return [Hit(**{**by_id[cid].__dict__, "score": sc}) for cid, sc in ordered]


def hybrid_search(
    query: str, top_k: int = 50, namespace: str = "terms"
) -> list[Hit]:
    index = get_index()
    qd = embed_dense([query])[0]
    qs = embed_sparse([query])[0]
    d = index.query(vector=qd, top_k=top_k, include_metadata=True, namespace=namespace)
    try:
        s = index.query(sparse_vector=qs, top_k=top_k, include_metadata=True, namespace=namespace)
        sparse_hits = [_to_hit(m, m.get("score", 0.0)) for m in s.get("matches", [])]
    except Exception:
        sparse_hits = []
    dense_hits = [_to_hit(m, m.get("score", 0.0)) for m in d.get("matches", [])]
    return rrf_fuse(dense_hits, sparse_hits)[:top_k]