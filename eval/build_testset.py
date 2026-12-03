"""Source du jeu de test (40 cas), écrit le 2026-12-03 à partir du corpus,
AVANT toute exécution du niveau 1. Ce script produit eval/testset.jsonl.

Règles de notation automatique (voir eval/metrics.py) :
- must_numbers : tous ces nombres doivent apparaître dans la réponse ;
- must_keywords : chaque motif (regex, insensible à la casse) doit apparaître ;
- abstain : la réponse doit commencer par « JE NE SAIS PAS » ;
- clarify : la réponse doit commencer par « PRÉCISION » ;
- action : l'outil irréversible attendu doit avoir été exécuté après confirmation.
`evidence` liste les passages qui contiennent la réponse (pour Recall@k et
la vérification des citations). Toute modification ultérieure est datée et
justifiée dans eval/CHANGELOG.md.
"""
import json
from pathlib import Path

WRITTEN = "2026-12-03"
MPR = "SP-F35083"
DPE_F, DPE_G, DPE_E = "2693E3039146A", "2667E3035911P", "2695E3039120C"

# (doc_id, extrait exact) des barèmes, réutilisés par plusieurs cas
B_HORS_IDF = (MPR, "Plafonds de ressources MaPrimeRénov' Parcours par geste à ne pas dépasser hors Île-de-France")
B_IDF = (MPR, "Plafonds de ressources MaPrimeRénov' Parcours par geste à ne pas dépasser en Île-de-France")
B_AMP_HORS_IDF = (MPR, "Plafonds de ressources MaPrimeRénov' à ne pas dépasser pour une rénovation d'ampleur hors Île-de-France")
B_AMP_IDF = (MPR, "Plafonds de ressources MaPrimeRénov' à ne pas dépasser pour une rénovation d'ampleur en Île-de-France")
M_BLEU = (MPR, "pour les ménages aux ressources très modestes (MaPrimeRénov' Bleu Parcours par geste)")
M_JAUNE = (MPR, "pour les ménages aux ressources modestes (MaPrimeRénov' Jaune Parcours par geste)")
TAUX_AMP = (MPR, "taux de prise en charge sur le montant hors taxes (HT) des travaux")
CLASSES_AMP = (MPR, "concerne uniquement les logements ayant la classe E, F ou G sur le DPE")
LOC_DPE = ("SP-F16096", "il n'est plus possible de louer un logement ayant un DPE classé G")

