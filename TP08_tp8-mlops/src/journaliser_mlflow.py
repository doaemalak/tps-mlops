"""Etape 4 (ajout au TP) : envoie le resultat du pipeline DVC dans MLflow.

Etape DVC a part entiere : elle ne se rejoue que si ses dependances changent (metriques,
modele, parametres). Un 'dvc repro' sans changement ne cree donc pas de run en double.
Chaque run porte le lien vers le code (commit Git) et vers les donnees (empreinte DVC).
"""
import os, json, subprocess, yaml, joblib, pandas as pd, mlflow, mlflow.sklearn

P = yaml.safe_load(open('params.yaml'))
mlflow.set_tracking_uri(P['mlflow']['tracking_uri'])
mlflow.set_experiment(P['mlflow']['experience'])
git = lambda *a: subprocess.run(['git', *a], capture_output=True, text=True).stdout.strip()

# version des donnees : empreinte du pointeur DVC, comparee aux versions etiquetees v1, v2...
md5 = yaml.safe_load(open('data/transactions.csv.dvc'))['outs'][0]['md5']
version = 'non etiquetee'
for tag in git('tag', '--list', 'v*').split():
    pointeur = git('show', f'{tag}:data/transactions.csv.dvc')
    if pointeur and yaml.safe_load(pointeur)['outs'][0]['md5'] == md5:
        version = tag
        break

exp = os.environ.get('DVC_EXP_NAME', '')                  # defini par 'dvc exp run'
e = P['entrainement']
nom = f"{exp or 'dvc repro'} | depth={e['max_depth']} n={e['n_estimators']} | donnees {version}"
mets = json.load(open('reports/metrics.json'))

with mlflow.start_run(run_name=nom):
    mlflow.log_params({**{f'preparation.{k}': v for k, v in P['preparation'].items()},
                       **{f'entrainement.{k}': v for k, v in e.items()}})
    mlflow.log_metrics(mets)
    mlflow.set_tags({'outil': 'dvc exp run' if exp else 'dvc repro', 'dvc_experience': exp or '-',
                     'git_commit': git('rev-parse', '--short', 'HEAD'),
                     'donnees_md5': md5, 'donnees_version': version})
    for f in ['reports/confusion.png', 'reports/metrics.json', 'params.yaml', 'dvc.yaml']:
        mlflow.log_artifact(f)
    exemple = pd.read_csv('data/prepare/train.csv').drop(columns='fraude').head(3)
    mlflow.sklearn.log_model(
        joblib.load('models/model.pkl'), name='model', input_example=exemple,
        skops_trusted_types=['sklearn.tree._tree.Tree'],       # type examine (format skops)
        # seules les executions du pipeline valide (dvc repro) entrent au registre ;
        # les essais 'dvc exp run' restent de simples runs comparables
        registered_model_name=None if exp else P['mlflow']['modele_enregistre'])   # TP 7 : null
print(f"mlflow : run '{nom}' journalise (f1 {mets['f1']}, donnees {version} {md5[:8]})")
