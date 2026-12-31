"""Question C3 : que mesurerait-on avec un découpage au hasard ? -> rapports/fuite_aleatoire.json

Même volume de test que le mois de test, mais tiré au hasard dans toutes les lectures : le modèle
apprend alors sur des lectures postérieures à celles qu'il doit prédire.
Seconde mesure, à vérité identique : une moitié (au hasard) du mois de test à retrouver, avec un
apprentissage arrêté avant le mois, puis avec un apprentissage qui voit l'autre moitié du mois.
"""
import pandas as pd

from src.commun import RAPPORTS, avant, debut, decaler, ecrire_json, lire_params, lire_tables
from src.mesures import mesurer
from src.recommandeurs import Recommandeur


def main() -> None:
    p = lire_params()
    mois, fin = p["mois_courant"], debut(decaler(p["mois_courant"], 1))
    t = avant(lire_tables(), fin)
    i = t["interactions"]
    n_test = int((i.horodatage >= debut(mois)).sum())
    test = i.sample(n_test, random_state=p["graine"])
    app = i.drop(test.index)
    t0, t = t, dict(t, interactions=app)
    vrai = test[(test.taux_completion >= p["cible"]["seuil_completion"]) | (test.aime == 1)]
    paires = vrai[["utilisateur_id", "contenu_id"]].drop_duplicates()
    paires = paires.merge(app[["utilisateur_id", "contenu_id"]].drop_duplicates(), how="left", indicator=True)
    paires = paires[paires._merge == "left_only"].drop(columns="_merge")
    m = Recommandeur(p["reco"], p["cible"], p["graine"], {}).entrainer(t, fin)
    res = {n: mesurer(m.avec(n, w), paires, t["utilisateurs"], mois, p["evaluation"]) for n, w in p["reglages"].items()}
    futur = test.merge(app.groupby("utilisateur_id").horodatage.max().rename("dernier"), on="utilisateur_id")
    juin = i[i.horodatage >= debut(mois)]
    cachee = juin.sample(frac=0.5, random_state=p["graine"])
    passe, vu = avant(t0, debut(mois)), i.drop(cachee.index)
    v = cachee[(cachee.taux_completion >= p["cible"]["seuil_completion"]) | (cachee.aime == 1)]
    v = v[["utilisateur_id", "contenu_id"]].drop_duplicates()
    v = v.merge(vu[["utilisateur_id", "contenu_id"]].drop_duplicates(), how="left", indicator=True)
    v = v[(v._merge == "left_only") & v.contenu_id.isin(passe["contenus"].contenu_id)
          & v.utilisateur_id.isin(passe["utilisateurs"].utilisateur_id)].drop(columns="_merge")
    propre = Recommandeur(p["reco"], p["cible"], p["graine"], {}).entrainer(passe, debut(mois))
    fuite = Recommandeur(p["reco"], p["cible"], p["graine"], {}).entrainer(dict(t0, interactions=vu), fin)
    rk = f"recall_{p['evaluation']['k_recall']}"
    meme = {n: {"sans_futur": mesurer(propre.avec(n, w), v, t["utilisateurs"], mois, p["evaluation"])[rk],
                "avec_futur": mesurer(fuite.avec(n, w), v, t["utilisateurs"], mois, p["evaluation"])[rk]}
            for n, w in p["reglages"].items()}
    ecrire_json(RAPPORTS / "fuite_aleatoire.json", {
        "lectures_test": n_test, "part_test_avec_futur_dans_apprentissage": round(float((futur.dernier > futur.horodatage).mean()), 4),
        "recall_20": {n: r[rk] for n, r in res.items()}, "meme_verite_recall_20": meme})
    print((RAPPORTS / "fuite_aleatoire.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
