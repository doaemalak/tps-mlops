"""Tables aplaties pour l'exploration dans Orange -> data/prepared/orange_*.csv et rapports/exploration.json"""
import pandas as pd

from src.commun import PREPARE, RAPPORTS, ecrire_json, lire_params, lire_tables
from src.partages import VARIABLES

if __name__ == "__main__":
    p, t = lire_params(), lire_tables()
    i = t["interactions"].merge(t["contenus"][["contenu_id", "type", "genre_categorie"]], on="contenu_id")
    i["mois"] = i.horodatage.dt.strftime("%Y-%m")
    i = i.rename(columns={"genre_categorie": "genre"})
    x = i[["mois", "source", "type", "genre", "taux_completion", "aime"]].copy()
    x["aime"] = x.aime.map({0: "non", 1: "oui"})
    x["mois"] = "m" + x.mois               # texte, pour qu'Orange y voie une catégorie
    x.to_csv(PREPARE / "orange_lectures.csv", index=False)
    s = i.groupby("source").agg(lectures=("aime", "size"), part_aime=("aime", "mean"),
                                taux_completion=("taux_completion", "mean")).round(4)
    s["part_lectures"] = (s.lectures / s.lectures.sum()).round(4)
    s.sort_values("part_aime", ascending=False).reset_index().to_csv(PREPARE / "orange_sources.csv", index=False)
    a = pd.concat([t["amities"].utilisateur_a, t["amities"].utilisateur_b]).value_counts()
    a = a.reindex(t["utilisateurs"].utilisateur_id).fillna(0).astype(int)
    a.rename("nb_amis").rename_axis("utilisateur_id").reset_index().to_csv(PREPARE / "orange_amis.csv", index=False)
    d = pd.read_csv(PREPARE / "partages.csv")
    colonnes = VARIABLES + ["ouvert"]
    d[d.mois < p["mois_courant"]][colonnes].to_csv(PREPARE / "orange_partages_avant.csv", index=False)
    d[d.mois == p["mois_courant"]][colonnes].to_csv(PREPARE / "orange_partages_test.csv", index=False)
    ecrire_json(RAPPORTS / "exploration.json", {
        "sources": s.to_dict("index"), "genres": i.genre.value_counts(normalize=True).round(4).to_dict(),
        "lectures_par_mois": i.groupby("mois").size().to_dict(),
        "amis_par_utilisateur": {"mediane": float(a.median()), "moyenne": round(float(a.mean()), 1), "max": int(a.max()),
                                 "sans_ami": int((a == 0).sum())}})
    print((RAPPORTS / "exploration.json").read_text(encoding="utf-8"))
