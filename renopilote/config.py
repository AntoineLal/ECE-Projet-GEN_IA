"""Configuration centrale de RénoPilote.

Tout ce qui doit rester identique d'un niveau à l'autre (modèle, prompt, k,
graines) est défini ici, pour respecter la règle « un changement à la fois ».
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

# --- Chemins -----------------------------------------------------------------
DATA = ROOT / "data"
RAW = DATA / "raw"
CORPUS_DIR = DATA / "corpus"
PASSAGES_FILE = CORPUS_DIR / "passages.jsonl"
INDEX_DIR = DATA / "index"
CACHE_DIR = ROOT / ".cache"
LLM_CACHE_DIR = CACHE_DIR / "llm"
LLM_LEDGER = CACHE_DIR / "llm_ledger.csv"
TESTSET = ROOT / "eval" / "testset.jsonl"
RUNS_DIR = ROOT / "runs"
RESULTS_CSV = ROOT / "results.csv"
PROMPTS_DIR = ROOT / "prompts"

# --- LLM (identique pour tous les niveaux) -----------------------------------
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "gpt-6-luna")
# Certains modèles refusent `temperature` : laisser vide pour ne pas l'envoyer.
_t = os.getenv("LLM_TEMPERATURE", "0").strip()
LLM_TEMPERATURE: float | None = float(_t) if _t else None
LLM_MAX_OUTPUT_TOKENS = int(os.getenv("LLM_MAX_OUTPUT_TOKENS", "700"))
# Prix en dollars par million de tokens (à renseigner après vérification).
PRICE_INPUT_PER_M = float(os.getenv("PRICE_INPUT_PER_M", "0") or 0)
PRICE_OUTPUT_PER_M = float(os.getenv("PRICE_OUTPUT_PER_M", "0") or 0)
# Garde-fou : la clé est partagée par trois classes, on plafonne les appels
# réels (hors cache) par exécution.
MAX_REAL_CALLS = int(os.getenv("MAX_REAL_CALLS", "60"))
# Mode hors ligne : un faux LLM déterministe, pour tester sans consommer.
MOCK_LLM = os.getenv("RENOPILOTE_MOCK", "0") == "1"

# --- Recherche ---------------------------------------------------------------
EMBED_MODEL = os.getenv("EMBED_MODEL", "intfloat/multilingual-e5-small")
RERANK_MODEL = os.getenv("RERANK_MODEL", "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1")
TOP_K = 5            # passages donnés au LLM (niveaux 1 à 3)
CANDIDATES_K = 20    # candidats avant reranking (niveau 3)
RRF_K = 60           # constante de la fusion RRF
CHUNK_MAX_WORDS = 220
CHUNK_OVERLAP_WORDS = 40

# --- Protocole ---------------------------------------------------------------
SEEDS = [11, 22, 33]       # pass^3 : 3 essais par cas multi-étapes
AGENT_MAX_STEPS = 6
