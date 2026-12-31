"""Tout ce qui touche au serveur MLflow et à la traçabilité (commit, version des données)."""
import os
import subprocess
from urllib.parse import urlparse
import socket

import yaml

from src.commun import RACINE


def adresse() -> str:
    return os.getenv("MLFLOW_TRACKING_URI", "http://127.0.0.1:5000")


def serveur_present() -> bool:
    a = urlparse(adresse())
    if a.scheme not in ("http", "https"):
        return True
    try:
        socket.create_connection((a.hostname, a.port or 80), timeout=2).close()
        return True
    except OSError:
        return False


def client():
    import mlflow
    mlflow.set_tracking_uri(adresse())
    return mlflow


def commit() -> str:
    r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=RACINE, capture_output=True, text=True)
    return r.stdout.strip() or "inconnu"


def version_donnees() -> str:
    """Empreinte DVC de data/raw : identifie exactement les CSV utilisés."""
    f = RACINE / "data" / "raw.dvc"
    return yaml.safe_load(f.read_text())["outs"][0]["md5"] if f.exists() else "inconnue"


def etiquettes(mois: str) -> dict:
    return {"mois_donnees": mois, "commit": commit(), "donnees_md5": version_donnees()}


def journaliser_reglages(p: dict, sortie: dict) -> None:
    if not serveur_present():
        print(f"MLflow absent ({adresse()}) : métriques écrites dans rapports/, runs non journalisés")
        return
    mlflow = client()
    mlflow.set_experiment(p["mlflow"]["experience"])
    for nom, r in sortie["resultats"].items():
        with mlflow.start_run(run_name=f"{nom}-{sortie['mois_test']}"):
            mlflow.log_params({"methode": nom, "k_recall": p["evaluation"]["k_recall"], "marge": p["evaluation"]["marge"],
                               "graine": p["graine"], **{f"poids_{k}": v for k, v in p["reglages"][nom].items()},
                               **{f"reco_{k}": v for k, v in p["reco"].items()}})
            mlflow.log_metrics(r["test"])
            mlflow.log_metrics({f"validation_{k}": v for k, v in r["validation"].items()})
            mlflow.set_tags({**etiquettes(sortie["mois_test"]), "mois_teste": sortie["mois_test"], "etape": "comparaison",
                             "verdict": r["verdict"], "choisi": str(nom == sortie["choisi_sur_validation"]).lower()})
