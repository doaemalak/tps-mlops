"""Registre MLflow : enregistrer une version, poser un alias, relire le champion."""
import json
import tempfile
from pathlib import Path

import joblib
import pandas as pd

from src import suivi
from src.commun import RACINE

DEPENDANCES = ["mlflow==3.17.2", "pandas==3.0.6", "numpy==2.4.6", "scipy==1.17.1", "scikit-learn==1.9.1",
               "joblib==1.6.0", "PyYAML==6.0.3"]


def enregistrer(p: dict, objet, nature: str, nom_run: str, params: dict, metriques: dict, etiquettes: dict,
                alias: str | None) -> int:
    """`nature` : « reco » ou « partage ». Rend le numéro de la version créée."""
    from src.modele_pyfunc import PartagePyfunc, RecoPyfunc
    mlflow = suivi.client()
    from mlflow.models import infer_signature
    mlflow.set_experiment(p["mlflow"]["experience"])
    if nature == "reco":
        nom, enveloppe, cle = p["mlflow"]["modele"], RecoPyfunc(), "recommandeur"
        exemple = pd.DataFrame({"utilisateur_id": ["U00001"], "k": [3]})
        sortie = pd.DataFrame({"utilisateur_id": ["U"], "rang": [1], "contenu_id": ["M"], "score": [0.5],
                               "signal": ["amis"], "raison": ["un de vos amis l'a aimé"]})
        deps = DEPENDANCES
    else:
        nom, enveloppe, cle = p["mlflow"]["modele_partage"], PartagePyfunc(), "partage"
        exemple = pd.DataFrame({"utilisateur_id": ["U00001"], "contenu_id": ["M00005"], "k": [3],
                                "horodatage": ["2026-07-01 20:00:00"]})
        sortie = pd.DataFrame({"utilisateur_id": ["U"], "contenu_id": ["M"], "ami_id": ["U"], "probabilite": [0.5],
                               "ouvrirait": [True]})
        deps = DEPENDANCES + ["lightgbm==4.7.0", "xgboost==2.1.4"]
    with tempfile.TemporaryDirectory() as tmp:
        fichier = Path(tmp) / f"{cle}.joblib"
        joblib.dump(objet, fichier, compress=3)
        with mlflow.start_run(run_name=nom_run) as run:
            mlflow.log_params(params)
            mlflow.log_metrics(metriques)
            mlflow.set_tags(etiquettes)
            mlflow.pyfunc.log_model(name=cle, python_model=enveloppe, artifacts={cle: str(fichier)},
                                    code_paths=[str(RACINE / "src")], signature=infer_signature(exemple, sortie),
                                    pip_requirements=deps, registered_model_name=nom)
            run_id = run.info.run_id
    c = mlflow.MlflowClient()
    version = next(v for v in c.search_model_versions(f"name='{nom}'") if v.run_id == run_id)
    for k, v in {**etiquettes, **params}.items():
        c.set_model_version_tag(nom, version.version, k, str(v))
    if alias:
        c.set_registered_model_alias(nom, alias, version.version)
    return int(version.version)


def champion(p: dict):
    """(objet Recommandeur, version, étiquettes) du champion, ou None si le registre est vide."""
    mlflow = suivi.client()
    c = mlflow.MlflowClient()
    nom = p["mlflow"]["modele"]
    try:
        v = c.get_model_version_by_alias(nom, "champion")
    except mlflow.exceptions.MlflowException:
        return None
    m = mlflow.pyfunc.load_model(f"models:/{nom}@champion")
    return m.unwrap_python_model().modele, int(v.version), dict(v.tags)


def poids_de(etiquettes: dict) -> dict:
    return json.loads(etiquettes["poids"])
