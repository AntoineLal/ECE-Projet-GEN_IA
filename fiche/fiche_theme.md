# Fiche de thème : RénoPilote

**Équipe** : Antoine Lallement & Ranya Stitou (ING5 DATA&IA, alternance)
**Parcours** : Texte (LLM → RAG → agent → extension)

**Thème et utilisateur visé.** RénoPilote est un assistant pour **les particuliers (propriétaires occupants ou bailleurs) qui préparent une rénovation énergétique**. Il couvre les aides (MaPrimeRénov', éco-PTZ, CEE, TVA réduite), les catégories de revenus, le DPE et les interdictions de location des passoires thermiques. Ces règles et barèmes changent chaque année, et un LLM seul les donne souvent faux ou périmés. C'est exactement ce que le RAG doit corriger.

**Données** (toutes en Licence Ouverte 2.0, source et date citées). Le corpus intègre la réforme du 1er septembre 2026 : plusieurs gestes sont sortis de MaPrimeRénov' (décret n° 2026-822). Un LLM seul l'ignore probablement.
- *Corpus RAG* (environ 150 documents, environ 2 000 passages) :
  - **Service-Public.gouv.fr** (DILA) : fiches sur les aides, le DPE et la location ;
  - **Légifrance** : arrêté du 14 janvier 2020 modifié (forfaits par geste), décret n° 2026-822, articles du CCH sur le DPE, la décence énergétique et le calendrier d'interdiction de location ;
  - **BOFiP-Impôts** : TVA à 5,5 % et éco-PTZ.
- *Outils* : **API DPE Logements de l'ADEME**, et barèmes de ressources extraits du corpus.

**Trois demandes typiques.**
1. « Un propriétaire bailleur peut-il bénéficier de MaPrimeRénov' ? » (réponse dans les documents)
2. « Nous sommes 4 à Nantes avec 38 000 € de revenu fiscal : quelle est notre catégorie, et quelles aides peut-on cumuler pour une pompe à chaleur ? » (multi-étapes : recherche puis calcul)
3. « Mon DPE est classé F : jusqu'à quand puis-je louer ? Réserve-moi un RDV France Rénov'. » (outil DPE, puis action irréversible soumise à confirmation)

**Agent (niveau 2), 4 outils** : recherche documentaire (niveau 1), calcul de la catégorie de revenus, consultation du DPE, prise de RDV simulée avec confirmation.

**Critères de réussite** (40 cas écrits avant le niveau 1 ; réponses chiffrées notées automatiquement pour économiser l'API) :
- exactitude de **85 % ou plus au niveau 1** sur les 20 cas dont la réponse est dans les documents, contre moins de 50 % attendus au niveau 0 ;
- exactitude de **85 % ou plus sur les 40 cas aux niveaux 2 et 3** ;
- Recall@5 de 0,85 ou plus ; citations correctes à 85 % ou plus ;
- au moins 4 cas sur 5 sans réponse correctement refusés ;
- pass^3 de 60 % ou plus sur les 10 cas multi-étapes au niveau 2 ;
- tokens, latence et coût mesurés pour chaque demande.

**Extension (niveau 3)** : **reranking par un cross-encoder multilingue local**. Les 20 passages candidats sont réordonnés avant la génération, sans appel API supplémentaire. C'est le seul changement par rapport au niveau 2, mesuré sur les mêmes 40 cas.
