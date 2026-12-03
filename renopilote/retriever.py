"""Recherche de passages : BM25, dense (embeddings locaux), hybride RRF,
et reranking par cross-encoder (niveau 3).

Tout tourne en local sur CPU : aucune recherche ne consomme de quota API.
"""
from __future__ import annotations

import hashlib
import json
from functools import lru_cache

import numpy as np

from . import config
from .bm25 import BM25
from .chunking import load_passages, passage_header


def rrf(rankings: list[list[int]], k: int = config.RRF_K) -> list[tuple[int, float]]:
    """Reciprocal Rank Fusion, écrite sans framework : Σ 1 / (k + rang)."""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, idx in enumerate(ranking, start=1):
            scores[idx] = scores.get(idx, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda x: x[1], reverse=True)


class Dense:
    """Embeddings multilingues locaux (E5), mis en cache sur disque."""

    def __init__(self, texts: list[str], model_name: str = config.EMBED_MODEL):
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(model_name, device="cpu")
        self.e5 = "e5" in model_name.lower()
        digest = hashlib.sha1(("\n".join(texts) + model_name).encode()).hexdigest()[:12]
        cache = config.INDEX_DIR / f"emb_{digest}.npy"
        if cache.exists():
            self.emb = np.load(cache)
        else:
            config.INDEX_DIR.mkdir(parents=True, exist_ok=True)
            docs = [("passage: " + t) if self.e5 else t for t in texts]
            self.emb = self.model.encode(docs, batch_size=32, normalize_embeddings=True,
                                         show_progress_bar=True)
            np.save(cache, self.emb)

    def search(self, query: str, k: int) -> list[tuple[int, float]]:
        q = self.model.encode(["query: " + query if self.e5 else query],
                              normalize_embeddings=True)[0]
        s = self.emb @ q
        top = np.argsort(-s)[:k]
        return [(int(i), float(s[i])) for i in top]


class Reranker:
    """Cross-encoder local : relit chaque paire (question, passage)."""

    def __init__(self, model_name: str = config.RERANK_MODEL):
        from sentence_transformers import CrossEncoder
        self.model = CrossEncoder(model_name, device="cpu", max_length=512)

    def rerank(self, query: str, texts: list[str]) -> list[float]:
        return [float(s) for s in self.model.predict([(query, t) for t in texts])]


class Retriever:
    """mode ∈ {"bm25", "dense", "hybrid"} ; rerank=True ajoute le niveau 3."""

    def __init__(self, mode: str = "hybrid", rerank: bool = False):
        self.passages = load_passages()
        self.texts = [passage_header(p) for p in self.passages]
        self.mode, self.use_rerank = mode, rerank
        self.bm25 = BM25(self.texts) if mode in ("bm25", "hybrid") else None
        self.dense = Dense(self.texts) if mode in ("dense", "hybrid") else None
        self.reranker = Reranker() if rerank else None

    def search(self, query: str, k: int = config.TOP_K) -> list[dict]:
        pool = config.CANDIDATES_K if self.use_rerank else k
        if self.mode == "bm25":
            ranked = self.bm25.search(query, pool)
        elif self.mode == "dense":
            ranked = self.dense.search(query, pool)
        else:
            depth = max(pool, 30)
            fused = rrf([[i for i, _ in self.bm25.search(query, depth)],
                         [i for i, _ in self.dense.search(query, depth)]])
            ranked = fused[:pool]
        if self.reranker and ranked:
            idx = [i for i, _ in ranked]
            scores = self.reranker.rerank(query, [self.texts[i] for i in idx])
            ranked = sorted(zip(idx, scores), key=lambda x: x[1], reverse=True)
        return [dict(self.passages[i], score=round(s, 4)) for i, s in ranked[:k]]


@lru_cache(maxsize=4)
def get_retriever(mode: str = "hybrid", rerank: bool = False) -> Retriever:
    return Retriever(mode, rerank)


def format_passages(passages: list[dict]) -> str:
    """Passages numérotés [1]..[k] tels qu'ils sont montrés au LLM."""
    out = []
    for n, p in enumerate(passages, start=1):
        head = p["title"] + (f" > {p['section']}" if p["section"] else "")
        out.append(f"[{n}] {head} ({p['source']}, mis à jour le {p['date']})\n{p['text']}")
    return "\n\n".join(out)


if __name__ == "__main__":
    import sys
    r = get_retriever(sys.argv[1] if len(sys.argv) > 1 else "hybrid")
    q = " ".join(sys.argv[2:]) or "plafond de ressources MaPrimeRénov' Île-de-France"
    print(json.dumps([{k: p[k] for k in ("id", "score", "section")} for p in r.search(q)],
                     ensure_ascii=False, indent=1))
