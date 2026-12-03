"""Les quatre niveaux de RénoPilote, avec le même LLM et le même prompt système.

Niveau 0 : LLM seul (référence)
Niveau 1 : RAG hybride (BM25 + dense, fusion RRF), passages numérotés, citations
Niveau 2 : agent outillé (4 outils), boucle écrite sans framework
Niveau 3 : niveau 2 + reranking cross-encoder (seul changement)

Chaque appel renvoie une trace complète, utilisée par eval.py.
"""
from __future__ import annotations

import json
import time
from typing import Callable

from . import config, tools
from .llm import LLM
from .retriever import format_passages, get_retriever

SYSTEM_PROMPT = (config.PROMPTS_DIR / "system.txt").read_text(encoding="utf-8").strip()

Confirm = Callable[[str, dict], bool]


def _new_trace(level: int, question: str) -> dict:
    return {"level": level, "question": question, "answer": "", "passages": [],
            "tool_calls": [], "actions_executed": [], "llm_calls": 0,
            "prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0,
            "llm_latency_s": 0.0, "cached_calls": 0, "total_latency_s": 0.0}


def _account(trace: dict, resp) -> None:
    trace["llm_calls"] += 1
    trace["prompt_tokens"] += resp.prompt_tokens
    trace["completion_tokens"] += resp.completion_tokens
    trace["cost_usd"] += resp.cost_usd
    trace["llm_latency_s"] += resp.latency_s
    trace["cached_calls"] += int(resp.cached)


# ------------------------------------------------------------- niveau 0
def level0(question: str, llm: LLM, attempt: int = 0) -> dict:
    t0 = time.perf_counter()
    trace = _new_trace(0, question)
    resp = llm.chat([{"role": "system", "content": SYSTEM_PROMPT},
                     {"role": "user", "content": question}], attempt=attempt)
    _account(trace, resp)
    trace["answer"] = resp.content
    trace["total_latency_s"] = round(time.perf_counter() - t0, 3)
    return trace


# ------------------------------------------------------------- niveau 1
def level1(question: str, llm: LLM, attempt: int = 0, mode: str = "hybrid",
           k: int = config.TOP_K) -> dict:
    t0 = time.perf_counter()
    trace = _new_trace(1, question)
    passages = get_retriever(mode).search(question, k)
    trace["passages"] = [p["id"] for p in passages]
    user = f"Passages :\n\n{format_passages(passages)}\n\nQuestion : {question}"
    resp = llm.chat([{"role": "system", "content": SYSTEM_PROMPT},
                     {"role": "user", "content": user}], attempt=attempt)
    _account(trace, resp)
    trace["answer"] = resp.content
    trace["retrieval_mode"] = mode
    trace["total_latency_s"] = round(time.perf_counter() - t0, 3)
    return trace


# ------------------------------------------------------- niveaux 2 et 3
def agent(question: str, llm: LLM, attempt: int = 0, rerank: bool = False,
          confirm: Confirm | None = None, history: list[dict] | None = None) -> dict:
    """Boucle d'agent écrite sans framework (function calling OpenAI).

    `confirm(nom_outil, arguments)` est appelé avant toute action irréversible ;
    sans réponse positive, l'action n'est pas exécutée.
    """
    t0 = time.perf_counter()
    trace = _new_trace(3 if rerank else 2, question)
    retriever = get_retriever("hybrid", rerank=rerank)
    shown: list[dict] = []          # passages numérotés globalement [1..n]
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, *(history or []),
                {"role": "user", "content": question}]

    for _ in range(config.AGENT_MAX_STEPS):
        resp = llm.chat(messages, tools=tools.SCHEMAS, attempt=attempt)
        _account(trace, resp)
        if not resp.tool_calls:
            trace["answer"] = resp.content
            break
        messages.append({"role": "assistant", "content": resp.content or None,
                         "tool_calls": [{"id": c["id"], "type": "function",
                                         "function": {"name": c["name"],
                                                      "arguments": c["arguments"]}}
                                        for c in resp.tool_calls]})
        for call in resp.tool_calls:
            result = _run_tool(call, retriever, shown, confirm, trace)
            messages.append({"role": "tool", "tool_call_id": call["id"],
                             "content": result})
    else:
        trace["answer"] = ("JE NE SAIS PAS : nombre maximal d'étapes atteint "
                           "sans réponse finale.")

    trace["passages"] = [p["id"] for p in shown]
    trace["total_latency_s"] = round(time.perf_counter() - t0, 3)
    return trace


def _run_tool(call: dict, retriever, shown: list[dict], confirm: Confirm | None,
              trace: dict) -> str:
    name = call["name"]
    try:
        args = json.loads(call["arguments"] or "{}")
    except json.JSONDecodeError:
        return json.dumps({"erreur": "arguments JSON invalides"}, ensure_ascii=False)
    record = {"name": name, "arguments": args}
    trace["tool_calls"].append(record)

    if name == "rechercher_documents":
        found = retriever.search(args.get("requete", trace["question"]), config.TOP_K)
        start = len(shown)
        new = [p for p in found if p["id"] not in {s["id"] for s in shown}]
        shown.extend(new)
        # renumérote pour que les numéros restent uniques dans la conversation
        lines = []
        for offset, p in enumerate(new, start=start + 1):
            head = p["title"] + (f" > {p['section']}" if p["section"] else "")
            lines.append(f"[{offset}] {head} ({p['source']}, {p['date']})\n{p['text']}")
        record["passages"] = [p["id"] for p in new]
        return "\n\n".join(lines) or "Aucun nouveau passage pertinent."

    if name not in tools.FUNCTIONS:
        return json.dumps({"erreur": f"outil inconnu : {name}"}, ensure_ascii=False)

    if name in tools.IRREVERSIBLE:
        ok = bool(confirm and confirm(name, args))
        record["confirmation"] = ok
        if not ok:
            return json.dumps({"statut": "annulé : l'utilisateur n'a pas confirmé"},
                              ensure_ascii=False)
    try:
        result = tools.FUNCTIONS[name](**args)
    except Exception as exc:  # l'erreur est renvoyée au LLM, qui peut corriger
        result = {"erreur": f"{type(exc).__name__}: {exc}"}
    if name in tools.IRREVERSIBLE and "erreur" not in result:
        trace["actions_executed"].append({"name": name, "arguments": args})
    record["result"] = result
    return json.dumps(result, ensure_ascii=False)


def run(level: int, question: str, llm: LLM, attempt: int = 0,
        confirm: Confirm | None = None, mode: str = "hybrid") -> dict:
    if level == 0:
        return level0(question, llm, attempt)
    if level == 1:
        return level1(question, llm, attempt, mode=mode)
    return agent(question, llm, attempt, rerank=(level == 3), confirm=confirm)
