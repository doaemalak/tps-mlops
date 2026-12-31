"""Table d'apprentissage du modèle d'ouverture -> data/prepared/partages.csv"""
from src.commun import PREPARE, lire_params, lire_tables
from src.partages import table_apprentissage

if __name__ == "__main__":
    p = lire_params()
    x = table_apprentissage(lire_tables(), p["partage"]["premier_mois"], p["mois_courant"])
    x.round(6).to_csv(PREPARE / "partages.csv", index=False, lineterminator="\n")
    print(x.groupby("mois").ouvert.agg(["size", "mean"]).round(3).to_string())
