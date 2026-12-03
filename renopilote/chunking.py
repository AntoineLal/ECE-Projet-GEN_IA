"""Découpage du corpus en passages.

Chaque passage garde le chemin de titres de sa section (fiche > chapitre >
cas). Ce contexte est indispensable : « 4 000 € » n'a de sens que si l'on sait
qu'il s'agit d'une pompe à chaleur pour un ménage aux revenus modestes.

Les identifiants sont stables (`<doc_id>#<n°>`) tant que le corpus et les
paramètres de découpage ne changent pas.

    python -m renopilote.chunking
"""
from __future__ import annotations

import json

from . import config


def _split_long(lines: list[str], max_words: int, overlap: int) -> list[str]:
    """Coupe une section trop longue sur les fins de ligne, avec chevauchement."""
    chunks, cur, n = [], [], 0
    for line in lines:
        w = len(line.split())
        if cur and n + w > max_words:
            chunks.append("\n".join(cur))
            # chevauchement : on reprend les dernières lignes (~overlap mots)
            keep, k = [], 0
            for prev in reversed(cur):
                k += len(prev.split())
                if k > overlap:
                    break
                keep.insert(0, prev)
            cur, n = keep, sum(len(x.split()) for x in keep)
        cur.append(line)
        n += w
    if cur:
        chunks.append("\n".join(cur))
    return chunks


def chunk_document(doc: dict, max_words: int = config.CHUNK_MAX_WORDS,
                   overlap: int = config.CHUNK_OVERLAP_WORDS) -> list[dict]:
    passages = []
    for block in doc["blocks"]:
        section = " > ".join(p for p in block["path"] if p)
        for piece in _split_long(block["text"].splitlines(), max_words, overlap):
            if len(piece.split()) < 5:
                continue
            passages.append({
                "id": f"{doc['doc_id']}#{len(passages):03d}",
                "doc_id": doc["doc_id"], "title": doc["title"], "section": section,
                "source": doc["source"], "url": doc["url"], "date": doc["date"],
                "licence": doc["licence"], "text": piece,
            })
    return passages


def load_documents() -> list[dict]:
    docs = []
    for path in sorted(config.CORPUS_DIR.glob("*.jsonl")):
        if path.name == config.PASSAGES_FILE.name:
            continue
        with open(path, encoding="utf-8") as f:
            docs += [json.loads(line) for line in f]
    return docs


def build() -> list[dict]:
    passages = [p for d in load_documents() for p in chunk_document(d)]
    with open(config.PASSAGES_FILE, "w", encoding="utf-8") as f:
        for p in passages:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    return passages


def load_passages() -> list[dict]:
    with open(config.PASSAGES_FILE, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def passage_header(p: dict) -> str:
    """Texte indexé et montré au LLM : titre + section + contenu."""
    head = p["title"] + (f" > {p['section']}" if p["section"] else "")
    return f"{head}\n{p['text']}"


if __name__ == "__main__":
    ps = build()
    words = [len(p["text"].split()) for p in ps]
    print(f"{len(ps)} passages, {sum(words)} mots, "
          f"moyenne {sum(words) / len(ps):.0f} mots -> {config.PASSAGES_FILE}")
