"""Flux Prefect « mise-a-jour-mensuelle » (phase G) : un mois de données, de l'arrivée au champion.

Usage :
    python flows/mise_a_jour.py --mois 2026-07        une exécution
    python flows/mise_a_jour.py --planifier           sert le flux, le 1er de chaque mois à 6 h
Sans --mois, le flux traite le mois qui suit celui de params.yaml.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import requests
from dotenv import load_dotenv
from prefect import flow, get_run_logger, task

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
load_dotenv(RACINE / ".env")
from src.commun import RAPPORTS, decaler, ecrire_json, lire_params  # noqa: E402

ETAT = RAPPORTS / "etat.json"
NODE_RED = os.getenv("NODE_RED_URL", "http://127.0.0.1:1880")
API = os.getenv("API_URL", "http://127.0.0.1:8000")
# dvc appelle « python » : il doit trouver celui de l'environnement du projet
ENV = {**os.environ, "PATH": str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"], "PYTHONUTF8": "1",
       "MLFLOW_DISABLE_AGENT_HINT": "1"}


def executer(*commande: str) -> str:
    r = subprocess.run(commande, cwd=RACINE, capture_output=True, text=True, encoding="utf-8", errors="replace", env=ENV)
    if r.returncode:
        raise RuntimeError(f"{' '.join(commande)} a échoué :\n{(r.stdout + r.stderr)[-1500:]}")
    return r.stdout


def python(*arguments: str) -> str:
    return executer(sys.executable, *arguments)


def prevenir(message: dict) -> None:
    """Node-RED est facultatif : son absence ne fait pas échouer le mois."""
    try:
        requests.post(f"{NODE_RED}/amizik/evenement", json=message, timeout=5).raise_for_status()
    except requests.RequestException as e:
        print("Node-RED non prévenu :", type(e).__name__)


@task(retries=2, retry_delay_seconds=5)
def assembler(mois: str) -> None:
    get_run_logger().info(python("amizik/outils/assembler.py", "--jusqua", mois, "--sortie", "data/raw"))
    f = RACINE / "params.yaml"
    texte = re.sub(r'^mois_courant: "[^"]+"', f'mois_courant: "{mois}"', f.read_text(encoding="utf-8"), flags=re.M)
    f.write_text(texte, encoding="utf-8", newline="\n")


@task
def valider() -> dict:
    """Pas de réessai : des données fausses le restent. Un seuil dépassé arrête le flux ici."""
    get_run_logger().info(python("-m", "src.valider"))
    return json.loads((RAPPORTS / "validation.json").read_text(encoding="utf-8"))


@task(retries=2, retry_delay_seconds=5)
def versionner(mois: str) -> str:
    """Versionne seulement des données validées : dvc add, commit, tag data-AAAA-MM."""
    python("-m", "dvc", "add", "-q", "data/raw")
    python("-m", "dvc", "push", "-q")
    executer("git", "add", "data/raw.dvc", "params.yaml", "rapports/validation.json")
    if executer("git", "diff", "--cached", "--name-only").strip():
        executer("git", "commit", "-m", f"Données de {mois} : ajoutées, validées et versionnées")
    if not executer("git", "tag", "--list", f"data-{mois}").strip():
        executer("git", "tag", f"data-{mois}")
    get_run_logger().info(f"tag data-{mois}")
    return f"data-{mois}"


@task
def surveiller() -> dict:
    from src.surveiller import main
    r = main()
    for a in r["alertes"]:
        get_run_logger().warning(a)
    return r


@task(retries=2, retry_delay_seconds=15)
def entrainer_et_evaluer() -> None:
    get_run_logger().info(python("-m", "dvc", "repro")[-3000:])


@task
def promouvoir(mois: str) -> dict:
    """Pas de réessai : une seconde passe créerait des versions en double dans le registre."""
    python("-m", "src.promouvoir")
    ligne = next(h for h in json.loads((RAPPORTS / "historique_mensuel.json").read_text(encoding="utf-8")) if h["mois"] == mois)
    get_run_logger().info(f"champion {ligne['champion']} | challenger {ligne['challenger']} ({ligne['challenger_methode']}) "
                          f"| popularité {ligne['popularite']} -> {ligne['verdict']}")
    return ligne


@task(retries=2, retry_delay_seconds=5)
def archiver(mois: str, ligne: dict) -> None:
    python("-m", "dvc", "push", "-q")
    executer("git", "add", "dvc.lock", "rapports")
    if executer("git", "diff", "--cached", "--name-only").strip():
        executer("git", "commit", "-m", f"Modèle de {mois} : {ligne['verdict']}, champion {ligne['nouveau_champion_methode']} "
                                        f"v{ligne['nouveau_champion_version']}")


@task
def recharger_api() -> None:
    try:
        r = requests.post(f"{API}/admin/recharger", headers={"X-API-Key": os.getenv("API_KEY", "")}, timeout=60)
        r.raise_for_status()
        get_run_logger().info(f"API : {r.json()}")
    except requests.RequestException as e:
        get_run_logger().warning(f"API non rechargée ({type(e).__name__}) : elle prendra le champion à son démarrage")


@task
def publier(mois: str, ligne: dict, surveillance: dict, chute: float) -> dict:
    alertes = list(surveillance["alertes"])
    historique = json.loads((RAPPORTS / "historique_mensuel.json").read_text(encoding="utf-8"))
    avant = [h for h in historique if h["mois"] < mois]
    servi = ligne["champion"] if ligne["champion"] is not None else ligne["challenger"]
    if avant:
        precedent = avant[-1]["champion"] if avant[-1]["champion"] is not None else avant[-1]["challenger"]
        if precedent - servi >= chute:
            alertes.insert(0, f"Recall@20 du champion en chute : {precedent:.3f} -> {servi:.3f}")
    etat = {"statut": "ok", "mois": mois, "fin": f"{datetime.now():%Y-%m-%d %H:%M:%S}", "alertes": alertes, **ligne,
            "historique": [{k: h[k] for k in ("mois", "popularite", "champion", "challenger", "verdict",
                                              "nouveau_champion_methode", "nouveau_champion_version")} for h in historique]}
    ecrire_json(ETAT, etat)
    prevenir(etat)
    return etat


def en_echec(flux, execution, etat):
    message = {"statut": "echec", "mois": execution.parameters.get("mois"), "fin": f"{datetime.now():%Y-%m-%d %H:%M:%S}",
               "alertes": [f"Le flux {execution.name} a échoué : {str(etat.message)[:400]}"]}
    prevenir(message)


@flow(name="mise-a-jour-mensuelle", on_failure=[en_echec], on_crashed=[en_echec])
def mise_a_jour_mensuelle(mois: str | None = None) -> dict:
    p = lire_params()
    mois = mois or decaler(p["mois_courant"], 1)
    if mois != decaler(p["mois_courant"], 1) and mois != p["mois_courant"]:
        raise ValueError(f"{mois} ne suit pas {p['mois_courant']} : les mois se traitent un par un, dans l'ordre")
    assembler(mois)
    valider()
    versionner(mois)
    surveillance = surveiller()
    entrainer_et_evaluer()
    ligne = promouvoir(mois)
    etat = publier(mois, ligne, surveillance, p["surveillance"]["chute_recall"])
    archiver(mois, ligne)
    recharger_api()
    return {k: etat[k] for k in ("mois", "verdict", "champion", "challenger", "popularite", "alertes")}


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--mois", help="AAAA-MM ; par défaut, le mois suivant")
    a.add_argument("--planifier", action="store_true")
    args = a.parse_args()
    if args.planifier:
        mise_a_jour_mensuelle.serve(name="mensuel", cron="0 6 1 * *")
    else:
        print(json.dumps(mise_a_jour_mensuelle(args.mois), indent=1, ensure_ascii=False))