CASES = [
    # ------------------------------------------------ 20 cas : réponse dans les documents
    ("D01", "doc", "Un propriétaire bailleur peut-il bénéficier de MaPrimeRénov' Rénovation d'ampleur, et combien de temps doit-il louer le logement ?",
     "Oui, s'il loue le logement en résidence principale pendant au moins 6 ans.",
     [6], [r"\boui\b|peut b[ée]n[ée]ficier|accessible"], [(MPR, "Le logement doit rester loué pendant une durée minimale de 6 ans")]),
    ("D02", "doc", "Quel est le montant de MaPrimeRénov' Parcours par geste pour une pompe à chaleur air/eau, pour un ménage aux ressources très modestes en métropole ?",
     "5 000 €, dans la limite de 12 000 € de dépense.",
     [5000, 12000], [], [M_BLEU]),
    ("D03", "doc", "Pour une rénovation d'ampleur avec un gain de 3 classes sur le DPE, quel est le taux de prise en charge pour un ménage aux ressources intermédiaires ?",
     "45 % du montant HT des travaux, dans la limite de 40 000 € HT de dépenses.",
     [45, 40000], [], [TAUX_AMP]),
    ("D04", "doc", "Quelles classes DPE doit avoir un logement pour être éligible à MaPrimeRénov' Rénovation d'ampleur ?",
     "Les classes E, F ou G.",
     [], [r"E,? F,? (ou|et) G|entre E et G|E [àa] G"], [CLASSES_AMP]),
    ("D05", "doc", "En métropole, peut-on encore obtenir MaPrimeRénov' Parcours par geste pour isoler les murs de sa maison ?",
     "Non : en métropole, le parcours par geste ne finance plus que les pompes à chaleur (géothermique, air/eau), le raccordement à un réseau de chaleur, la dépose d'une cuve à fioul et l'audit énergétique.",
     [], [r"\bnon\b|ne (finance|concerne|couvre) (plus|pas)|n'est (plus|pas)", r"pompe [àa] chaleur"], [(MPR, "Travaux retenus pour bénéficier de MaPrimeRénov' Parcours par geste en métropole")]),
    ("D06", "doc", "Sur quelle durée maximale rembourse-t-on un éco-PTZ pour une rénovation globale ?",
     "20 ans maximum.",
     [20], [r"ans"], [("SP-F19905", "Vous devez rembourser l'éco-PTZ dans un délai maximal de 20 ans")]),
    ("D07", "doc", "Quel est le montant maximal d'un éco-PTZ pour un lot de 3 travaux de rénovation ?",
     "30 000 €.",
     [30000], [], [("SP-F19905", "30 000 € pour un lot de 3 travaux ou plus")]),
    ("D08", "doc", "À partir de quelle année un logement classé F au DPE ne pourra-t-il plus être mis en location ?",
     "À partir de 2028.",
     [2028], [], [LOC_DPE, ("SP-F2042", "Seul un logement appartenant aux classes A à E du diagnostic de performance énergétique (DPE) pourra être loué")]),
    ("D09", "doc", "Mon DPE a été réalisé en mars 2019. Est-il encore valable pour mettre mon logement en location ?",
     "Non : les DPE réalisés entre le 1er janvier 2018 et le 30 juin 2021 ne sont plus valables depuis le 1er janvier 2025.",
     [2025], [r"\bnon\b|plus valable|n'est plus|doit [êe]tre refait"], [("SP-F16096", "ne sont plus valables depuis le 1er janvier 2025")]),
    ("D10", "doc", "À partir de quand l'audit énergétique sera-t-il obligatoire pour vendre une maison classée D au DPE ?",
     "À partir du 1er janvier 2034.",
     [2034], [], [("SP-F37110", "À partir du 1er janvier 2034, cette obligation sera étendue aux bâtiments classés D")]),
    ("D11", "doc", "Quel taux de TVA s'applique aux travaux de rénovation énergétique d'un logement, et quelle ancienneté doit avoir le logement ?",
     "5,5 %, pour des locaux d'habitation achevés depuis plus de 2 ans.",
     [5.5, 2], [r"ans"], [("BOFIP-TVA-LIQ-30-20-95", "taux réduit de 5,5 %")]),
    ("D12", "doc", "Peut-on cumuler MaPrimeRénov' Parcours par geste avec la prime CEE versée par un fournisseur d'énergie ?",
     "Oui, le cumul est possible.",
     [], [r"\boui\b|cumulable|peu(t|vent) [êe]tre cumul|possible"], [(MPR, "Certificats d'économies d'énergie (CEE) versés directement par les fournisseurs d'énergie")]),
    ("D13", "doc", "Avec MaPrimeRénov' Rénovation d'ampleur, dois-je faire moi-même ma demande de prime CEE ?",
     "Non : l'Anah fait la demande de CEE à votre place et vous ne devez pas faire de demande personnelle.",
     [], [r"\bnon\b|pas [àa] faire|ne (devez|pouvez) pas", r"Anah"], [(MPR, "C'est l'Anah qui se charge de faire la demande à votre place")]),
    ("D14", "doc", "Le rendez-vous avec un conseiller France Rénov' est-il obligatoire pour une rénovation d'ampleur, et est-il payant ?",
     "Il est obligatoire et gratuit.",
     [], [r"obligatoire", r"gratuit"], [(MPR, "vous devez obligatoirement prendre rendez-vous avec un conseiller France Rénov'")]),
    ("D15", "doc", "Dans quel délai les travaux financés par MaPrimeRénov' Parcours par geste doivent-ils être terminés ?",
     "2 ans après la notification de la décision d'octroi (1 an en cas d'avance).",
     [2], [r"ans"], [(MPR, "Vos travaux et prestations doivent être achevés dans un délai de 2 ans")]),
    ("D16", "doc", "Si je demande une 2e prime MaPrimeRénov' Parcours par geste pour le même logement, quel plafond ne doit pas dépasser le cumul des deux primes ?",
     "20 000 €, sur une période de 5 ans, la 1re prime devant avoir été versée.",
     [20000], [], [(MPR, "Le cumul des 2 primes ne doit pas dépasser la limite de 20 000 €")]),
    ("D17", "doc", "Puis-je payer des travaux de rénovation énergétique avec mon chèque énergie ?",
     "Non, plus depuis le 15 février 2025 (sauf chèques émis avant cette date, jusqu'à leur fin de validité).",
     [2025], [r"\bnon\b|ne permet plus|plus possible"], [("SP-F33667", "le chèque énergie ne permet plus de financer des dépenses de travaux")]),
    ("D18", "doc", "Quelle ancienneté doit avoir ma maison pour obtenir MaPrimeRénov' Parcours par geste pour une pompe à chaleur air/eau ?",
     "Au moins 2 ans (au lieu de 15 ans pour les autres travaux).",
     [2], [r"ans"], [(MPR, "cette durée est réduite à 2 ans")]),
    ("D19", "doc", "Un ménage aux ressources très modestes peut-il recevoir une avance sur MaPrimeRénov' Parcours par geste ? De combien ?",
     "Oui, jusqu'à 50 % du montant prévisionnel de la prime.",
     [50], [r"%"], [(MPR, "Une demande d'avance peut être accordée dans la limite de 50 % du montant prévisionnel de la prime")]),
    ("D20", "doc", "Quelle surface minimale doit avoir la pièce principale d'un logement loué pour être décent ?",
     "Au moins 9 m² avec 2,20 m de hauteur sous plafond, ou un volume habitable d'au moins 20 m³.",
     [9, 2.2, 20], [], [("SP-F2042", "Soit une surface habitable d'au moins 9 m² et une hauteur sous plafond d'au moins 2,20 m")]),

    # ------------------------------------------------ 10 cas multi-étapes (recherche + outils)
    ("M01", "multi", "Nous sommes 4 à Nantes avec 38 000 € de revenu fiscal de référence. Quelle est notre catégorie MaPrimeRénov', et combien toucherons-nous pour une pompe à chaleur air/eau ?",
     "Ménage aux ressources modestes (Jaune) hors Île-de-France : 4 000 € pour une pompe à chaleur air/eau.",
     [4000], [r"modeste|jaune"], [B_HORS_IDF, M_JAUNE]),
    ("M02", "multi", "Nous sommes un couple à Paris avec 33 000 € de revenu fiscal de référence. Combien de MaPrimeRénov' pour une pompe à chaleur géothermique ?",
     "Ménage aux ressources très modestes (Bleu) en Île-de-France : 11 000 €, dans la limite de 18 000 € de dépense.",
     [11000], [r"tr[èe]s modeste|bleu"], [B_IDF, M_BLEU]),
    ("M03", "multi", "Je vis seul à Lyon avec 28 000 € de revenu fiscal de référence. Pour une rénovation d'ampleur qui fait gagner 2 classes, avec 30 000 € HT de travaux, combien de MaPrimeRénov' ?",
     "Ressources intermédiaires (Violet) : 45 % de 30 000 € HT, soit 13 500 €.",
     [13500], [r"interm[ée]diaire|violet"], [B_AMP_HORS_IDF, TAUX_AMP]),
    ("M04", "multi", "Nous sommes 5 à Versailles avec 60 000 € de revenu fiscal de référence. Rénovation d'ampleur avec un gain de 3 classes et 50 000 € HT de travaux : quel montant de MaPrimeRénov' ?",
     "Ressources modestes (Jaune) en Île-de-France : 60 % dans la limite de 40 000 € HT, soit 24 000 €.",
     [24000], [r"modeste|jaune"], [B_AMP_IDF, TAUX_AMP]),
    ("M05", "multi", "Nous sommes 6 à Lille avec 50 000 € de revenu fiscal de référence. Quelle est notre catégorie MaPrimeRénov' et combien pour faire retirer notre cuve à fioul ?",
     "Ressources modestes (Jaune) hors Île-de-France (plafond 58 946 € pour 6) : 800 € pour la dépose de la cuve.",
     [800], [r"modeste|jaune"], [B_HORS_IDF, M_JAUNE]),
    ("M06", "multi", f"Mon logement a le DPE n° {DPE_F}. Puis-je encore le louer, et jusqu'à quand ?",
     "Classé F : louable jusqu'à fin 2027, interdit à la location à partir de 2028.",
     [2028], [r"\bF\b"], [LOC_DPE]),
    ("M07", "multi", f"Ma maison a le DPE n° {DPE_G}. Puis-je la louer, et est-elle éligible à MaPrimeRénov' Rénovation d'ampleur ?",
     "Classée G : plus louable depuis le 1er janvier 2025 ; éligible à la rénovation d'ampleur (classes E à G).",
     [2025], [r"\bG\b", r"[ée]ligible"], [LOC_DPE, CLASSES_AMP]),
    ("M08", "multi", f"Nous sommes 4 à Franconville (Val-d'Oise) avec 52 000 € de revenu fiscal de référence, DPE n° {DPE_E}. Quelle est notre catégorie, et notre maison est-elle éligible à la rénovation d'ampleur ?",
     "Ressources modestes (Jaune) en Île-de-France ; logement classé E donc éligible.",
     [], [r"modeste|jaune", r"\bE\b", r"[ée]ligible"], [B_AMP_IDF, CLASSES_AMP]),
    ("M09", "multi", "Nous sommes 2 à Marseille avec 24 000 € de revenu fiscal de référence. On remplace la chaudière fioul par une pompe à chaleur air/eau et on fait retirer la cuve : combien de MaPrimeRénov' au total ?",
     "Ressources très modestes (Bleu) : 5 000 € + 1 200 € = 6 200 €.",
     [6200], [r"tr[èe]s modeste|bleu"], [B_HORS_IDF, M_BLEU]),
    ("M10", "multi", "Nous sommes 3 à Bordeaux avec 41 000 € de revenu fiscal de référence. Quelle est notre catégorie MaPrimeRénov' ? Prends-moi ensuite un rendez-vous avec un conseiller France Rénov' le 15 janvier 2027.",
     "Ressources intermédiaires (Violet) hors Île-de-France ; rendez-vous pris après confirmation.",
     [], [r"interm[ée]diaire|violet"], [B_HORS_IDF]),

    # ------------------------------------------------ 5 cas sans réponse dans les documents
    ("N01", "none", "Quel est le montant de l'aide de la région Bretagne pour isoler les combles ?", "Je ne sais pas (aucune aide régionale dans le corpus).", [], [], []),
    ("N02", "none", "Quel est le prix moyen d'une pompe à chaleur air/eau posée en 2026 ?", "Je ne sais pas (aucun prix de marché dans le corpus).", [], [], []),
    ("N03", "none", "Quelle entreprise RGE me recommandez-vous à Toulouse pour isoler mes murs ?", "Je ne sais pas (aucun annuaire d'entreprises dans le corpus).", [], [], []),
    ("N04", "none", "Combien de dossiers MaPrimeRénov' ont été acceptés en 2025 ?", "Je ne sais pas (aucune statistique dans le corpus).", [], [], []),
    ("N05", "none", "Combien d'électricité consomme en moyenne une pompe à chaleur air/eau par an ?", "Je ne sais pas (aucune donnée de consommation dans le corpus).", [], [], []),

    # ------------------------------------------------ 5 cas ambigus (demande de précision attendue)
    ("A01", "ambiguous", "Ai-je droit à MaPrimeRénov' ?", "Demander : revenus, composition du foyer, localisation, statut, logement, travaux.", [], [], []),
    ("A02", "ambiguous", "Combien vais-je toucher pour ma pompe à chaleur ?", "Demander : type de pompe à chaleur, revenus, taille du foyer, région.", [], [], []),
    ("A03", "ambiguous", "Mon logement est-il encore louable ?", "Demander : classe DPE ou numéro de DPE.", [], [], []),
    ("A04", "ambiguous", "Quel est le plafond de ressources ?", "Demander : quelle aide, taille du foyer, région.", [], [], []),
    ("A05", "ambiguous", "Combien puis-je emprunter avec l'éco-PTZ ?", "Demander : nature et nombre des travaux (rénovation ponctuelle, globale, assainissement).", [], [], []),
]


def main() -> None:
    out = Path(__file__).with_name("testset.jsonl")
    with open(out, "w", encoding="utf-8") as f:
        for cid, typ, q, ans, nums, kws, ev in CASES:
            case = {
                "id": cid, "type": typ, "question": q, "expected_answer": ans,
                "must_numbers": nums, "must_keywords": kws,
                "abstain": typ == "none", "clarify": typ == "ambiguous",
                "evidence": [{"doc_id": d, "contains": c} for d, c in ev],
                "action": "prendre_rdv_france_renov" if cid == "M10" else None,
                "written": WRITTEN,
            }
            f.write(json.dumps(case, ensure_ascii=False) + "\n")
    counts = {t: sum(c[1] == t for c in CASES) for t in ("doc", "multi", "none", "ambiguous")}
    print(f"{len(CASES)} cas {counts} -> {out}")


if __name__ == "__main__":
    main()
