"""Client LLM unique pour les quatre niveaux.

- mesure tokens, latence et coût de chaque appel ;
- met chaque réponse en cache sur disque : relancer une évaluation ne
  consomme pas de quota ;
- plafonne le nombre d'appels réels (clé partagée entre plusieurs classes) ;
- propose un faux LLM déterministe (RENOPILOTE_MOCK=1) pour tester sans API.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import time
from dataclasses import dataclass, field
from datetime import datetime

from . import config


class BudgetExceeded(RuntimeError):
    pass


@dataclass
class LLMResponse:
    content: str
    tool_calls: list[dict] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_s: float = 0.0
    cost_usd: float = 0.0
    cached: bool = False

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def _cost(prompt_tokens: int, completion_tokens: int) -> float:
    return (prompt_tokens * config.PRICE_INPUT_PER_M
            + completion_tokens * config.PRICE_OUTPUT_PER_M) / 1_000_000


class LLM:
    def __init__(self, model: str | None = None, mock: bool | None = None):
        self.model = model or config.LLM_MODEL
        self.mock = config.MOCK_LLM if mock is None else mock
        self.real_calls = 0
        self._client = None
        config.LLM_CACHE_DIR.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ API
    def chat(self, messages: list[dict], tools: list[dict] | None = None,
             attempt: int = 0) -> LLMResponse:
        """Un appel de chat. `attempt` distingue les essais (pass^3) dans le cache."""
        key = self._key(messages, tools, attempt)
        path = config.LLM_CACHE_DIR / f"{key}.json"
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            resp = LLMResponse(**data)
            resp.cached = True
            return resp

        if self.mock:
            resp = _mock_answer(messages, tools)
        else:
            resp = self._call_api(messages, tools)
        path.write_text(json.dumps(resp.to_dict(), ensure_ascii=False), encoding="utf-8")
        return resp

    # ------------------------------------------------------------ internes
    def _key(self, messages, tools, attempt) -> str:
        payload = json.dumps({
            "model": "mock" if self.mock else self.model,
            "temperature": config.LLM_TEMPERATURE,
            "max_tokens": config.LLM_MAX_OUTPUT_TOKENS,
            "messages": messages, "tools": tools, "attempt": attempt,
        }, ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]

    def _call_api(self, messages, tools) -> LLMResponse:
        if not config.OPENAI_API_KEY:
            raise RuntimeError("OPENAI_API_KEY absente : renseignez-la dans .env "
                               "(ou lancez avec RENOPILOTE_MOCK=1).")
        if self.real_calls >= config.MAX_REAL_CALLS:
            raise BudgetExceeded(f"Plafond de {config.MAX_REAL_CALLS} appels réels atteint "
                                 "(MAX_REAL_CALLS dans .env).")
        if self._client is None:
            from openai import OpenAI
            self._client = OpenAI(api_key=config.OPENAI_API_KEY)

        kwargs = {"model": self.model, "messages": messages,
                  "max_completion_tokens": config.LLM_MAX_OUTPUT_TOKENS}
        if config.LLM_TEMPERATURE is not None:
            kwargs["temperature"] = config.LLM_TEMPERATURE
        if tools:
            kwargs["tools"] = tools

        self.real_calls += 1
        t0 = time.perf_counter()
        out = self._client.chat.completions.create(**kwargs)
        latency = time.perf_counter() - t0

        msg = out.choices[0].message
        calls = [{"id": c.id, "name": c.function.name, "arguments": c.function.arguments}
                 for c in (msg.tool_calls or [])]
        pt = out.usage.prompt_tokens if out.usage else 0
        ct = out.usage.completion_tokens if out.usage else 0
        resp = LLMResponse(content=msg.content or "", tool_calls=calls,
                           prompt_tokens=pt, completion_tokens=ct,
                           latency_s=round(latency, 3), cost_usd=_cost(pt, ct))
        self._ledger(resp)
        return resp

    def _ledger(self, r: LLMResponse) -> None:
        new = not config.LLM_LEDGER.exists()
        config.LLM_LEDGER.parent.mkdir(parents=True, exist_ok=True)
        with open(config.LLM_LEDGER, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["datetime", "model", "prompt_tokens", "completion_tokens",
                            "latency_s", "cost_usd"])
            w.writerow([datetime.now().isoformat(timespec="seconds"), self.model,
                        r.prompt_tokens, r.completion_tokens, r.latency_s,
                        f"{r.cost_usd:.6f}"])


# ---------------------------------------------------------------- faux LLM
def _mock_answer(messages: list[dict], tools: list[dict] | None) -> LLMResponse:
    """Réponses déterministes qui exercent tout le pipeline sans API."""
    user = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
    used_tool = any(m["role"] == "tool" for m in messages)
    if tools and not used_tool:
        return LLMResponse(content="", tool_calls=[{
            "id": "mock-1", "name": "rechercher_documents",
            "arguments": json.dumps({"requete": user[:200]}, ensure_ascii=False)}],
            prompt_tokens=len(str(messages)) // 4, completion_tokens=20)
    context = "\n".join(str(m.get("content", "")) for m in messages)
    m = re.search(r"\[1\][^\n]*\n(.+)", context)
    if m:
        first = m.group(1).strip().split(". ")[0][:300]
        text = f"D'après les documents : {first} [1]."
    else:
        text = "Je ne sais pas : les documents fournis ne permettent pas de répondre."
    return LLMResponse(content=text, prompt_tokens=len(context) // 4,
                       completion_tokens=len(text) // 4)
