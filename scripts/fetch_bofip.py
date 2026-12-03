"""Récupère la doctrine fiscale BOFiP-Impôts (DGFiP, Licence Ouverte 2.0) sur
les taux réduits de TVA des travaux de rénovation.

Source : jeu « bofip-vigueur » de data.economie.gouv.fr (publications en vigueur).
Sortie : data/corpus/bofip.jsonl

    python scripts/fetch_bofip.py
"""
from __future__ import annotations

import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from renopilote import config  # noqa: E402

API = "https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/bofip-vigueur/records"
DOCS = [
    "BOI-TVA-LIQ-30-20-95",     # TVA 5,5 % : travaux d'amélioration de la qualité énergétique
    "BOI-TVA-LIQ-30-20-90-10",  # TVA 10 % : champ d'application (logements de plus de 2 ans)
    "BOI-TVA-LIQ-30-20-90-20",  # TVA 10 % : travaux éligibles et exclus
]
OUT = config.CORPUS_DIR / "bofip.jsonl"


class _Blocks(HTMLParser):
    """Transforme le HTML BOFiP en blocs (chemin de titres, texte)."""

    def __init__(self):
        super().__init__()
        self.path: list[str] = []
        self.blocks: list[dict] = []
        self._buf: list[str] = []
        self._tag: str | None = None
        self._level = 0

    def handle_starttag(self, tag, attrs):
        if re.fullmatch(r"h[1-6]|p|li|td|th", tag):
            self._flush()
            self._tag = tag
            if tag[0] == "h":
                self._level = int(tag[1])

    def handle_endtag(self, tag):
        if tag == self._tag:
            self._flush()

    def handle_data(self, data):
        if self._tag:
            self._buf.append(data)

    def _flush(self):
        text = " ".join("".join(self._buf).replace("\xa0", " ").split())
        self._buf = []
        tag, self._tag = self._tag, None
        if not text:
            return
        if tag and tag[0] == "h":
            self.path = self.path[: self._level - 1] + [text]
            return
        if re.fullmatch(r"\d+", text):          # numéros de paragraphe BOFiP
            return
        prefix = "- " if tag == "li" else ""
        if self.blocks and self.blocks[-1]["path"] == self.path:
            self.blocks[-1]["text"] += "\n" + prefix + text
        else:
            self.blocks.append({"path": list(self.path), "text": prefix + text})


def fetch(ident: str) -> dict:
    r = requests.get(API, params={"where": f'identifiant_juridique="{ident}"', "limit": 1},
                     timeout=60)
    r.raise_for_status()
    rec = r.json()["results"][0]
    p = _Blocks()
    p.feed(rec["contenu_html"].replace('""', '"'))
    p._flush()
    return {
        "doc_id": "BOFIP-" + ident.removeprefix("BOI-"),
        "source": "BOFiP-Impôts (DGFiP)",
        "title": rec["titre"],
        "url": rec["permalien"],
        "date": rec["debut_de_validite"],
        "licence": "Licence Ouverte 2.0",
        "blocks": p.blocks,
    }


def main() -> None:
    config.CORPUS_DIR.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        for ident in DOCS:
            doc = fetch(ident)
            words = sum(len(b["text"].split()) for b in doc["blocks"])
            print(f"{doc['doc_id']:28} {doc['date']}  {words:6} mots")
            f.write(json.dumps(doc, ensure_ascii=False) + "\n")
    print("->", OUT)


if __name__ == "__main__":
    main()
