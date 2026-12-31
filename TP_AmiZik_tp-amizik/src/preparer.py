"""Découpage temporel : pour le mois de test et le mois de validation qui le précède,
l'historique strictement antérieur et la vérité à retrouver.

Sorties : data/prepared/{validation,test}/ (tables d'historique + verite.csv) et rapports/decoupage.json
Le mois de validation sert à choisir le réglage ; le mois de test ne sert qu'à le juger.
"""
from src.commun import PREPARE, RAPPORTS, avant, debut, decaler, ecrire_json, lire_params, lire_tables
from src.mesures import verite


def main() -> None:
    p = lire_params()
    t = lire_tables()
    infos = {}
    for role, mois in {"validation": decaler(p["mois_courant"], -1), "test": p["mois_courant"]}.items():
        dossier = PREPARE / role
        dossier.mkdir(parents=True, exist_ok=True)
        v, infos[role] = verite(t, mois, p["cible"])
        v.to_csv(dossier / "verite.csv", index=False, lineterminator="\n")
        for nom, table in avant(t, debut(mois)).items():
            table.to_csv(dossier / f"{nom}.csv", index=False, lineterminator="\n")
        print(role, infos[role])
    ecrire_json(RAPPORTS / "decoupage.json", infos)


if __name__ == "__main__":
    main()
