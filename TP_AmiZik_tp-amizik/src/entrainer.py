"""Entraîne les quatre signaux sur l'historique de validation et sur celui de test -> models/signaux_*.joblib"""
import joblib

from src.commun import PREPARE, RACINE, debut, decaler, lire_params, lire_tables
from src.recommandeurs import Recommandeur


def main() -> None:
    p = lire_params()
    (RACINE / "models").mkdir(exist_ok=True)
    for role, mois in {"validation": decaler(p["mois_courant"], -1), "test": p["mois_courant"]}.items():
        m = Recommandeur(p["reco"], p["cible"], p["graine"], {}).entrainer(lire_tables(PREPARE / role), debut(mois))
        joblib.dump(m, RACINE / "models" / f"signaux_{role}.joblib", compress=3)
        print(f"{role} : {len(m.utilisateurs)} utilisateurs, {len(m.contenus)} contenus, avant {debut(mois):%d/%m/%Y}")


if __name__ == "__main__":
    main()
