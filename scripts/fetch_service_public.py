"""Télécharge les fiches Service-Public.gouv.fr (DILA, Licence Ouverte 2.0)
et extrait le texte des fiches liées à la rénovation énergétique.

Sortie : data/corpus/service_public.jsonl, un document par ligne, avec ses
blocs de texte et le chemin de titres de chaque bloc.

    python scripts/fetch_service_public.py
"""
from __future__ import annotations

import json
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from renopilote import config  # noqa: E402

URL = "https://lecomarquage.service-public.gouv.fr/vdd/3.5/part/zip/vosdroits-latest.zip"
ZIP = config.RAW / "service_public" / "vosdroits-latest.zip"
OUT = config.CORPUS_DIR / "service_public.jsonl"

# Dossier « Aides et prêts pour l'amélioration et la rénovation énergétique »
# (N321) + fiches DPE, décence, location, urbanisme et énergie.
FICHES = [
    # Aides (dossier N321)
    "F35083", "F37827", "F37501", "F1328", "F35584", "F34421", "F35755", "F35779",
    "F37655", "F20554", "F31911", "F19905", "F38064", "F36448", "F38425", "F1616",
    "F39682", "F1613", "F38573",
    # DPE, audit, décence, location
    "F16096", "F37504", "F37110", "F2042", "F35978", "F33682", "F1351",
    # Équipements et urbanisme liés aux travaux
    "F31487", "F31488", "F36778", "F37924", "F36762", "F36798", "F32437",
    # Énergie au quotidien
    "F33667", "F14745", "F20820",
]

SKIP = {"FilDAriane", "Theme", "DossierPere", "SousThemePere", "VoirAussi",
        "PourEnSavoirPlus", "OuSAdresser", "Reference", "ServiceEnLigne",
        "QuiPeutMAider", "CommentFaireSi", "SurTitre", "Audience", "Canal",
        "Definition", "Abreviation", "InformationComplementaire", "Montant",
        "LienWeb", "ActualiteSurTheme", "Partenaire"}
CONTAINERS = {"Chapitre", "SousChapitre", "Situation", "Cas", "Attention",
              "ANoter", "ASavoir", "Rappel", "Avertissement", "Complement"}
LABELS = {"Attention": "Attention", "ANoter": "À noter", "ASavoir": "À savoir",
          "Rappel": "Rappel", "Avertissement": "Avertissement"}


def clean(text: str) -> str:
    return " ".join(text.replace("\xa0", " ").split())


def title_of(el: ET.Element) -> str:
    for tag in ("Titre", "TitreRiche"):
        t = el.find(tag)
        if t is not None:
            return clean("".join(t.itertext()))
    return ""


def table_lines(tab: ET.Element) -> list[str]:
    lines = []
    cap = tab.find("TitreRiche")
    if cap is not None:
        lines.append("Tableau : " + clean("".join(cap.itertext())))
    for row in tab.iter("Rangée"):
        cells = [clean(" ".join(c.itertext())) for c in row.findall("Cellule")]
        lines.append(" | ".join(cells))
    return lines


def walk(el: ET.Element, path: list[str], out: list[dict]) -> None:
    for child in el:
        tag = child.tag
        if tag in SKIP or tag.startswith("{"):
            continue
        if tag in ("Titre", "TitreRiche") and el.tag in CONTAINERS | {"Tableau"}:
            continue  # déjà utilisé comme titre du conteneur
        if tag in CONTAINERS:
            t = title_of(child) or LABELS.get(tag, "")
            walk(child, path + [t] if t else path, out)
        elif tag == "Introduction":
            walk(child, path + ["Introduction"], out)
        elif tag == "Tableau":
            out.append({"path": path, "text": "\n".join(table_lines(child))})
        elif tag == "Liste":
            items = [clean(" ".join(i.itertext())) for i in child.findall("Item")]
            out.append({"path": path, "text": "\n".join("- " + i for i in items if i)})
        elif tag == "Paragraphe":
            txt = clean("".join(child.itertext()))
            if txt:
                out.append({"path": path, "text": txt})
        else:
            walk(child, path, out)


def parse(xml_bytes: bytes) -> dict:
    root = ET.fromstring(xml_bytes)
    ns = {"dc": "http://purl.org/dc/elements/1.1/"}
    title = clean(root.findtext("dc:title", "", ns))
    blocks: list[dict] = []
    walk(root, [], blocks)
    # fusionne les blocs consécutifs qui ont le même chemin
    merged: list[dict] = []
    for b in blocks:
        if merged and merged[-1]["path"] == b["path"]:
            merged[-1]["text"] += "\n" + b["text"]
        else:
            merged.append(dict(b))
    return {
        "doc_id": "SP-" + root.get("ID"),
        "source": "Service-Public.gouv.fr (DILA)",
        "title": title,
        "url": root.get("spUrl"),
        "date": (root.get("dateDerniereModificationImportante")
                 or root.findtext("dc:date", "", ns).replace("modified", "").strip())[:10],
        "licence": "Licence Ouverte 2.0",
        "blocks": merged,
    }


def main() -> None:
    ZIP.parent.mkdir(parents=True, exist_ok=True)
    if not ZIP.exists():
        print("Téléchargement", URL)
        r = requests.get(URL, timeout=300)
        r.raise_for_status()
        ZIP.write_bytes(r.content)
    z = zipfile.ZipFile(ZIP)
    config.CORPUS_DIR.mkdir(parents=True, exist_ok=True)
    n_words = 0
    with open(OUT, "w", encoding="utf-8") as f:
        for fid in FICHES:
            doc = parse(z.read(f"{fid}.xml"))
            n_words += sum(len(b["text"].split()) for b in doc["blocks"])
            f.write(json.dumps(doc, ensure_ascii=False) + "\n")
            print(f"{doc['doc_id']:10} {doc['date']}  {doc['title'][:70]}")
    print(f"{len(FICHES)} fiches, {n_words} mots -> {OUT}")


if __name__ == "__main__":
    main()
