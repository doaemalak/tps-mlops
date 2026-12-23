# Synthese 2 - Projet Remboursement

Doae Malak Moumen, matricule R-2023-000316, graine G = 316.

Predire si une presentation du referentiel CNOPS (data.gov.ma) est non remboursee, et livrer ce modele comme un
produit : donnees versionnees (DVC), essais traces (MLflow), pipeline reproductible, modele servi, reentrainement
automatise (Prefect, Node-RED), decisions expliquees (SHAP, LIME, Fairlearn).

## Rejouer le projet

```powershell
python -m venv .venv; .venv\Scripts\Activate.ps1; pip install -r requirements.txt
dvc pull             # donnees et modeles depuis ../stockage-dvc
dvc repro            # preparer, entrainer, evaluer : F1 0.7727 sur les donnees v1
```

Le stockage DVC `../stockage-dvc` est local a ce poste : sur une autre machine, il faut le copier a cote du projet.

```powershell
.\run_synthese2.ps1  # rejoue et verifie la partie deterministe (serveur MLflow requis sur le port 5000)
```

## Les autres commandes

| Commande | Role |
|---|---|
| `python src/explorer.py` | Phase A : les chiffres du fichier brut |
| `git checkout donnees-v2 -- data/brut/*.dvc; dvc checkout` | Changer de version de donnees |
| `python src/experiences_mlflow.py` | C1 : quatre executions journalisees |
| `python src/enregistrer.py` · `python src/registre.py alias production 1` | Registre et alias |
| `mlflow models serve -m models:/remboursement-rf@production -p 8000 --env-manager local` | Service (`MLFLOW_TRACKING_URI` requis) |
| `mlflow run . --env-manager local --experiment-name medicaments-R-2023-000316` | Projet MLflow (`MLFLOW_TRACKING_URI` requis) |
| `python src/flaml_automl.py` · `python src/h2o_automl.py` | AutoML (H2O : JDK 11, port 54321, `.h2oconfig`) |
| `orange-env\Scripts\python orange/workflow_d5.py` · `orange/explain_f11.py` | Workflows Orange, avec les vrais widgets |
| `python flows/flow_reentrainement.py [--profondeur 2] [--avec-fuite]` | Flux Prefect (serveur sur le port 4200) |
| `python nodered/construire_flux.py` | Flux Node-RED (port 1880, installation locale de node-red@5.0.9) |
| `$env:PYTHONPATH='src'; python src/xp_*.py` | Phase F : explications sur les donnees v1 |

Sur ce poste, Smart App Control refuse les DLL de numba 0.68.1 et de matplotlib 3.11.2 : d'ou numba 0.67.0 et
matplotlib 3.11.1 dans `requirements.txt`.
