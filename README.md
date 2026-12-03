# RénoPilote

Assistant pour les particuliers qui préparent une **rénovation énergétique** : aides (MaPrimeRénov', éco-PTZ, CEE, TVA réduite), catégories de revenus, DPE et location des passoires thermiques.

Projet d'IA générative (ECE ING5 DATA&IA), parcours Texte. Équipe : Antoine Lallement et Ranya Stitou.

## Les quatre niveaux

| Niveau | Ce qui change | Code |
|---|---|---|
| 0 · LLM seul | référence : même LLM, même prompt système, sans documents ni outils | `renopilote/levels.py` (`level0`) |
| 1 · RAG | recherche hybride BM25 + embeddings E5, fusion RRF, 5 passages numérotés, citations `[n]`, droit de répondre « JE NE SAIS PAS » | `bm25.py`, `retriever.py`, `level1` |
| 2 · Agent | boucle d'agent avec 4 outils : recherche, catégorie de revenus, DPE (API ADEME), RDV France Rénov' simulé **avec confirmation** | `levels.agent`, `tools.py` |
| 3 · Extension | niveau 2 + **reranking** par cross-encoder local (20 candidats → 5), seul changement | `retriever.Reranker` |

**Composants écrits sans framework** : BM25 (`renopilote/bm25.py`), fusion RRF (`retriever.rrf`), boucle d'agent (`levels.agent`), métriques (`eval/metrics.py`).

## Installation (Python 3.13, CPU uniquement)

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env    # puis renseigner OPENAI_API_KEY (et PISTE_* pour Légifrance)
```

Aucun GPU n'est nécessaire. Les modèles locaux (embeddings `intfloat/multilingual-e5-small`, reranker `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`) sont téléchargés au premier lancement, environ 1 Go au total.

## Tout relancer

```powershell
# 1. Corpus (déjà versionné dans data/corpus/, à relancer seulement pour le mettre à jour)
.venv\Scripts\python scripts\fetch_service_public.py
.venv\Scripts\python scripts\fetch_bofip.py
.venv\Scripts\python scripts\fetch_legifrance.py     # nécessite un compte PISTE
.venv\Scripts\python -m renopilote.chunking

# 2. Jeu de test (40 cas, figé avant le niveau 1 ; voir eval/CHANGELOG.md)
.venv\Scripts\python eval\build_testset.py

# 3. Exécution des niveaux (traces dans runs/)
.venv\Scripts\python run.py --level 0
.venv\Scripts\python run.py --level 1
.venv\Scripts\python run.py --level 2
.venv\Scripts\python run.py --level 3
.venv\Scripts\python run.py --level 2 --attempts 3 --types multi   # pass^3
.venv\Scripts\python run.py --level 3 --attempts 3 --types multi

# 4. Recalcul de tous les chiffres (sans appel API)
.venv\Scripts\python eval.py --compare L0 L1-hybrid L2 L3
.venv\Scripts\python eval.py --retrieval          # Recall@k des variantes de recherche
.venv\Scripts\python eval.py --errors L1-hybrid   # analyse d'erreurs

# Démo
.venv\Scripts\streamlit run app.py
```

Ajouter `--mock` à `run.py` remplace le LLM par un faux modèle déterministe, pour tester la chaîne sans consommer d'API.

## Économie du quota API

La clé est partagée entre plusieurs classes :
- chaque réponse du LLM est **mise en cache** (`.cache/llm/`) : relancer une évaluation ne coûte rien ;
- `MAX_REAL_CALLS` (dans `.env`) plafonne le nombre d'appels réels par exécution ;
- toute la recherche (BM25, embeddings, reranking) tourne **en local** ;
- la notation est **automatique et déterministe** (nombres et motifs attendus, marqueurs `JE NE SAIS PAS` / `PRÉCISION`), sans LLM juge ;
- chaque appel réel est journalisé dans `.cache/llm_ledger.csv` (tokens, latence, coût).

## Métriques (`eval/metrics.py`)

| Mesure | Niveaux | Définition |
|---|---|---|
| Exactitude | 0–3 | nombres et motifs attendus présents ; abstention ou demande de précision pour les cas concernés ; action exécutée pour M10 |
| Recall@5 | 1–3 | part des passages de preuve retrouvés |
| Citations correctes | 1–3 | au moins une citation `[n]` pointe vers un passage de preuve |
| Fidélité | 1–3 | part des nombres de la réponse présents dans le contexte fourni |
| Abstention correcte | 0–3 | cas sans réponse : la réponse commence par « JE NE SAIS PAS » |
| pass^3 | 2–3 | les 3 essais d'un cas multi-étapes réussissent |
| Tokens, latence, coût | 0–3 | par demande, depuis les traces |

`results.csv` contient une ligne par essai, `results_retrieval.csv` le Recall@k des variantes de recherche.

## Données et licences

| Source | Usage | Licence |
|---|---|---|
| Service-Public.gouv.fr (DILA) : 36 fiches logement et rénovation | corpus RAG | Licence Ouverte 2.0 |
| BOFiP-Impôts (DGFiP) : TVA 5,5 % et 10 % sur travaux | corpus RAG | Licence Ouverte 2.0 |
| Légifrance (DILA), via l'API PISTE | corpus RAG | Licence Ouverte 2.0 |
| ADEME, base DPE Logements existants | outil `consulter_dpe` | Licence Ouverte 2.0 |

Chaque passage garde sa source, son URL et sa date de mise à jour. Aucune donnée personnelle n'est utilisée. Les rendez-vous de l'outil RDV sont simulés.

## Arborescence

```
renopilote/   config, client LLM (cache, coût), BM25, recherche, outils, niveaux
scripts/      téléchargement du corpus
data/         corpus (jsonl), barèmes, cache des DPE consultés
eval/         jeu de test, métriques, journal des modifications
prompts/      prompt système commun aux 4 niveaux
runs/         traces JSON de chaque essai
run.py        exécution d'un niveau     eval.py   recalcul des chiffres
app.py        démo Streamlit
```
