"""Etape 8 : tableau comparatif genere a partir des mesures, puis archive dans MLflow.

- F1 : runs MLflow (experience tp6-automl-deploiement) ; manuel : valeur du TP 3 ;
- latence : series enregistrees par src/client.py (reports/latence_<port>_serie*.json) ;
- taille : dossier du modele tel que MLflow le sert (telecharge depuis le registre).
"""
import os, glob, json, tempfile, mlflow
from mlflow import MlflowClient

mlflow.set_tracking_uri('http://127.0.0.1:5000')
exp = mlflow.set_experiment('tp6-automl-deploiement')
c = MlflowClient()


def taille_modele(nom):
    d = mlflow.artifacts.download_artifacts(f'models:/{nom}@production', dst_path=tempfile.mkdtemp())
    total = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(d) for f in fs)
    return total, sorted(os.listdir(d))


def latences(port):
    series = [json.load(open(f)) for f in sorted(glob.glob(f'reports/latence_{port}_serie*.json'))]
    med = [s['mediane_ms'] for s in series]
    return f"{min(med):.0f} a {max(med):.0f} ms ({len(med)} series)", series[0]['reponse']


def f1_run(nom):
    r = mlflow.search_runs([exp.experiment_id], filter_string=f"attributes.run_name = '{nom}'",
                           order_by=['attributes.start_time DESC'], max_results=1).iloc[0]
    return r['metrics.f1'], r['params.modele']


f1_h2o, mod_h2o = f1_run('h2o-automl-10-modeles')
f1_fl, mod_fl = f1_run('flaml-25-essais')
t_h2o, fic_h2o = taille_modele('fraude-h2o')
t_fl, fic_fl = taille_modele('fraude-flaml')
lat_h2o, rep_h2o = latences('8100')
lat_fl, rep_fl = latences('8101')
pkl = os.path.getsize('models/model_flaml.pkl')
print('fichiers du modele H2O   :', fic_h2o)
print('fichiers du modele FLAML :', fic_fl)

lignes = [
    ('F1 sur le jeu test', '0.8669', f'{f1_h2o:.4f}', f'{f1_fl:.4f}'),
    ('Modele retenu', 'foret 500 arbres, prof. 16', 'Stacked Ensemble (AllModels)', f'LightGBM ({mod_fl})'),
    ('Latence mediane (client)', '-', lat_h2o, lat_fl),
    ('Taille du modele', '22,2 Mo (model.skops, TP 3)', f'{t_h2o / 1e6:.1f} Mo (dossier MLflow)',
     f'{t_fl / 1e3:.0f} Ko (dossier MLflow) ; {pkl / 1e3:.0f} Ko (.pkl)'),
    ('Dependances en prod', 'Python', 'Python + Java 8-17 + serveur H2O demarre', 'Python'),
    ('Reponse du service', 'classe', 'classe + probabilites p0 / p1', 'classe'),
    ('Reproductibilite', 'graine fixee', 'oui en max_models + seed ; non en secondes',
     'oui en max_iter + seed'),
    ('Explicabilite', 'importances de la foret', 'faible : meta-modele sur 10 modeles',
     'bonne : un seul modele de gradient boosting, importances'),
    ('Resistance aux pannes', '-', "non : le modele vit dans la memoire d'H2O", 'oui : autonome'),
]
md = ['| Critere | Manuel (TP 3) | H2O AutoML | FLAML |', '|---|---|---|---|']
md += [f'| {a} | {b} | {h} | {f} |' for a, b, h, f in lignes]
open('reports/tp6_comparaison.md', 'w', encoding='utf-8').write('\n'.join(md) + '\n')
print('\n'.join(md))

with mlflow.start_run(run_name='comparaison h2o vs flaml'):
    mlflow.log_params({'outil': 'synthese'})
    mlflow.log_metrics({'f1_h2o': f1_h2o, 'f1_flaml': f1_fl, 'taille_h2o_mo': t_h2o / 1e6,
                        'taille_flaml_ko': t_fl / 1e3})
    for f in ['reports/tp6_comparaison.md', 'reports/reproductibilite.txt'] + sorted(glob.glob('reports/latence_*.json')):
        mlflow.log_artifact(f)
print('comparaison journalisee dans MLflow')
