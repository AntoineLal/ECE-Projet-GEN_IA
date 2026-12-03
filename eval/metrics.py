"""Métriques automatiques, écrites sans framework.

Aucune métrique n'appelle de LLM : la notation est déterministe et gratuite,
ce qui permet de recalculer tous les chiffres à volonté (eval.py).
"""
from __future__ import annotations

import re
import unicodedata

NUM_RE = re.compile(r"\d{1,3}(?:[   .]\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?")
CITE_RE = re.compile(r"\[(\d+)\]")


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFD", text.lower().replace("’", "'"))
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def numbers(text: str) -> set[float]:
    out = set()
    for m in NUM_RE.findall(text or ""):
        raw = re.sub(r"[   ]", "", m)
        if re.fullmatch(r"\d{1,3}(\.\d{3})+", raw):   # 4.000 = quatre mille
            raw = raw.replace(".", "")
        try:
            out.add(round(float(raw.replace(",", ".")), 4))
        except ValueError:
            pass
    return out


def abstained(answer: str) -> bool:
    return _fold(answer).lstrip(" *«\"").startswith("je ne sais pas")


def clarified(answer: str) -> bool:
    return _fold(answer).lstrip(" *«\"").startswith("precision")


def keywords_ok(answer: str, patterns: list[str]) -> bool:
    folded = _fold(answer)
    return all(re.search(_fold(p), folded) for p in patterns)


def is_correct(case: dict, trace: dict) -> bool:
    ans = trace.get("answer", "")
    if case["abstain"]:
        return abstained(ans)
    if case["clarify"]:
        return clarified(ans)
    if abstained(ans) or clarified(ans):
        return False
    if not set(map(float, case["must_numbers"])) <= numbers(ans):
        return False
    if not keywords_ok(ans, case["must_keywords"]):
        return False
    if case.get("action"):
        return any(a["name"] == case["action"] for a in trace.get("actions_executed", []))
    return True


def _contains(passage: dict, evidence: dict) -> bool:
    full = f"{passage['title']} > {passage['section']}\n{passage['text']}"
    return passage["doc_id"] == evidence["doc_id"] and evidence["contains"] in full


def recall_at_k(case: dict, shown: list[dict], k: int | None = None) -> float | None:
    """Part des preuves attendues présentes dans les k premiers passages."""
    if not case["evidence"]:
        return None
    top = shown if k is None else shown[:k]
    hit = sum(any(_contains(p, e) for p in top) for e in case["evidence"])
    return hit / len(case["evidence"])


def citations(case: dict, trace: dict, shown: list[dict]) -> dict:
    """valid : toutes les citations renvoient à un passage montré ;
    correct : au moins une citation pointe vers un passage qui contient la preuve."""
    cited = [int(n) for n in CITE_RE.findall(trace.get("answer", ""))]
    if not cited:
        return {"n_citations": 0, "citations_valid": None, "citation_correct": None}
    valid = all(1 <= n <= len(shown) for n in cited)
    correct = None
    if case["evidence"]:
        correct = any(1 <= n <= len(shown) and any(_contains(shown[n - 1], e)
                                                    for e in case["evidence"])
                      for n in cited)
    return {"n_citations": len(cited), "citations_valid": valid, "citation_correct": correct}


def faithfulness(trace: dict, shown: list[dict]) -> float | None:
    """Fidélité numérique : part des nombres de la réponse présents dans le
    contexte (question, passages montrés, résultats d'outils)."""
    ans_nums = numbers(re.sub(r"\[\d+\]", "", trace.get("answer", "")))
    if not ans_nums:
        return None
    context = trace["question"] + "\n" + "\n".join(p["text"] for p in shown)
    context += "\n" + " ".join(str(c.get("result", "")) for c in trace.get("tool_calls", []))
    ctx_nums = numbers(context)
    return sum(n in ctx_nums for n in ans_nums) / len(ans_nums)
