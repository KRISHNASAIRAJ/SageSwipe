"""Cross-encoder reranker.

Bi-encoder (bge-m3) embeds question and clause SEPARATELY - fast, approximate.
Cross-encoder (bge-reranker-base) reads (question, clause) TOGETHER - slow, precise.
Classic two-stage retrieval: cheap recall, expensive precision.
"""
from functools import lru_cache
from sentence_transformers import CrossEncoder
from app import metrics
from app.config import get_settings
from app.rag.pinecone_store import Hit


@lru_cache(maxsize=1)
def reranker() -> CrossEncoder:
    return CrossEncoder(get_settings().rerank_model, max_length=512)


def rerank(query: str, hits: list[Hit], top_n: int = 8) -> list[Hit]:
    if not hits:
        return []
    pairs = [[query, h.text] for h in hits]
    scores = reranker().predict(pairs)
    ranked = sorted(zip(hits, scores), key=lambda x: float(x[1]), reverse=True)
    best = [Hit(**{**h.__dict__, "score": float(sc)}) for h, sc in ranked[:top_n]]
    if best:
        metrics.RERANK_TOP1_SCORE.set(best[0].score)
    return best