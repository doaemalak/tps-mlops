"""Explications SHAP du modèle d'ouverture -> rapports/shap_*.png et rapports/shap.json"""
import joblib
import matplotlib
import numpy as np
import pandas as pd
import shap

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from src.commun import PREPARE, RACINE, RAPPORTS, ecrire_json, lire_params  # noqa: E402
from src.partages import CONTENU, RELATION, VARIABLES  # noqa: E402

if __name__ == "__main__":
    p = lire_params()
    d = pd.read_csv(PREPARE / "partages.csv")
    x = d[d.mois == p["mois_courant"]].reset_index(drop=True)
    m = joblib.load(RACINE / "models" / "partage.joblib")["classifieur"]
    e = shap.TreeExplainer(m)(x[VARIABLES])
    if e.values.ndim == 3:                      # une couche par classe : on garde « ouvert »
        e = e[:, :, 1]
    imp = pd.Series(np.abs(e.values).mean(0), index=VARIABLES).sort_values(ascending=False)
    shap.plots.beeswarm(e, max_display=10, show=False)
    plt.title("Ce qui pousse un ami à ouvrir un partage")
    plt.savefig(RAPPORTS / "shap_global.png", dpi=130, bbox_inches="tight")
    plt.close()
    proba = m.predict_proba(x[VARIABLES])[:, 1]
    n = int(np.argmax(proba))
    shap.plots.waterfall(e[n], max_display=9, show=False)
    plt.title(f"Partage {x.partage_id[n]} : probabilité {proba[n]:.2f}")
    plt.savefig(RAPPORTS / "shap_local.png", dpi=130, bbox_inches="tight")
    plt.close()
    ecrire_json(RAPPORTS / "shap.json", {
        "importance_moyenne_absolue": imp.round(5).to_dict(), "part_contenu": round(float(imp[CONTENU].sum() / imp.sum()), 3),
        "part_relation": round(float(imp[RELATION].sum() / imp.sum()), 3),
        "exemple": {"partage_id": x.partage_id[n], "probabilite": round(float(proba[n]), 3), "ouvert": int(x.ouvert[n]),
                    "contributions": pd.Series(e.values[n], index=VARIABLES).sort_values(key=abs, ascending=False)
                    .head(5).round(4).to_dict()}})
    print((RAPPORTS / "shap.json").read_text(encoding="utf-8"))
