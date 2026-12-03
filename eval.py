"""Recalcule tous les chiffres du rapport à partir des traces de runs/.

    python eval.py                      # results.csv + tableau par niveau
    python eval.py --compare L0 L1-hybrid L2 L3   # cas améliorés / dégradés
    python eval.py --errors L1-hybrid   # cas ratés, pour l'analyse d'erreurs
    python eval.py --retrieval          # Recall@k des variantes de recherche (sans LLM)

Aucune de ces commandes n'appelle l'API.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from statistics import mean

from eval import metrics
from renopilote import config

FIELDS = ["run_id", "level", "variant", "model", "date", "case_id", "type", "attempt",
          "correct", "abstained", "clarified", "recall_at_5", "n_citations",
          "citations_valid", "citation_correct", "faithfulness", "action_executed",
          "llm_calls", "cached_calls", "prompt_tokens", "completion_tokens",
          "total_tokens", "llm_latency_s", "total_latency_s", "cost_usd"]


def load_testset() -> dict[str, dict]:
    with open(config.TESTSET, encoding="utf-8") as f:
        return {c["id"]: c for c in map(json.loads, f)}


def load_passages() -> dict[str, dict]:
    with open(config.PASSAGES_FILE, encoding="utf-8") as f:
        return {p["id"]: p for p in map(json.loads, f)}


def score(case: dict, trace: dict, passages: dict) -> dict:
    shown = [passages[i] for i in trace.get("passages", []) if i in passages]
    cit = metrics.citations(case, trace, shown)
    k = config.TOP_K if trace["level"] == 1 else None   # agent : tous les passages vus
    return {
        **{f: trace.get(f) for f in ("run_id", "level", "variant", "model", "date",
                                     "attempt", "llm_calls", "cached_calls",
                                     "prompt_tokens", "completion_tokens",
                                     "llm_latency_s", "total_latency_s")},
        "case_id": case["id"], "type": case["type"],
        "correct": int(metrics.is_correct(case, trace)),
        "abstained": int(metrics.abstained(trace["answer"])),
        "clarified": int(metrics.clarified(trace["answer"])),
        "recall_at_5": metrics.recall_at_k(case, shown, k) if trace["level"] else None,
        **cit,
        "faithfulness": metrics.faithfulness(trace, shown) if trace["level"] else None,
        "action_executed": int(bool(trace.get("actions_executed"))),
        "total_tokens": trace["prompt_tokens"] + trace["completion_tokens"],
        "cost_usd": round(trace["cost_usd"], 6),
    }


def collect() -> list[dict]:
    testset, passages = load_testset(), load_passages()
    rows = []
    for run_dir in sorted(p for p in config.RUNS_DIR.glob("*") if p.is_dir()):
        for path in sorted(run_dir.glob("*.json")):
            trace = json.loads(path.read_text(encoding="utf-8"))
            if trace["case_id"] in testset:
                rows.append(score(testset[trace["case_id"]], trace, passages))
    return rows


def _avg(values) -> str:
    vals = [float(v) for v in values if v is not None]
    return f"{mean(vals):.2f}" if vals else "-"


def summary(rows: list[dict]) -> None:
    by_run = defaultdict(list)
    for r in rows:
        by_run[r["run_id"]].append(r)
    head = ("run", "n", "exact.", "doc", "multi", "abst.", "précis.", "R@5", "cit.",
            "fidél.", "pass^3", "tokens", "lat.(s)", "coût $")
    print(" | ".join(f"{h:>9}" for h in head))
    for run_id, rs in by_run.items():
        first = [r for r in rs if r["attempt"] == 0]
        by_type = lambda t: [r["correct"] for r in first if r["type"] == t]  # noqa: E731
        print(" | ".join(f"{v:>9}" for v in (
            run_id[:9], len(first), _avg(r["correct"] for r in first),
            _avg(by_type("doc")), _avg(by_type("multi")),
            _avg(by_type("none")), _avg(by_type("ambiguous")),
            _avg(r["recall_at_5"] for r in first),
            _avg(r["citation_correct"] for r in first),
            _avg(r["faithfulness"] for r in first), pass_k(rs),
            _avg(r["total_tokens"] for r in first),
            _avg(r["total_latency_s"] for r in first),
            f"{sum(r['cost_usd'] for r in rs):.4f}")))


def pass_k(rows: list[dict], k: int = 3) -> str:
    """pass^k sur les cas multi-étapes : les k essais doivent tous réussir."""
    tries = defaultdict(list)
    for r in rows:
        if r["type"] == "multi":
            tries[r["case_id"]].append(r["correct"])
    full = [v for v in tries.values() if len(v) >= k]
    return f"{mean(all(v[:k]) for v in full):.2f}" if full else "-"


def compare(rows: list[dict], runs: list[str]) -> None:
    res = {(r["run_id"], r["case_id"]): r["correct"] for r in rows if r["attempt"] == 0}
    for a, b in zip(runs, runs[1:]):
        ids = sorted({c for (run, c) in res if run == a} & {c for (run, c) in res if run == b})
        up = [c for c in ids if res[(b, c)] > res[(a, c)]]
        down = [c for c in ids if res[(b, c)] < res[(a, c)]]
        print(f"{a} -> {b} : {len(up)} améliorés {up} | {len(down)} dégradés {down} "
              f"| {len(ids) - len(up) - len(down)} inchangés")


def errors(run_id: str) -> None:
    testset = load_testset()
    for path in sorted((config.RUNS_DIR / run_id).glob("*_a0.json")):
        trace = json.loads(path.read_text(encoding="utf-8"))
        case = testset[trace["case_id"]]
        if not metrics.is_correct(case, trace):
            print(f"--- {case['id']} ({case['type']}) {case['question']}\n"
                  f"attendu : {case['expected_answer']}\nobtenu  : {trace['answer']}\n"
                  f"outils  : {[c['name'] for c in trace.get('tool_calls', [])]}\n")


def retrieval_benchmark() -> None:
    """Recall@k des variantes de recherche, sur les cas qui ont des preuves.
    Ne dépend que de la question : aucun appel LLM."""
    from renopilote.retriever import Retriever
    cases = [c for c in load_testset().values() if c["evidence"]]
    variants = [("bm25", False), ("dense", False), ("hybrid", False), ("hybrid", True)]
    rows = []
    for mode, rerank in variants:
        r = Retriever(mode, rerank=rerank)
        name = mode + ("+rerank" if rerank else "")
        found = {c["id"]: r.search(c["question"], 10) for c in cases}
        for k in (1, 3, 5, 10):
            rec = mean(metrics.recall_at_k(c, found[c["id"]], k) for c in cases)
            rows.append({"variant": name, "k": k, "recall": round(rec, 3),
                         "n_cases": len(cases)})
        print(name, " ".join(f"R@{x['k']}={x['recall']:.3f}" for x in rows[-4:]))
    with open(config.ROOT / "results_retrieval.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--compare", nargs="+")
    ap.add_argument("--errors")
    ap.add_argument("--retrieval", action="store_true")
    ap.add_argument("--include-mock", action="store_true")
    args = ap.parse_args()

    if args.retrieval:
        retrieval_benchmark()
        return
    if args.errors:
        errors(args.errors)
        return
    rows = collect()
    if not args.include_mock:
        rows = [r for r in rows if r["model"] != "mock"]
    with open(config.RESULTS_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} essais -> {config.RESULTS_CSV}\n")
    if rows:
        summary(rows)
        if args.compare:
            print()
            compare(rows, args.compare)


if __name__ == "__main__":
    main()
