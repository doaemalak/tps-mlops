"""Enregistre le modele du pipeline au registre, si la regle de qualite (params.yaml) est respectee."""
import json, sys
import joblib
import mlflow
sys.path.insert(0, 'src')
from commun import params
from suivi import connecter, etiquettes, jeux, journaliser_modele


def enregistrer(P=None):
    P = connecter(P or params()); E = P['entrainement']
    with open(P['modele']['metriques']) as f:
        m = json.load(f)
    seuil = P['validation']['seuil_f1']
    if m['f1'] < seuil:
        raise SystemExit(f"modele non enregistre : F1 {m['f1']} < seuil {seuil}")
    Xtr, _, _, _ = jeux(P)
    tags = etiquettes(P)
    with mlflow.start_run(run_name=f"registre foret {tags['donnees_version']} | {P['matricule']}") as run:
        mlflow.log_params({'algorithme': 'foret', 'n_estimators': E['n_estimators'], 'max_depth': E['max_depth'], 'graine': P['graine']})
        mlflow.log_metrics(m)
        mlflow.set_tags(tags)
        info = journaliser_modele(joblib.load(P['modele']['fichier']), Xtr, P, P['mlflow']['modele_rf'])
    print(f"{P['mlflow']['modele_rf']} version {info.registered_model_version} | {tags['donnees_version']} | F1 {m['f1']} | run {run.info.run_id}")
    return info.registered_model_version


if __name__ == '__main__':
    enregistrer()
