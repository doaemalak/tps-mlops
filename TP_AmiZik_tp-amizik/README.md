# AmiZik : recommandation de musiques et de vidéos entre amis

## Fiche de cadrage

1. **Utilisateurs** : les abonnés d'AmiZik, sur la page « Pour toi » ; l'équipe produit suit les métriques.
2. **Décision aidée** : quel contenu lancer maintenant, parmi ceux que l'on n'a jamais lus.
3. **Gain attendu** : plus d'écoutes menées à terme, plus de découvertes, plus de partages ouverts.
4. **Cible** : contenu *apprécié* (`taux_completion ≥ 0,6` ou `aime = 1`) le mois suivant, jamais lu avant.
5. **Métrique de décision** : Recall@20 ; suivies aussi : Precision@10, NDCG@10, couverture, inscrits récents.
6. **Découpage** : temporel. Pour tester sur M, on n'utilise que ce qui précède M.
7. **Référence** : les 20 contenus les plus lus du mois précédent, non encore lus par l'utilisateur.
8. **Promotion** : Recall@20 ≥ popularité + 0,02 **et** ≥ champion en place, sur le même mois.
9. **Risques** : bulle de filtre, nouveaux inscrits sans historique, contenus jamais recommandés.
10. **Rythme** : une mise à jour par mois, décidée par le flux `mise-a-jour-mensuelle`.

## Tout relancer depuis un clone neuf (PowerShell, Python 3.11)

Le stockage DVC est un dossier voisin du dépôt (`../stockage-dvc/amizik`). Pour un clone placé ailleurs :
`dvc remote modify --local stockage url <chemin absolu>`.

```powershell
git clone <adresse-du-depot> amizik
cd amizik
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env        # puis remplir API_KEY et SECRET_SITE
$env:PYTHONUTF8 = "1"
dvc pull
dvc repro                     # « up to date » ; dvc repro -f recalcule tout, mêmes métriques
python -m pytest -q
```

Revenir à un mois précédent : `git checkout data-2026-06`, puis `dvc checkout`.

### MLflow (port 5000)

```powershell
mlflow server --backend-store-uri sqlite:///mlflow.db --artifacts-destination ./mlartifacts --host 127.0.0.1 --port 5000 --allowed-hosts "localhost:*,127.0.0.1:*,host.docker.internal:*,mlflow:*"
```

Un registre vide se reconstruit mois par mois : depuis le tag `data-2026-06`, `dvc repro`, supprimer
`rapports/historique_mensuel.json`, `python -m src.promouvoir`, puis le flux pour chaque mois suivant.

### Flux mensuel (Prefect 4200) et tableau de bord (Node-RED 1880)

```powershell
prefect server start --host 127.0.0.1 --port 4200
npx node-red -D uiHost=127.0.0.1 -p 1880
python nodered/construire_flux.py
$env:PREFECT_API_URL = "http://127.0.0.1:4200/api"
python flows/mise_a_jour.py --mois 2026-07      # un mois
python flows/mise_a_jour.py --planifier         # le 1er de chaque mois à 6 h
```

Tableau de bord : http://127.0.0.1:1880/amizik

### API et site sans Docker

```powershell
Get-Content .env | Where-Object { $_ -match '^\w+=' } | ForEach-Object { $k,$v = $_ -split '=',2; Set-Item "env:$k" $v }
uvicorn api.main:app --host 127.0.0.1 --port $env:PORT_API
python site/app.py            # http://127.0.0.1:5050
```

### Toute la plateforme en une commande

Arrêter d'abord le serveur MLflow local, l'API et le site (mêmes ports), puis :

```powershell
docker compose up --build
```

### L'API dans kind

MLflow tourne sur le poste (port 5000).

```powershell
kind create cluster --name amizik
kind load docker-image amizik-api:1.0 --name amizik
$cle = ((Get-Content .env) -match '^API_KEY=') -replace '^API_KEY=',''
kubectl create secret generic amizik-secrets --from-literal=API_KEY=$cle
kubectl apply -f k8s/api.yaml
kubectl get pods,svc
kubectl port-forward svc/amizik-api 8002:8000
```

## Le dépôt

| Dossier | Rôle |
|---|---|
| `amizik/`, `data/raw/` | jeu reçu et base assemblée, suivis par DVC, un tag `data-2026-MM` par mois |
| `src/` | `valider` → `preparer` → `entrainer` → `evaluer` (`dvc.yaml`), puis `promouvoir`, `surveiller` |
| `flows/`, `nodered/` | flux `mise-a-jour-mensuelle`, tableau de bord et alertes |
| `api/`, `site/`, `k8s/` | API FastAPI, site Flask, manifestes kind |
| `rapports/` | métriques, surveillance par mois, SHAP, `MODEL_CARD.md` |
| `params.yaml` | toutes les valeurs réglables |

`src/automl_partage.py` (recherche FLAML) se lance à la main : elle dépend du temps machine. Son résultat,
`rapports/flaml.json`, est figé dans Git et le pipeline le réapprend à l'identique.

Le site écrit dans `data/site/` au format de `interactions.csv` et `partages.csv`.
