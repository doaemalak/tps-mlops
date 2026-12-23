"""D4 : enregistre le meilleur modele AutoML (F1 de test le plus eleve) sous remboursement-automl, alias production."""
import json, sys
import h2o
import mlflow
import mlflow.h2o
from mlflow import MlflowClient
sys.path.insert(0, 'src')
from commun import params
from suivi import connecter, etiquettes, jeux

P = connecter(params()); NOM = P['mlflow']['modele_automl']
flaml = json.load(open('reports/flaml.json')); res_h2o = json.load(open('reports/h2o.json'))
meilleur_flaml = max(flaml.values(), key=lambda r: r['f1'])
print(f"FLAML : {meilleur_flaml['estimateur']} F1 {meilleur_flaml['f1']} | H2O : {res_h2o['modele']} F1 {res_h2o['f1']}")
if res_h2o['f1'] < meilleur_flaml['f1']:
    raise SystemExit('FLAML est devant : ce script enregistre le modele H2O ; adapter le choix')
if res_h2o['f1'] < P['validation']['seuil_f1']:
    raise SystemExit('regle de qualite non respectee')
h2o.init(url='http://127.0.0.1:54321')
modele = h2o.get_model(res_h2o['modele'])                 # le modele reste dans la memoire du serveur H2O
Xtr, _, _, _ = jeux(P)
with mlflow.start_run(run_name=f"registre automl h2o | {P['matricule']}") as run:
    mlflow.log_params({'outil': 'h2o', 'modele': res_h2o['modele']})
    mlflow.log_metrics({k: res_h2o[k] for k in ('f1', 'precision', 'recall')})
    mlflow.set_tags(etiquettes(P))
    info = mlflow.h2o.log_model(modele, name='model', input_example=Xtr.head(3), registered_model_name=NOM)
client = MlflowClient()
client.set_registered_model_alias(NOM, 'production', info.registered_model_version)
print(f"{NOM} version {info.registered_model_version} : alias {list(client.get_model_version(NOM, info.registered_model_version).aliases)} | run {run.info.run_id}")
