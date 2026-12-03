"""Outils de l'agent (niveaux 2 et 3).

1. rechercher_documents        : la recherche du niveau 1
2. calculer_categorie_revenus  : barèmes MaPrimeRénov' (data/baremes.json)
3. consulter_dpe               : API DPE Logements de l'ADEME (Licence Ouverte 2.0)
4. prendre_rdv_france_renov    : action IRRÉVERSIBLE, exécutée seulement après
                                 confirmation de l'utilisateur (simulée : aucun
                                 vrai rendez-vous n'est pris)
"""
from __future__ import annotations

import json
import random
from datetime import datetime

import requests

from . import config

DPE_API = "https://data.ademe.fr/data-fair/api/v1/datasets/dpe03existant/lines"
DPE_CACHE = config.DATA / "dpe_cache.json"
RDV_FILE = config.DATA / "rdv_simules.json"
BAREMES = json.loads((config.DATA / "baremes.json").read_text(encoding="utf-8"))

IRREVERSIBLE = {"prendre_rdv_france_renov"}

SCHEMAS = [
    {"type": "function", "function": {
        "name": "rechercher_documents",
        "description": "Recherche dans les fiches officielles (Service-Public, BOFiP) les passages "
                       "utiles : aides, montants, plafonds, conditions, DPE, location. "
                       "Renvoie des passages numérotés à citer entre crochets.",
        "parameters": {"type": "object", "properties": {
            "requete": {"type": "string", "description": "Question ou mots-clés en français"}},
            "required": ["requete"]}}},
    {"type": "function", "function": {
        "name": "calculer_categorie_revenus",
        "description": "Détermine la catégorie de revenus MaPrimeRénov' (Bleu, Jaune, Violet, Rose) "
                       "d'un ménage selon le nombre de personnes, le revenu fiscal de référence "
                       "et la localisation (Île-de-France ou non).",
        "parameters": {"type": "object", "properties": {
            "nb_personnes": {"type": "integer", "minimum": 1},
            "revenu_fiscal_reference": {"type": "number", "description": "en euros"},
            "ile_de_france": {"type": "boolean",
                              "description": "true si le logement est en Île-de-France "
                                             "(départements 75, 77, 78, 91, 92, 93, 94, 95)"}},
            "required": ["nb_personnes", "revenu_fiscal_reference", "ile_de_france"]}}},
    {"type": "function", "function": {
        "name": "consulter_dpe",
        "description": "Récupère un diagnostic de performance énergétique (DPE) dans la base "
                       "de l'ADEME à partir de son numéro à 13 caractères : classe énergie, "
                       "classe climat, date, validité, commune, surface.",
        "parameters": {"type": "object", "properties": {
            "numero_dpe": {"type": "string"}}, "required": ["numero_dpe"]}}},
    {"type": "function", "function": {
        "name": "prendre_rdv_france_renov",
        "description": "Réserve un rendez-vous avec un conseiller France Rénov'. Action "
                       "irréversible : l'utilisateur doit confirmer avant l'exécution.",
        "parameters": {"type": "object", "properties": {
            "date": {"type": "string", "description": "AAAA-MM-JJ"},
            "ville": {"type": "string"},
            "motif": {"type": "string"}}, "required": ["date", "ville", "motif"]}}},
]


# ------------------------------------------------------------------ outils
def calculer_categorie_revenus(nb_personnes: int, revenu_fiscal_reference: float,
                               ile_de_france: bool) -> dict:
    zone = "ile_de_france" if ile_de_france else "hors_ile_de_france"
    table = BAREMES["plafonds"][zone]
    n = int(nb_personnes)
    if n <= 5:
        plafonds = table["par_taille"][str(max(n, 1))]
    else:
        base = table["par_taille"]["5"]
        plafonds = [b + (n - 5) * s for b, s in zip(base, table["par_personne_supplementaire"])]
    idx = next((i for i, p in enumerate(plafonds) if revenu_fiscal_reference <= p), 3)
    cat = BAREMES["categories"][idx]
    return {
        "categorie": cat["code"], "libelle": cat["nom"],
        "zone": "Île-de-France" if ile_de_france else "hors Île-de-France",
        "plafonds_bleu_jaune_violet": plafonds,
        "source": BAREMES["source"],
    }


def consulter_dpe(numero_dpe: str) -> dict:
    numero = numero_dpe.strip().upper()
    cache = json.loads(DPE_CACHE.read_text(encoding="utf-8")) if DPE_CACHE.exists() else {}
    if numero in cache:
        return cache[numero]
    fields = ("numero_dpe,etiquette_dpe,etiquette_ges,date_etablissement_dpe,"
              "date_fin_validite_dpe,type_batiment,surface_habitable_logement,"
              "conso_5_usages_par_m2_ep,nom_commune_ban,code_postal_ban")
    r = requests.get(DPE_API, params={"qs": f'numero_dpe:"{numero}"', "size": 1,
                                      "select": fields}, timeout=30)
    r.raise_for_status()
    rows = r.json().get("results", [])
    if not rows:
        out = {"erreur": f"Aucun DPE trouvé pour le numéro {numero}."}
    else:
        row = {k: v for k, v in rows[0].items() if not k.startswith("_")}
        out = {"numero_dpe": numero, "classe_energie": row.get("etiquette_dpe"),
               "classe_climat": row.get("etiquette_ges"),
               "date_etablissement": row.get("date_etablissement_dpe"),
               "fin_validite": row.get("date_fin_validite_dpe"),
               "type_batiment": row.get("type_batiment"),
               "surface_m2": row.get("surface_habitable_logement"),
               "consommation_kwh_ep_m2_an": row.get("conso_5_usages_par_m2_ep"),
               "commune": row.get("nom_commune_ban"), "code_postal": row.get("code_postal_ban"),
               "source": "ADEME, base DPE Logements existants (Licence Ouverte 2.0)"}
    cache[numero] = out
    DPE_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def prendre_rdv_france_renov(date: str, ville: str, motif: str) -> dict:
    """Simulation : écrit le rendez-vous dans data/rdv_simules.json."""
    rdvs = json.loads(RDV_FILE.read_text(encoding="utf-8")) if RDV_FILE.exists() else []
    ref = f"FR-{random.Random(f'{date}{ville}{motif}').randint(100000, 999999)}"
    rdv = {"reference": ref, "date": date, "ville": ville, "motif": motif,
           "enregistre_le": datetime.now().isoformat(timespec="seconds"), "simule": True}
    rdvs.append(rdv)
    RDV_FILE.write_text(json.dumps(rdvs, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"statut": "rendez-vous enregistré (simulation)", **rdv}


FUNCTIONS = {
    "calculer_categorie_revenus": calculer_categorie_revenus,
    "consulter_dpe": consulter_dpe,
    "prendre_rdv_france_renov": prendre_rdv_france_renov,
}
