"""Applique la règle de promotion pour le mois courant, puis enregistre les versions.

1. le champion en place (appris avant M) est mesuré sur M ;
2. le challenger = le meilleur réglage du mois de validation M-1, autre que celui du champion, appris avant M ;
3. challenger promu si Recall@20 >= popularité + marge ET >= champion, sur M ;
4. la méthode gagnante est réapprise avec M inclus : c'est elle qui sert le mois suivant.
"""
import json

import joblib
import pandas as pd

from src import registre, suivi
from src.commun import PREPARE, RACINE, RAPPORTS, avant, debut, decaler, ecrire_json, lire_params, lire_tables
from src.entrainer_partage import apprendre
from src.mesures import mesurer
from src.partages import ModelePartage, Photo
from src.recommandeurs import Recommandeur

HISTORIQUE = RAPPORTS / "historique_mensuel.json"


def lire_historique() -> list:
    return json.loads(HISTORIQUE.read_text(encoding="utf-8")) if HISTORIQUE.exists() else []


def main() -> dict:
    p = lire_params()
    ev, mois, reglages = p["evaluation"], p["mois_courant"], p["reglages"]
    if any(h["mois"] == mois for h in lire_historique()):
        raise SystemExit(f"{mois} est déjà traité : rien n'est enregistré une seconde fois")
    decision = f"recall_{ev['k_recall']}"
    r = json.loads((RAPPORTS / "metriques.json").read_text(encoding="utf-8"))
    assert r["mois_test"] == mois, "metriques.json ne correspond pas au mois courant : lancer dvc repro"
    res, seuil = r["resultats"], r["seuil_promotion"]
    v = pd.read_csv(PREPARE / "test" / "verite.csv")
    u = pd.read_csv(PREPARE / "test" / "utilisateurs.csv", parse_dates=["date_inscription"])
    etiq = suivi.etiquettes(mois)

    en_place = registre.champion(p)
    m_champion = None
    if en_place:
        modele, version, tags = en_place
        assert modele.limite == debut(mois), f"le champion a été appris avant {modele.limite}, attendu {debut(mois)}"
        m_champion = mesurer(modele, v, u, mois, ev)
    exclus = {"popularite", modele.nom if en_place else None}
    choix = max((n for n in reglages if n not in exclus), key=lambda n: res[n]["validation"][decision])
    m_challenger = res[choix]["test"]
    passe = m_challenger[decision] >= seuil
    bat = m_champion is None or m_challenger[decision] >= m_champion[decision]
    promu = passe and bat
    verdict = "promu" if promu else "rejete"

    appris = joblib.load(RACINE / "models" / "signaux_test.joblib").avec(choix, reglages[choix])
    v_challenger = registre.enregistrer(
        p, appris, "reco", f"challenger-{choix}-{mois}", {"methode": choix, "poids": json.dumps(reglages[choix])},
        m_challenger, {**etiq, "role": "challenger", "verdict": verdict, "mois_teste": mois,
                       "appris_avant": str(debut(mois).date())}, "challenger")

    if not promu and not en_place:
        raise SystemExit("aucun champion et le challenger ne passe pas la règle : rien à servir")
    gagnant, poids = (choix, reglages[choix]) if promu else (modele.nom, modele.poids)
    fin = debut(decaler(mois, 1))
    t = lire_tables()
    final = Recommandeur(p["reco"], p["cible"], p["graine"], poids, gagnant).entrainer(avant(t, fin), fin)
    mesures_mois = m_challenger if promu else m_champion
    v_champion = registre.enregistrer(
        p, final, "reco", f"champion-{gagnant}-{mois}", {"methode": gagnant, "poids": json.dumps(poids)},
        {f"{k}_avant_reentrainement": x for k, x in mesures_mois.items()},
        {**etiq, "role": "champion", "verdict": "nouvelle_methode" if promu else "methode_conservee",
         "mois_teste": mois, "appris_avant": str(fin.date())}, "champion")

    # le modèle d'ouverture suit le même rythme : figé par FLAML, réappris avec M inclus
    d = pd.read_csv(PREPARE / "partages.csv")
    partage = json.loads((RAPPORTS / "partage.json").read_text(encoding="utf-8"))
    famille = json.loads((RAPPORTS / "flaml.json").read_text(encoding="utf-8"))["famille"]
    v_partage = registre.enregistrer(
        p, ModelePartage(apprendre(d, p["graine"]), partage["seuil"], Photo(t, fin)), "partage",
        f"partage-{mois}", {"famille": famille, "seuil": partage["seuil"]},
        {k: x for k, x in partage["modele"].items()},
        {**etiq, "mois_teste": mois, "appris_avant": str(fin.date())}, "champion")

    ligne = {"mois": mois, "popularite": res["popularite"]["test"][decision], "seuil": seuil,
             "champion_methode": modele.nom if en_place else None, "champion_version": version if en_place else None,
             "champion": m_champion[decision] if m_champion else None,
             "champion_recents": m_champion[f"{decision}_recents"] if m_champion else None,
             "challenger_methode": choix, "challenger_version": v_challenger, "challenger": m_challenger[decision],
             "challenger_recents": m_challenger[f"{decision}_recents"],
             "verdict": verdict, "nouveau_champion_methode": gagnant, "nouveau_champion_version": v_champion,
             "couverture": mesures_mois["couverture"], "partage_version": v_partage, "partage_f1": partage["modele"]["f1"],
             "partage_f1_tous_ouverts": partage["references"]["tous_ouverts"]["f1"], **etiq}
    ecrire_json(HISTORIQUE, lire_historique() + [ligne])
    print(json.dumps(ligne, indent=1, ensure_ascii=False))
    return ligne


if __name__ == "__main__":
    main()
