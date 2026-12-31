"""Honnêteté de l'évaluation et exactitude des raisons, sur les vraies données préparées."""
import re

import numpy as np
import pandas as pd
import pytest

from src.commun import PREPARE, avant, debut, decaler, lire_params, lire_tables
from src.mesures import mesurer
from src.partages import Photo
from src.recommandeurs import LIBELLES, Recommandeur
from src.valider import nettoyer

P = lire_params()
D = debut(P["mois_courant"])


@pytest.fixture(scope="module")
def tables():
    return lire_tables()


@pytest.fixture(scope="module")
def modele(tables):
    return Recommandeur(P["reco"], P["cible"], P["graine"], P["reglages"]["hybride_equilibre"]).entrainer(avant(tables, D), D)


@pytest.fixture(scope="module")
def tops(modele):
    return modele.premiers(modele.scores(np.arange(len(modele.utilisateurs))), 20)


def test_historique_strictement_anterieur():
    i = pd.read_csv(PREPARE / "test" / "interactions.csv", parse_dates=["horodatage"])
    assert i.horodatage.max() < D
    assert pd.read_csv(PREPARE / "test" / "contenus.csv", parse_dates=["date_ajout"]).date_ajout.max() < D
    assert pd.read_csv(PREPARE / "test" / "amities.csv", parse_dates=["date_creation"]).date_creation.max() < D


def test_entrainement_refuse_le_futur(tables):
    with pytest.raises(AssertionError, match="fuite"):
        Recommandeur(P["reco"], P["cible"], 1, {}).entrainer(tables, D)


def test_changer_le_futur_ne_change_rien(tables, modele, tops):
    """Preuve directe : on vide le mois de test et la suite, les recommandations sont identiques."""
    t = dict(tables, interactions=tables["interactions"][tables["interactions"].horodatage < D],
             partages=tables["partages"][tables["partages"].horodatage < D])
    m = Recommandeur(P["reco"], P["cible"], P["graine"], P["reglages"]["hybride_equilibre"]).entrainer(avant(t, D), D)
    assert (m.premiers(m.scores(np.arange(len(m.utilisateurs))), 20) == tops).all()


def test_jamais_un_contenu_deja_lu_ni_a_venir(tables, modele, tops):
    i = tables["interactions"]
    lus = set(zip(i[i.horodatage < D].utilisateur_id, i[i.horodatage < D].contenu_id))
    ajout = tables["contenus"].set_index("contenu_id").date_ajout
    assert ajout[modele.contenus[np.unique(tops)]].max() < D
    assert not any((u, c) in lus for u, t in zip(modele.utilisateurs, tops) for c in modele.contenus[t])


def test_raisons_exactes(tables, modele):
    """Chaque raison est recalculée depuis les CSV, sans passer par le modèle."""
    t = avant(tables, D)
    i = t["interactions"].merge(t["contenus"][["contenu_id", "genre_categorie"]], on="contenu_id")
    a = t["amities"]
    tendances = set(i[i.horodatage >= D - pd.DateOffset(months=1)].contenu_id.value_counts().head(70).index)
    inverse = {v: k for k, v in LIBELLES.items()}
    verifiees = 0
    for u in modele.utilisateurs[::25]:
        amis = set(a[a.utilisateur_a == u].utilisateur_b) | set(a[a.utilisateur_b == u].utilisateur_a)
        miens = i[i.utilisateur_id == u]
        for r in modele.recommander(u, 10):
            x = i[(i.contenu_id == r["contenu_id"]) & i.utilisateur_id.isin(amis)]
            nombre = int(re.match(r"\d+", r["raison"]).group()) if re.match(r"\d+", r["raison"]) else 1
            if "aimé" in r["raison"]:
                assert x[x.aime == 1].utilisateur_id.nunique() == nombre
            elif "écouté" in r["raison"]:
                assert x[(x.aime == 1) | (x.taux_completion >= 0.6)].utilisateur_id.nunique() == nombre
            elif "genres favoris" in r["raison"]:
                nom = r["raison"].split(" : ")[1]
                assert inverse.get(nom, nom) in miens.genre_categorie.unique()
            elif "tendance" in r["raison"]:
                assert r["contenu_id"] in tendances
            verifiees += 1
    assert verifiees > 400


def test_mesures_sur_un_cas_calcule_a_la_main():
    class Faux:
        pos_u, contenus = {"U1": 0}, np.array(["A", "B", "C", "D"])
        scores = staticmethod(lambda lignes: np.array([[4.0, 3.0, 2.0, 1.0]]))
        premiers = staticmethod(Recommandeur.premiers)
    v = pd.DataFrame({"utilisateur_id": ["U1", "U1"], "contenu_id": ["A", "D"]})
    u = pd.DataFrame({"utilisateur_id": ["U1"], "date_inscription": [pd.Timestamp("2026-05-20")]})
    r = mesurer(Faux, v, u, "2026-06", {"k_recall": 2, "k_precision": 2, "jours_recent": 31})
    assert r["recall_2"] == 0.5 and r["precision_2"] == 0.5 and r["couverture"] == 0.5 and r["nb_recents"] == 1
    assert r["ndcg_2"] == pytest.approx(1 / (1 + 1 / np.log2(3)), abs=1e-4)


def test_nettoyage():
    i = pd.DataFrame({"evenement_id": ["E1", "E1", "E2", "E3"], "utilisateur_id": "U1", "contenu_id": "M1",
                      "horodatage": pd.Timestamp("2026-01-05"), "duree_ecoute_s": [100, 100, 1500, 60],
                      "taux_completion": [0.5, 0.5, 0.75, np.nan], "aime": 0, "ajout_playlist": 0, "partage": 0,
                      "source": "accueil", "ami_source_id": None})
    t = {"interactions": i, "contenus": pd.DataFrame({"contenu_id": ["M1"], "duree_s": [200], "date_ajout": [pd.Timestamp("2025-01-01")]}),
         "utilisateurs": pd.DataFrame({"utilisateur_id": ["U1"], "date_inscription": [pd.Timestamp("2025-01-01")]}),
         "partages": pd.DataFrame({"partage_id": [], "emetteur_id": [], "destinataire_id": [], "contenu_id": [],
                                   "horodatage": pd.to_datetime([]), "ouvert": []})}
    propre, d = nettoyer(t, P["validation"])
    assert d[["doublons", "duree_impossible", "taux_manquant"]].sum().tolist() == [1, 1, 1]
    assert propre["interactions"].duree_ecoute_s.tolist() == [100, 150, 60]
    assert propre["interactions"].taux_completion.tolist() == [0.5, 0.75, 0.3]


def test_partage_ouverture_inconnue_a_la_date_de_la_photo(tables):
    """Un partage ouvert après la photo y compte comme non ouvert : date_ouverture ne fuit pas."""
    s = tables["partages"]
    f = Photo(tables, D)
    connus = s[(s.horodatage < D) & (pd.to_datetime(s.date_ouverture) < D)]
    assert sum(o for _, o in f.recus.values()) == len(connus)
