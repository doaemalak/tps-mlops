# Projet « Médicaments » — générique ou princeps ?

Prédit si un médicament du référentiel CNOPS 2014 (data.gov.ma, licence ODbL) est un **générique (1)** ou un **princeps (0)**, à partir de ses prix, de son dosage, de son remboursement et de variables calculées par molécule. Suivi MLflow, pipeline à trois étapes avec règle de validation (F1 ≥ 0,75), registre, alias et service HTTP.

## Relancer le projet en trois commandes (Windows PowerShell)

```powershell
# 1. installer les dépendances (dans un environnement virtuel)
python -m venv .venv; .venv\Scripts\Activate.ps1; pip install -r requirements.txt

# 2. démarrer le serveur MLflow (terminal dédié, laissé ouvert)
mlflow server --host 127.0.0.1 --port 5000 --backend-store-uri sqlite:///mlflow.db --default-artifact-root ./mlartifacts

# 3. exécuter le pipeline (préparer -> entraîner -> évaluer -> règle de validation -> registre)
python pipeline.py
```

Le fichier brut `data/brut/ref-des-medicaments-cnops-2014.xlsx` (530 243 octets, MD5 `68a57c72d5eeb4c5256fba3322393d32`) est fourni et n'est jamais modifié ; `src/preparer.py` refuse de travailler si son empreinte change.

## Pour aller plus loin

| Commande | Rôle |
|---|---|
| `python src/explorer.py` | Phase A : exploration du fichier brut |
| `python src/comparer.py [complet\|simple\|sans_X\|avec_X]` | Phase B : 8 algorithmes, un run par algorithme |
| `mlflow run . --env-manager local --experiment-name medicaments-pipeline -P choix_algorithme=arbre_decision` | Pipeline portable, algorithme choisi en ligne de commande |
| `python src/registre.py` | Phase D : versions, alias, promotion et retour arrière |
| `mlflow models serve -m "models:/medicament-generique@production" -p 8000 --env-manager local` | Service HTTP (variable `$env:MLFLOW_TRACKING_URI` requise) |
| `python src/defis.py` | Défis : découpage par molécule, doublons, variable tirée de FORME |
| `.\run_projet.ps1 [-Port 8001] [-Defis]` | Rejoue tout le projet et vérifie les points de contrôle |

## Arborescence

```text
data/brut/         fichier XLSX téléchargé, jamais modifié
data/prepare/      train.csv et test.csv (produits par le pipeline)
src/variables.py   fonction unique de préparation (brut -> 12 variables numériques + cible)
src/algorithmes.py catalogue des algorithmes (mise à l'échelle dans un Pipeline si nécessaire)
src/explorer.py  src/comparer.py  src/preparer.py  src/entrainer.py  src/evaluer.py
src/exemples.py  src/registre.py  src/defis.py
params.yaml  pipeline.py  MLproject  requirements.txt  run_projet.ps1
models/  reports/  captures/  CR_projet_medicaments.pdf
```
