"""Local, dependency-light semantic retrieval.

Uses a stateless sparse hashing embedding over character n-grams (works for English and
Arabic without language models) so vectors can be persisted and compared across
investigations without refitting. An LLM/embedding-API provider can replace `embed()`.
"""
from __future__ import annotations

import numpy as np
from scipy import sparse
from sklearn.feature_extraction.text import HashingVectorizer, TfidfVectorizer

from .text import normalize_arabic

N_FEATURES = 2**20
_hv = HashingVectorizer(
    analyzer="char_wb", ngram_range=(3, 5), n_features=N_FEATURES, alternate_sign=False, norm="l2",
    preprocessor=lambda s: normalize_arabic(s.lower()),
)


def embed(texts: list[str]) -> sparse.csr_matrix:
    return _hv.transform(texts)


def to_blob(vec: sparse.csr_matrix) -> bytes:
    v = vec.tocsr()
    idx = v.indices.astype(np.int32)
    val = v.data.astype(np.float32)
    return np.int32(len(idx)).tobytes() + idx.tobytes() + val.tobytes()


def from_blobs(blobs: list[bytes]) -> sparse.csr_matrix:
    rows, cols, vals = [], [], []
    for r, b in enumerate(blobs):
        n = int(np.frombuffer(b[:4], dtype=np.int32)[0])
        idx = np.frombuffer(b[4 : 4 + 4 * n], dtype=np.int32)
        val = np.frombuffer(b[4 + 4 * n : 4 + 8 * n], dtype=np.float32)
        rows.extend([r] * n)
        cols.extend(idx.tolist())
        vals.extend(val.tolist())
    return sparse.csr_matrix((vals, (rows, cols)), shape=(len(blobs), N_FEATURES), dtype=np.float32)


def dense_projection(vec: sparse.csr_matrix, dims: int = 64) -> list[float]:
    """Fold the sparse hash embedding into a unit vector pgvector can index."""
    v = vec.tocsr()
    acc = np.zeros(dims, dtype=np.float64)
    for i, x in zip(v.indices.tolist(), v.data.tolist()):
        acc[int(i) % dims] += float(x)
    nrm = float(np.linalg.norm(acc))
    if nrm:
        acc /= nrm
    return [float(f"{x:.6f}") for x in acc]


def dense_literal(values: list[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in values) + "]"


def chunk_text(text: str, size: int = 700, overlap: int = 120) -> list[str]:
    text = text or ""
    if len(text) <= size:
        return [text] if text.strip() else []
    out, i = [], 0
    while i < len(text):
        out.append(text[i : i + size])
        i += size - overlap
    return out


def pairwise_similarity(texts: list[str]) -> np.ndarray:
    """Word+char TF-IDF cosine similarity for small in-memory sets (claims clustering)."""
    if len(texts) < 2:
        return np.ones((len(texts), len(texts)))
    pre = [normalize_arabic(t.lower()) for t in texts]
    w = TfidfVectorizer(analyzer="word", ngram_range=(1, 2), min_df=1, sublinear_tf=True).fit_transform(pre)
    c = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1, sublinear_tf=True).fit_transform(pre)
    return np.asarray(0.5 * (w @ w.T).toarray() + 0.5 * (c @ c.T).toarray())
