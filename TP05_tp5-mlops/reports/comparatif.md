| Approche | F1 cl. 1 | Temps humain | Temps machine | Cout | Explicabilite | Export |
|---|---:|---|---|---|---|---|
| Reference (regression logistique) | 0.7407 | 5 min | < 1 s | 0 MAD | totale (coefficients) | MLflow |
| Manuel (TP 3) | 0.8669 | ~2 h | 5 min | 0 MAD | totale | MLflow |
| FLAML 10 s | 0.8514 | 5 min | 10 s | 0 MAD | bonne (journal) | MLflow |
| FLAML 60 s | 0.8359 | 5 min | 60 s | 0 MAD | bonne (journal) | MLflow |
| FLAML 120 s | 0.8359 | 5 min | 121 s | 0 MAD | bonne (journal) | MLflow |
| Orange, Gradient Boosting | 0.8370 | ~45 min (etapes 4-6) | 1.0 s (5 modeles) | 0 MAD | moyenne (reglages visibles, pas de journal) | .pkcls + .ows |
| KNIME*, meilleur modele (GBT) | 0.8134 | ~45 min (etapes 7-9) | 1.1 s | 0 MAD | moyenne (Scorer par modele) | workflow .knwf |
| KNIME*, composant AutoML | 0.8093 | ~10 min (etape 10) | 62 s | 0 MAD | bonne (classement des familles) | workflow de deploiement |

*KNIME : equivalent Python du workflow (memes reglages), faute d'interface graphique sur le poste.
