# Journal du jeu de test

Le jeu de test (`eval/testset.jsonl`, généré par `eval/build_testset.py`) a été
écrit le **2026-12-03**, à partir du corpus seul, **avant toute exécution du
niveau 1**. Toute modification ultérieure est datée et justifiée ici.

| Date | Changement | Justification |
|---|---|---|
| 2026-12-03 | Création : 40 cas (20 dans les documents, 10 multi-étapes, 5 sans réponse, 5 ambigus) | — |
| 2026-12-03 | M10 : nom de l'action attendue corrigé en `prendre_rdv_france_renov` | Faute de frappe détectée par un test avec un faux LLM, avant tout appel au vrai modèle |
