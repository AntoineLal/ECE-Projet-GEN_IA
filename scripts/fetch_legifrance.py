"""Récupère quelques textes de Légifrance (DILA, Licence Ouverte 2.0) via
l'API officielle sur PISTE.

Prérequis : un compte gratuit sur https://piste.gouv.fr, une application
abonnée à l'API « Légifrance », et dans .env :
    PISTE_CLIENT_ID=...
    PISTE_CLIENT_SECRET=...

Sortie : data/corpus/legifrance.jsonl

    python scripts/fetch_legifrance.py
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from renopilote import config  # noqa: E402

TOKEN_URL = "https://oauth.piste.gouv.fr/api/oauth/token"
API = "https://api.piste.gouv.fr/dila/legifrance/lf-engine-app"
OUT = config.CORPUS_DIR / "legifrance.jsonl"
CCH = "Code de la construction et de l'habitation"

# Textes réglementaires (version consolidée en vigueur)
TEXTS = [
    ("JORFTEXT000041400291", "Décret n° 2020-26 relatif à la prime de transition énergétique"),
    ("JORFTEXT000041400376", "Arrêté du 14 janvier 2020 relatif à la prime de transition énergétique"),
]
# Recherches de textes dont l'identifiant n'est pas connu à l'avance
SEARCH_TEXTS = [
    ("2026-822", "Décret n° 2026-822 du 25 août 2026"),
]
# Articles de code (DPE, classes énergétiques, interdiction de location)
ARTICLES = [
    (CCH, "L126-26"), (CCH, "L126-28-1"), (CCH, "L126-33"),
    (CCH, "L173-1-1"), (CCH, "L173-2"),
]


class Legifrance:
    def __init__(self):
        cid = os.getenv("PISTE_CLIENT_ID")
        secret = os.getenv("PISTE_CLIENT_SECRET")
        if not cid or not secret:
            sys.exit("PISTE_CLIENT_ID / PISTE_CLIENT_SECRET manquants dans .env "
                     "(compte gratuit sur https://piste.gouv.fr).")
        r = requests.post(TOKEN_URL, data={"grant_type": "client_credentials",
                                           "client_id": cid, "client_secret": secret,
                                           "scope": "openid"}, timeout=30)
        r.raise_for_status()
        self.headers = {"Authorization": f"Bearer {r.json()['access_token']}",
                        "Content-Type": "application/json", "Accept": "application/json"}

    def post(self, endpoint: str, payload: dict) -> dict:
        r = requests.post(f"{API}{endpoint}", headers=self.headers, json=payload, timeout=60)
        if r.status_code >= 400:
            raise RuntimeError(f"{endpoint} -> {r.status_code} {r.text[:300]}")
        time.sleep(0.3)   # reste sous les quotas PISTE
        return r.json()

    # ---- textes complets ----------------------------------------------
    def law_decree(self, text_id: str) -> dict:
        today = int(datetime.now().timestamp() * 1000)
        return self.post("/consult/lawDecree", {"textId": text_id, "date": today})

    def search_text(self, number: str) -> str | None:
        res = self.post("/search", {"fond": "LODA_DATE", "recherche": {
            "champs": [{"typeChamp": "NUM", "operateur": "ET", "criteres": [
                {"typeRecherche": "EXACTE", "valeur": number, "operateur": "ET"}]}],
            "pageNumber": 1, "pageSize": 1, "operateur": "ET", "sort": "PERTINENCE",
            "typePagination": "DEFAUT"}})
        hits = res.get("results") or []
        return hits[0]["titles"][0]["cid"] if hits else None

    # ---- articles de code ----------------------------------------------
    def code_article(self, code: str, num: str) -> dict | None:
        today = int(datetime.now().timestamp() * 1000)
        res = self.post("/search", {"fond": "CODE_DATE", "recherche": {
            "champs": [{"typeChamp": "NUM_ARTICLE", "operateur": "ET", "criteres": [
                {"typeRecherche": "EXACTE", "valeur": num, "operateur": "ET"}]}],
            "filtres": [{"facette": "NOM_CODE", "valeurs": [code]},
                        {"facette": "DATE_VERSION", "singleDate": today}],
            "pageNumber": 1, "pageSize": 1, "operateur": "ET", "sort": "PERTINENCE",
            "typePagination": "ARTICLE"}})
        hits = res.get("results") or []
        if not hits:
            return None
        art_id = hits[0]["sections"][0]["extracts"][0]["id"]
        return self.post("/consult/getArticle", {"id": art_id})["article"]


def html_to_text(html: str) -> str:
    text = re.sub(r"<br\s*/?>|</p>|</li>", "\n", html or "")
    text = re.sub(r"<[^>]+>", " ", text)
    lines = [" ".join(line.replace("\xa0", " ").split()) for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def text_blocks(node: dict, path: list[str], out: list[dict]) -> None:
    """Parcourt sections et articles d'un texte consolidé."""
    for art in node.get("articles") or []:
        if art.get("etat") not in (None, "VIGUEUR"):
            continue
        body = html_to_text(art.get("content", ""))
        if body:
            out.append({"path": path + [f"Article {art.get('num') or ''}".strip()],
                        "text": body})
    for sec in node.get("sections") or []:
        if sec.get("etat") not in (None, "VIGUEUR"):
            continue
        text_blocks(sec, path + [sec.get("title", "")], out)


def main() -> None:
    lf = Legifrance()
    docs = []
    for text_id, label in TEXTS + [(None, s) for s in SEARCH_TEXTS]:
        if text_id is None:
            number, label = label
            text_id = lf.search_text(number)
            if not text_id:
                print("introuvable :", label)
                continue
        data = lf.law_decree(text_id)
        blocks: list[dict] = []
        text_blocks(data, [], blocks)
        docs.append({"doc_id": "LF-" + text_id, "source": "Légifrance (DILA)",
                     "title": data.get("title") or label,
                     "url": f"https://www.legifrance.gouv.fr/loda/id/{text_id}",
                     "date": datetime.now().strftime("%Y-%m-%d"),
                     "licence": "Licence Ouverte 2.0", "blocks": blocks})
    for code, num in ARTICLES:
        art = lf.code_article(code, num)
        if not art:
            print("introuvable :", code, num)
            continue
        docs.append({"doc_id": f"LF-CCH-{num}", "source": "Légifrance (DILA)",
                     "title": f"{code}, article {num}",
                     "url": f"https://www.legifrance.gouv.fr/codes/article_lc/{art['id']}",
                     "date": datetime.now().strftime("%Y-%m-%d"),
                     "licence": "Licence Ouverte 2.0",
                     "blocks": [{"path": [], "text": html_to_text(art.get("texteHtml")
                                                                   or art.get("texte", ""))}]})
    config.CORPUS_DIR.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        for d in docs:
            words = sum(len(b["text"].split()) for b in d["blocks"])
            print(f"{d['doc_id']:28} {words:6} mots  {d['title'][:60]}")
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    print("->", OUT)


if __name__ == "__main__":
    main()
