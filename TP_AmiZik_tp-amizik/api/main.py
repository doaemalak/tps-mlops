"""API AmiZik : charge les champions du registre une seule fois et répond depuis la mémoire."""
import hmac
import json
import logging
import os
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path as Chemin
from typing import Annotated

import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, Path, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader

journal = logging.getLogger("uvicorn.error")
MODELE = os.getenv("MODELE_URI", "models:/amizik-reco@champion")
MODELE_PARTAGE = os.getenv("MODELE_PARTAGE_URI", "models:/amizik-partage@champion")
LIMITE = int(os.getenv("LIMITE_PAR_MINUTE", "120"))
FICHIER_JOURNAL = Chemin(os.getenv("JOURNAL_REQUETES", "logs/recommandations.jsonl"))
etat: dict = {"reco": None}
verrou_journal = threading.Lock()
arret = threading.Event()


def charger() -> dict:
    """Remplace les modèles d'un coup : une requête voit l'ancien ou le nouveau, jamais un mélange."""
    import mlflow
    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "http://127.0.0.1:5000"))
    c = mlflow.MlflowClient()

    def version(uri):
        nom, alias = uri.removeprefix("models:/").split("@")
        return c.get_model_version_by_alias(nom, alias)

    vr, vp = version(MODELE), version(MODELE_PARTAGE)
    # on charge le numéro résolu : version annoncée et modèle servi ne peuvent pas diverger
    reco = mlflow.pyfunc.load_model(f"models:/{vr.name}/{vr.version}").unwrap_python_model().modele
    partage = mlflow.pyfunc.load_model(f"models:/{vp.name}/{vp.version}").unwrap_python_model().modele
    reco.recommander(reco.utilisateurs[0], 5)                       # premier calcul fait avant le premier client
    etat.update(reco=reco, partage=partage, version=int(vr.version), version_partage=int(vp.version),
                tags=dict(vr.tags), charge_a=f"{datetime.now():%Y-%m-%d %H:%M:%S}")
    return {"version_modele": etat["version"], "version_partage": etat["version_partage"]}


def charger_avec_patience():
    """MLflow peut démarrer après l'API : on réessaie, et /health répond 503 en attendant."""
    attente = 2
    while not arret.is_set() and etat["reco"] is None:
        try:
            charger()
            journal.info("champion v%s chargé", etat["version"])
        except Exception as e:
            journal.warning("modèle indisponible (%s), nouvel essai dans %s s", type(e).__name__, attente)
            arret.wait(attente)
            attente = min(attente * 2, 30)


@asynccontextmanager
async def vie(_: FastAPI):
    if not os.getenv("API_KEY"):
        raise RuntimeError("API_KEY manquante : copier .env.example en .env")
    arret.clear()
    threading.Thread(target=charger_avec_patience, daemon=True).start()
    yield
    arret.set()


app = FastAPI(title="AmiZik - recommandations", version="1.0", lifespan=vie)
app.add_middleware(CORSMiddleware, allow_origins=[o for o in os.getenv("ORIGINES_WEB", "").split(",") if o],
                   allow_methods=["GET"], allow_headers=["X-API-Key"])
passages: dict[str, deque] = defaultdict(deque)
entete = APIKeyHeader(name="X-API-Key", auto_error=False)


def limiter(request: Request):
    """Fenêtre glissante d'une minute par adresse, comptée avant la clé : elle freine aussi qui la cherche."""
    file, maintenant = passages[request.client.host if request.client else "?"], time.monotonic()
    while file and maintenant - file[0] > 60:
        file.popleft()
    if len(file) >= LIMITE:
        raise HTTPException(429, "Trop de requêtes, réessayez dans une minute", headers={"Retry-After": "60"})
    file.append(maintenant)


def verifier_cle(cle: Annotated[str | None, Depends(entete)]):
    if not cle or not hmac.compare_digest(cle.encode(), os.environ["API_KEY"].encode()):
        raise HTTPException(401, "Clé d'API absente ou invalide")


def pret() -> dict:
    if etat["reco"] is None:
        raise HTTPException(503, "Modèle en cours de chargement")
    return etat


