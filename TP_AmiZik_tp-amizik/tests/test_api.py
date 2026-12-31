"""Codes 200, 401, 422, 429 et 503, sans serveur MLflow : un petit modèle est injecté."""
import json

import pytest
from fastapi.testclient import TestClient

from src.commun import avant, debut, decaler, lire_params, lire_tables
from src.partages import ModelePartage, Photo
from src.recommandeurs import Recommandeur

CLE = {"X-API-Key": "cle-de-test"}


@pytest.fixture(scope="session")
def modeles():
    p = lire_params()
    d = debut(p["mois_courant"])
    t = lire_tables()

    class Moitie:
        def predict_proba(self, x):
            import numpy as np
            return np.c_[1 - x.gout_genre, x.gout_genre]
    # photo d'un mois qui a des inscrits sans aucune lecture
    return (Recommandeur(p["reco"], p["cible"], 42, p["reglages"]["hybride_equilibre"]).entrainer(avant(t, d), d),
            ModelePartage(Moitie(), 0.5, Photo(t, d)))


@pytest.fixture
def api(modeles, monkeypatch, tmp_path):
    monkeypatch.setenv("API_KEY", CLE["X-API-Key"])
    import api.main as m
    monkeypatch.setattr(m, "charger", lambda: {"version_modele": 1})
    monkeypatch.setattr(m, "FICHIER_JOURNAL", tmp_path / "j.jsonl")
    m.passages.clear()
    m.etat.clear()
    m.etat.update(reco=modeles[0], partage=modeles[1], version=1, version_partage=1, tags={"methode": "x"}, charge_a="")
    with TestClient(m.app) as c:
        c.module = m
        yield c


def test_recommandations_utilisateur_actif(api, modeles):
    u = next(x for n, x in enumerate(modeles[0].utilisateurs) if not modeles[0].nouveau[n])
    r = api.get(f"/recommandations/{u}?k=7", headers=CLE)
    assert r.status_code == 200 and r.json()["profil"] == "actif" and len(r.json()["recommandations"]) == 7
    assert all(x["raison"] for x in r.json()["recommandations"])
    ligne = json.loads(api.module.FICHIER_JOURNAL.read_text(encoding="utf-8").splitlines()[-1])
    assert ligne["utilisateur_id"] == u and len(ligne["contenus"]) == 7 and ligne["version_modele"] == 1


def test_nouvel_utilisateur_et_inconnu(api, modeles):
    nouveaux = [x for n, x in enumerate(modeles[0].utilisateurs) if modeles[0].nouveau[n]]
    for u, profil in [(nouveaux[0], "nouveau"), ("U99999", "inconnu")]:
        r = api.get(f"/recommandations/{u}", headers=CLE).json()
        assert r["profil"] == profil and len(r["recommandations"]) == 10
    assert api.get("/amis-ecoutent/U99999", headers=CLE).json()["contenus"] == []


def test_suggestions_de_partage(api, modeles):
    r = api.get("/partage/suggestions", params={"utilisateur_id": "U00004", "contenu_id": modeles[0].contenus[0], "k": 3}, headers=CLE)
    p = [a["probabilite"] for a in r.json()["amis"]]
    assert r.status_code == 200 and 0 < len(p) <= 3 and p == sorted(p, reverse=True)


@pytest.mark.parametrize("entetes", [{}, {"X-API-Key": "mauvaise"}, {"X-API-Key": "clé-é".encode()}])
def test_401(api, entetes):
    assert api.get("/recommandations/U00001", headers=entetes).status_code == 401


@pytest.mark.parametrize("chemin", ["/recommandations/U00001?k=0", "/recommandations/U00001?k=51", "/recommandations/abc",
                                    "/recommandations/U00001?k=dix", "/partage/suggestions?utilisateur_id=U00001&contenu_id=X"])
def test_422(api, chemin):
    assert api.get(chemin, headers=CLE).status_code == 422


def test_429(api, monkeypatch):
    monkeypatch.setattr(api.module, "LIMITE", 5)
    codes = [api.get("/recommandations/U00001", headers=CLE).status_code for _ in range(7)]
    assert codes == [200] * 5 + [429] * 2
    assert api.get("/health").status_code == 200           # la sonde n'est jamais limitée


def test_503_tant_que_le_modele_manque(api):
    api.module.etat["reco"] = None
    assert api.get("/health").status_code == 503
    assert api.get("/recommandations/U00001", headers=CLE).status_code == 503
