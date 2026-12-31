"""Mesure tous les réglages sur les mêmes mois, choisit sur la validation, juge sur le test.

Sorties : rapports/metriques.json, rapports/comparaison.csv ; un run MLflow par réglage si le serveur répond.
"""
import joblib
import pandas as pd

from src import suivi
from src.commun import PREPARE, RACINE, RAPPORTS, debut, decaler, ecrire_json, lire_params
from src.mesures import mesurer


def main() -> None:
    p = lire_params()
    ev, mois = p["evaluation"], p["mois_courant"]
    decision = f"recall_{ev['k_recall']}"
    roles = {"validation": decaler(mois, -1), "test": mois}
    resultats = {nom: {} for nom in p["reglages"]}
    for role, m in roles.items():
        modele = joblib.load(RACINE / "models" / f"signaux_{role}.joblib")
        v = pd.read_csv(PREPARE / role / "verite.csv")
        u = pd.read_csv(PREPARE / role / "utilisateurs.csv", parse_dates=["date_inscription"])
        for nom, poids in p["reglages"].items():
            resultats[nom][role] = mesurer(modele.avec(nom, poids), v, u, m, ev)
    seuil = resultats["popularite"]["test"][decision] + ev["marge"]
    candidats = [n for n in p["reglages"] if n != "popularite"]
    choisi = max(candidats, key=lambda n: resultats[n]["validation"][decision])
    for nom, r in resultats.items():
        r["verdict"] = ("reference" if nom == "popularite" else
                        "passe_le_seuil" if r["test"][decision] >= seuil else "rejete")
    sortie = {"mois_test": mois, "mois_validation": roles["validation"], "metrique": decision,
              "seuil_promotion": round(seuil, 5), "choisi_sur_validation": choisi, "resultats": resultats}
    ecrire_json(RAPPORTS / "metriques.json", sortie)
    tableau = pd.DataFrame([{"methode": n, "poids": " ".join(f"{k}={x}" for k, x in p["reglages"][n].items()),
                             f"{decision}_validation": r["validation"][decision], **r["test"], "verdict": r["verdict"],
                             "choisi": n == choisi} for n, r in resultats.items()])
    tableau.to_csv(RAPPORTS / "comparaison.csv", index=False, lineterminator="\n")
    print(tableau[["methode", f"{decision}_validation", decision, f"{decision}_recents", "couverture", "verdict", "choisi"]]
          .to_string(index=False))
    suivi.journaliser_reglages(p, sortie)


if __name__ == "__main__":
    main()
