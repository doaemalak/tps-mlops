"""Réapprend le modèle d'ouverture figé par FLAML et le compare aux références, sur le mois de test.

Sorties : models/partage.joblib (appris avant le mois de test) et rapports/partage.json
"""
import json

import joblib
import numpy as np
import pandas as pd
from flaml.automl.model import (ExtraTreesEstimator, LGBMEstimator, LRL1Classifier, RandomForestEstimator,
                                XGBoostSklearnEstimator)
from sklearn.inspection import permutation_importance
from sklearn.metrics import f1_score, precision_score, recall_score, roc_auc_score

from src.commun import PREPARE, RACINE, RAPPORTS, decaler, ecrire_json, lire_params
from src.partages import CONTENU, RELATION, VARIABLES

FAMILLES = {"lgbm": LGBMEstimator, "xgboost": XGBoostSklearnEstimator, "rf": RandomForestEstimator,
            "extra_tree": ExtraTreesEstimator, "lrl1": LRL1Classifier}


def apprendre(d: pd.DataFrame, graine: int):
    f = json.loads((RAPPORTS / "flaml.json").read_text(encoding="utf-8"))
    reglages = {k: v for k, v in f["reglages"].items() if k != "FLAML_sample_size"}
    e = FAMILLES[f["famille"]](task="binary", n_jobs=1, **reglages)
    m = e.estimator_class(**{**e.params, "random_state": graine})
    if f["famille"] == "lrl1":
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
        m = make_pipeline(StandardScaler(), m)
    return m.fit(d[VARIABLES], d.ouvert)


def choisir_seuil(y, proba) -> float:
    grille = np.arange(0.2, 0.71, 0.01)
    return round(float(grille[int(np.argmax([f1_score(y, proba >= s) for s in grille]))]), 2)


def main() -> None:
    p = lire_params()
    mois = p["mois_courant"]
    val = decaler(mois, -1)
    d = pd.read_csv(PREPARE / "partages.csv")
    app, va, te = d[d.mois < val], d[d.mois == val], d[d.mois == mois]
    seuil = choisir_seuil(va.ouvert, apprendre(app, p["graine"]).predict_proba(va[VARIABLES])[:, 1])
    m = apprendre(d[d.mois < mois], p["graine"])
    proba = m.predict_proba(te[VARIABLES])[:, 1]

    def scores(pred):
        return {"f1": round(f1_score(te.ouvert, pred), 5), "precision": round(precision_score(te.ouvert, pred), 5),
                "rappel": round(recall_score(te.ouvert, pred), 5), "part_predite_ouverte": round(float(np.mean(pred)), 5)}

    imp = permutation_importance(m, te[VARIABLES], te.ouvert, scoring="roc_auc", n_repeats=10, random_state=p["graine"])
    importance = pd.Series(imp.importances_mean, index=VARIABLES).sort_values(ascending=False).round(5)

    def auc_sans(groupe):
        """AUC quand on brouille ensemble toutes les variables d'un groupe."""
        x = te[VARIABLES].copy()
        x[groupe] = x[groupe].sample(frac=1, random_state=p["graine"]).to_numpy()
        return round(roc_auc_score(te.ouvert, m.predict_proba(x)[:, 1]), 5)

    res = {"mois_test": mois, "partages_test": len(te), "taux_ouverture_test": round(float(te.ouvert.mean()), 5),
           "seuil": seuil, "references": {"tous_ouverts": scores(np.ones(len(te), int)),
                                          "aime_ce_genre": scores((te.gout_relatif > 1).astype(int))},
           "modele": {**scores((proba >= seuil).astype(int)), "auc": round(roc_auc_score(te.ouvert, proba), 5)},
           "modele_seuil_0_5": scores((proba >= 0.5).astype(int)),
           "importance_permutation_auc": importance.to_dict(),
           "auc_relation_brouillee": auc_sans(RELATION), "auc_contenu_brouille": auc_sans(CONTENU)}
    joblib.dump({"classifieur": m, "seuil": seuil}, RACINE / "models" / "partage.joblib", compress=3)
    ecrire_json(RAPPORTS / "partage.json", res)
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
