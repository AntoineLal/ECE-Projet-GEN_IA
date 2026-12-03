"""Exécute un niveau sur le jeu de test et enregistre une trace JSON par essai
dans runs/<run_id>/. La notation est faite ensuite par eval.py.

Exemples :
    python run.py --level 0                       # niveau 0, 1 essai par cas
    python run.py --level 1 --mode bm25           # variante du niveau 1
    python run.py --level 2 --attempts 3 --types multi   # pass^3
    python run.py --level 1 --cases D01 D02 --mock       # test sans API

Les réponses du LLM sont en cache : relancer la même commande ne consomme
aucun appel API.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime

from renopilote import config
from renopilote.levels import run
from renopilote.llm import LLM, BudgetExceeded


def load_cases(ids: list[str] | None, types: list[str] | None) -> list[dict]:
    with open(config.TESTSET, encoding="utf-8") as f:
        cases = [json.loads(line) for line in f]
    if ids:
        cases = [c for c in cases if c["id"] in ids]
    if types:
        cases = [c for c in cases if c["type"] in types]
    return cases


def simulated_user(case: dict):
    """Utilisateur simulé : il confirme une action seulement si sa demande
    initiale la réclamait explicitement (cas avec `action`)."""
    def confirm(tool: str, args: dict) -> bool:
        return case.get("action") == tool
    return confirm


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", type=int, required=True, choices=[0, 1, 2, 3])
    ap.add_argument("--mode", default="hybrid", choices=["bm25", "dense", "hybrid"],
                    help="recherche du niveau 1")
    ap.add_argument("--attempts", type=int, default=1)
    ap.add_argument("--cases", nargs="*")
    ap.add_argument("--types", nargs="*", choices=["doc", "multi", "none", "ambiguous"])
    ap.add_argument("--mock", action="store_true", help="faux LLM, aucun appel API")
    ap.add_argument("--run-id")
    args = ap.parse_args()

    llm = LLM(mock=True if args.mock else None)
    variant = args.mode if args.level == 1 else ""
    run_id = args.run_id or (f"L{args.level}{'-' + variant if variant else ''}"
                             f"{'-mock' if llm.mock else ''}")
    out_dir = config.RUNS_DIR / run_id
    out_dir.mkdir(parents=True, exist_ok=True)

    cases = load_cases(args.cases, args.types)
    print(f"{run_id} : {len(cases)} cas x {args.attempts} essai(s), modèle "
          f"{'mock' if llm.mock else llm.model}")
    for case in cases:
        for attempt in range(args.attempts):
            path = out_dir / f"{case['id']}_a{attempt}.json"
            try:
                trace = run(args.level, case["question"], llm, attempt=attempt,
                            confirm=simulated_user(case), mode=args.mode)
            except BudgetExceeded as exc:
                print("ARRÊT :", exc)
                return
            trace.update({"case_id": case["id"], "attempt": attempt, "run_id": run_id,
                          "variant": variant, "model": "mock" if llm.mock else llm.model,
                          "date": datetime.now().isoformat(timespec="seconds")})
            path.write_text(json.dumps(trace, ensure_ascii=False, indent=1), encoding="utf-8")
            flag = ("cache" if trace["cached_calls"] == trace["llm_calls"]
                    else "mock" if llm.mock else "API")
            print(f"  {case['id']} a{attempt} [{flag}] {trace['answer'][:90]!r}")
    print(f"Appels API réels : {llm.real_calls}")


if __name__ == "__main__":
    main()
