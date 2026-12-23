"""Two embeddings from one text: dense semantics + sparse exact tokens.

bge-m3 produces 1024-dimensional normalized dense vectors (matches Pinecone).
Sparse weights are a compact deterministic BM25-style token bag computed
locally - no extra model download, and it indexes MCC codes / rupee caps well.
"""
from __future__ import annotations
import math
import re
from functools import lru_cache
import numpy as np
from sentence_transformers import SentenceTransformer
from app.config import get_settings

_TOKEN = re.compile(r"[a-z0-9]+(?:[._-][a-z0-9]+)*|₹\d+", re.I)
_STOP = set("the a an and or of to in for on with is are be as by at from that this it".split())


@lru_cache(maxsize=1)
def dense_model() -> SentenceTransformer:
    return SentenceTransformer(get_settings().embed_model)


def embed_dense(texts: list[str]) -> list[list[float]]:
    """1024-d L2-normalized dense vectors (cosine index)."""
    vecs = dense_model().encode(texts, normalize_embeddings=True, batch_size=16)
    return np.asarray(vecs, dtype=np.float32).tolist()


def _terms(text: str) -> list[str]:
    return [t.lower() for t in _TOKEN.findall(text) if t.lower() not in _STOP and len(t) > 1]


def embed_sparse(texts: list[str]) -> list[dict[str, float]]:
    """BM25-like sparse weights with corpus IDF, L1-normalized per document.

    Pinecone serverless accepts dict[token -> weight] as sparse_values.
    """
    docs = [_terms(t) for t in texts]
    n = max(len(docs), 1)
    df: dict[str, int] = {}
    for d in docs:
        for tok in set(d):
            df[tok] = df.get(tok, 0) + 1
    idf = {tok: math.log(1 + (n - c + 0.5) / (c + 0.5)) for tok, c in df.items()}
    out: list[dict[str, float]] = []
    for d in docs:
        tf: dict[str, int] = {}
        for tok in d:
            tf[tok] = tf.get(tok, 0) + 1
        raw = {tok: (1 + math.log(c)) * idf[tok] for tok, c in tf.items()}
        total = sum(raw.values()) or 1.0
        out.append({tok: round(w / total, 6) for tok, w in raw.items()})
    return out