protege = [Depends(limiter), Depends(verifier_cle)]
Utilisateur = Annotated[str, Path(pattern=r"^U\d{5}$", description="U00001")]
K = Annotated[int, Query(ge=1, le=50)]


def noter(route: str, utilisateur: str, contenus: list, debut: float) -> None:
    ligne = {"horodatage": f"{datetime.now():%Y-%m-%d %H:%M:%S}", "route": route, "utilisateur_id": utilisateur,
             "contenus": contenus, "version_modele": etat["version"], "duree_ms": round((time.perf_counter() - debut) * 1000, 2)}
    with verrou_journal:
        FICHIER_JOURNAL.parent.mkdir(parents=True, exist_ok=True)
        with open(FICHIER_JOURNAL, "a", encoding="utf-8") as f:
            f.write(json.dumps(ligne, ensure_ascii=False) + "\n")


@app.get("/health")
def health():
    if etat["reco"] is None:
        return JSONResponse({"statut": "chargement", "modele_charge": False}, status_code=503)
    return {"statut": "ok", "modele_charge": True, "version_modele": etat["version"]}


@app.get("/model-info", dependencies=protege)
def model_info(e: Annotated[dict, Depends(pret)]):
    t = e["tags"]
    return {"modele": MODELE, "version": e["version"], "methode": t.get("methode"), "poids": json.loads(t.get("poids", "{}")),
            "mois_donnees": t.get("mois_donnees"), "commit": t.get("commit"), "donnees_md5": t.get("donnees_md5"),
            "appris_avant": t.get("appris_avant"), "utilisateurs": len(e["reco"].utilisateurs), "contenus": len(e["reco"].contenus),
            "modele_partage": {"uri": MODELE_PARTAGE, "version": e["version_partage"]}, "charge_a": e["charge_a"]}


@app.get("/recommandations/{utilisateur_id}", dependencies=protege)
def recommandations(utilisateur_id: Utilisateur, e: Annotated[dict, Depends(pret)], k: K = 10):
    debut, m = time.perf_counter(), e["reco"]
    if utilisateur_id not in m.pos_u:
        profil = "inconnu"                     # inscrit après l'apprentissage, ou identifiant qui n'existe pas
    else:
        profil = "nouveau" if m.nouveau[m.pos_u[utilisateur_id]] else "actif"
    r = m.recommander(utilisateur_id, k)
    noter("recommandations", utilisateur_id, [x["contenu_id"] for x in r], debut)
    return {"utilisateur_id": utilisateur_id, "profil": profil, "version_modele": e["version"], "recommandations": r}


@app.get("/amis-ecoutent/{utilisateur_id}", dependencies=protege)
def amis_ecoutent(utilisateur_id: Utilisateur, e: Annotated[dict, Depends(pret)], k: K = 20):
    debut, m = time.perf_counter(), e["reco"]
    r = m.amis_ecoutent(utilisateur_id, k)
    noter("amis-ecoutent", utilisateur_id, [x["contenu_id"] for x in r], debut)
    return {"utilisateur_id": utilisateur_id, "version_modele": e["version"],
            "semaine": {"du": str((m.limite - pd.Timedelta(days=7)).date()), "au": str((m.limite - pd.Timedelta(days=1)).date())},
            "contenus": r}


@app.get("/partage/suggestions", dependencies=protege)
def suggestions(e: Annotated[dict, Depends(pret)], utilisateur_id: Annotated[str, Query(pattern=r"^U\d{5}$")],
                contenu_id: Annotated[str, Query(pattern=r"^[MV]\d{5}$")], k: K = 5):
    debut = time.perf_counter()
    r = e["partage"].suggerer(utilisateur_id, contenu_id, k, pd.Timestamp.now())
    noter("partage", utilisateur_id, [contenu_id], debut)
    return {"utilisateur_id": utilisateur_id, "contenu_id": contenu_id, "version_modele": e["version_partage"], "amis": r}


@app.post("/admin/recharger", dependencies=protege)
def recharger():
    """Appelée par le flux mensuel après la bascule de l'alias."""
    try:
        return charger()
    except Exception as x:
        journal.exception("rechargement impossible")
        raise HTTPException(503, "Rechargement impossible, l'ancien modèle reste servi") from x
