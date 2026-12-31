"""Recherche FLAML du classifieur d'ouverture (à lancer à la main) -> rapports/flaml.json, suivi par Git.

La recherche dépend du temps machine : deux exécutions ne donnent pas toujours le même gagnant. On fige donc
la famille et les réglages trouvés, et le pipeline DVC (src/entrainer_partage.py) les réapprend à l'identique.
Validation : le mois qui précède le test. Le mois de test n'est jamais montré à FLAML.
"""
import time

import pandas as pd
from flaml import AutoML

from src import suivi
from src.commun import PREPARE, RACINE, RAPPORTS, decaler, ecrire_json, lire_params
from src.partages import VARIABLES


def main() -> None:
    p = lire_params()
    r, mois = p["partage"]["recherche"], p["mois_courant"]
    val = decaler(mois, -1)
    d = pd.read_csv(PREPARE / "partages.csv")
    app, va = d[d.mois < val], d[d.mois == val]
    a = AutoML()
    (RACINE / "logs").mkdir(exist_ok=True)
    t0 = time.time()
    a.fit(app[VARIABLES], app.ouvert, X_val=va[VARIABLES], y_val=va.ouvert, task="classification", metric=r["metrique"],
          time_budget=r["budget_s"], estimator_list=r["familles"], seed=p["graine"], n_jobs=4, verbose=0, log_type="all",
          log_file_name=str(RACINE / "logs" / "flaml.log"))
    res = {"famille": a.best_estimator, "reglages": a.best_config, "metrique": r["metrique"], "score_validation": round(1 - a.best_loss, 5),
           "budget_s": r["budget_s"], "duree_s": round(time.time() - t0, 1), "essais": sum('"record_id"' in x for x in open(RACINE / "logs" / "flaml.log", encoding="utf-8")),
           "temps_du_meilleur_s": round(a.time_to_find_best_model, 1), "mois_validation": val,
           "score_par_famille": {k: round(1 - v, 5) for k, v in a.best_loss_per_estimator.items() if v is not None and v < 1e9}}
    ecrire_json(RAPPORTS / "flaml.json", res)
    print((RAPPORTS / "flaml.json").read_text(encoding="utf-8"))
    if suivi.serveur_present():
        mlflow = suivi.client()
        mlflow.set_experiment(p["mlflow"]["experience"])
        with mlflow.start_run(run_name=f"flaml-recherche-{mois}"):
            mlflow.log_params({"famille": a.best_estimator, "budget_s": r["budget_s"], **a.best_config})
            mlflow.log_metric(f"{r['metrique']}_validation", res["score_validation"])
            mlflow.log_metrics({f"{r['metrique']}_validation_{k}": v for k, v in res["score_par_famille"].items()})
            mlflow.log_artifact(str(RAPPORTS / "flaml.json"))
            mlflow.set_tags({**suivi.etiquettes(mois), "etape": "automl"})


if __name__ == "__main__":
    main()
