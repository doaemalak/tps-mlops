| Critere | Manuel (TP 3) | H2O AutoML | FLAML |
|---|---|---|---|
| F1 sur le jeu test | 0.8669 | 0.8613 | 0.8359 |
| Modele retenu | foret 500 arbres, prof. 16 | Stacked Ensemble (AllModels) | LightGBM (lgbm) |
| Latence mediane (client) | - | 613 a 613 ms (1 series) | 47 a 50 ms (3 series) |
| Taille du modele | 22,2 Mo (model.skops, TP 3) | 5.4 Mo (dossier MLflow) | 46 Ko (dossier MLflow) ; 44 Ko (.pkl) |
| Dependances en prod | Python | Python + Java 8-17 + serveur H2O demarre | Python |
| Reponse du service | classe | classe + probabilites p0 / p1 | classe |
| Reproductibilite | graine fixee | oui en max_models + seed ; non en secondes | oui en max_iter + seed |
| Explicabilite | importances de la foret | faible : meta-modele sur 10 modeles | bonne : un seul modele de gradient boosting, importances |
| Resistance aux pannes | - | non : le modele vit dans la memoire d'H2O | oui : autonome |
