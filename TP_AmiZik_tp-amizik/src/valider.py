"""Contrôle de qualité : compte chaque défaut, le corrige, et arrête le pipeline si un seuil est dépassé.

Entrée data/raw/ -> sorties data/prepared/propre/ et rapports/validation.json
"""
import sys

import pandas as pd

from src.commun import BRUT, PROPRE, RAPPORTS, ecrire_json, lire_params, lire_tables

TRAITEMENTS = {
    "doublons": "supprimer (même evenement_id, ligne identique) : sinon la lecture compte deux fois",
    "duree_impossible": "corriger : durée saisie 10 fois trop grande, divisée par 10 ; sinon plafonnée à la durée du contenu",
    "taux_manquant": "corriger : recalculé = duree_ecoute_s / duree_s",
    "identifiant_inconnu": "supprimer : ni profil ni catalogue à rattacher",
    "avant_mise_en_ligne": "supprimer : lecture impossible, et fuite du futur",
    "avant_inscription": "supprimer : lecture impossible",
    "valeur_hors_domaine": "supprimer : taux hors [0, 1] ou « J'aime » différent de 0/1",
}


def nettoyer(t: dict, p: dict) -> tuple[dict, pd.DataFrame]:
    """Rend les tables propres et une ligne par interaction brute avec ses défauts."""
    i = t["interactions"].reset_index(drop=True)
    j = i.merge(t["contenus"][["contenu_id", "duree_s", "date_ajout"]], on="contenu_id", how="left") \
         .merge(t["utilisateurs"][["utilisateur_id", "date_inscription"]], on="utilisateur_id", how="left")
    jour = j.horodatage.dt.normalize()
    connus = set(t["utilisateurs"].utilisateur_id)
    d = pd.DataFrame({
        "doublons": j.duplicated("evenement_id"),
        "duree_impossible": j.duree_ecoute_s > j.duree_s,
        "taux_manquant": j.taux_completion.isna(),
        "identifiant_inconnu": j.duree_s.isna() | j.date_inscription.isna()
        | (j.ami_source_id.notna() & ~j.ami_source_id.isin(connus)),
        "avant_mise_en_ligne": jour < j.date_ajout,
        "avant_inscription": jour < j.date_inscription,
        "valeur_hors_domaine": (j.taux_completion.notna() & ~j.taux_completion.between(0, 1)) | ~j.aime.isin([0, 1]),
    })
    f = p["corriger_facteur_duree"]
    duree = j.duree_ecoute_s.astype(float)
    trop = d.duree_impossible
    duree[trop] = duree[trop] / f
    duree = duree.clip(upper=j.duree_s)
    i["duree_ecoute_s"] = duree.round().fillna(0).astype(int)
    i["taux_completion"] = i.taux_completion.fillna((duree / j.duree_s).round(3)).clip(0, 1)
    a_supprimer = d[["doublons", "identifiant_inconnu", "avant_mise_en_ligne", "avant_inscription",
                     "valeur_hors_domaine"]].any(axis=1)
    d["mois"] = i.horodatage.dt.strftime("%Y-%m")
    propre = dict(t, interactions=i[~a_supprimer])
    # les partages subissent les mêmes contrôles d'identité et de dates
    s = t["partages"]
    ajout = s.contenu_id.map(t["contenus"].set_index("contenu_id").date_ajout)
    ok = (~s.duplicated("partage_id") & s.emetteur_id.isin(connus) & s.destinataire_id.isin(connus)
          & (s.horodatage.dt.normalize() >= ajout) & s.ouvert.isin([0, 1]))
    propre["partages"] = s[ok]
    return propre, d


def main() -> int:
    p = lire_params()["validation"]
    brut = lire_tables(BRUT)
    propre, d = nettoyer(brut, p)
    n = len(d)
    rapport = {"mois_max": d.mois.max(), "interactions_brutes": n, "interactions_propres": len(propre["interactions"]),
               "partages_bruts": len(brut["partages"]), "partages_propres": len(propre["partages"]),
               "interets_non_declares": int(brut["utilisateurs"].centres_interet_declares.isna().sum()),
               "defauts": {}}
    mauvais = []
    # le seuil s'applique au total ET au dernier mois : un mois abîmé ne doit pas se noyer dans l'historique
    dernier = d[d.mois == d.mois.max()]
    for nom, seuil in p["seuils"].items():
        part, part_m = d[nom].mean(), dernier[nom].mean()
        ok = max(part, part_m) <= seuil
        rapport["defauts"][nom] = {"nombre": int(d[nom].sum()), "part": round(part, 5),
                                   "part_dernier_mois": round(part_m, 5), "seuil": seuil, "conforme": bool(ok),
                                   "traitement": TRAITEMENTS[nom]}
        if not ok:
            mauvais.append(nom)
    rapport["conforme"] = not mauvais
    ecrire_json(RAPPORTS / "validation.json", rapport)
    for nom, r in rapport["defauts"].items():
        print(f"{nom:22s} {r['nombre']:6d}  {r['part']:.3%} (seuil {r['seuil']:.1%})")
    if mauvais:
        print("ARRÊT : seuil dépassé pour", ", ".join(mauvais), file=sys.stderr)
        return 1
    PROPRE.mkdir(parents=True, exist_ok=True)
    for nom, table in propre.items():
        table.to_csv(PROPRE / f"{nom}.csv", index=False, lineterminator="\n")
    print(f"{n} lectures reçues, {len(propre['interactions'])} gardées -> {PROPRE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
