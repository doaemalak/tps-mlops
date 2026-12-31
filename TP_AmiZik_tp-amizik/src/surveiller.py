"""Compare le mois courant aux trois mois précédents -> rapports/surveillance/<mois>.json"""
import numpy as np
import pandas as pd

from src.commun import RAPPORTS, debut, decaler, ecrire_json, lire_params, lire_tables


def psi(ref: pd.Series, cur: pd.Series) -> float:
    """Indice de stabilité entre deux répartitions (0 = identiques ; > 0,1 = à regarder ; > 0,25 = forte)."""
    c = ref.index.union(cur.index)
    a = ref.reindex(c).fillna(0).clip(lower=1e-4)
    b = cur.reindex(c).fillna(0).clip(lower=1e-4)
    return float(((b - a) * np.log(b / a)).sum())


def surveiller(t: dict, mois: str, s: dict) -> dict:
    d, f, ref = debut(mois), debut(decaler(mois, 1)), debut(decaler(mois, -3))
    i = t["interactions"].merge(t["contenus"][["contenu_id", "type", "genre_categorie"]], on="contenu_id")
    i["tranche_horaire"] = (i.horodatage.dt.hour // 4 * 4).astype(str) + "h"
    cur, avant_ = i[i.horodatage.between(d, f, inclusive="left")], i[i.horodatage.between(ref, d, inclusive="left")]
    alertes, repartitions, nouveautes = [], {}, {}
    for col in ["genre_categorie", "type", "source", "tranche_horaire"]:
        a, b = avant_[col].value_counts(normalize=True), cur[col].value_counts(normalize=True)
        v = round(psi(a, b), 4)
        ecart = (b.reindex(a.index.union(b.index)).fillna(0) - a.reindex(a.index.union(b.index)).fillna(0))
        fort = ecart.sort_values(key=abs, ascending=False).head(3).round(4).to_dict()
        repartitions[col] = {"psi": v, "plus_forts_ecarts": fort}
        if v >= s["psi_alerte"]:
            alertes.append(f"{col} : répartition modifiée (PSI {v:.2f}), surtout {next(iter(fort))}")
        deja = set(i[i.horodatage < d][col])
        neuf = sorted(set(cur[col]) - deja)
        if neuf:
            nouveautes[col] = neuf
            alertes.append(f"{col} : valeur jamais vue : {', '.join(neuf)} ({cur[col].isin(neuf).mean():.1%} des lectures)")
    # variations relatives, genre par genre, pour les genres qui comptent
    ga, gb = avant_.genre_categorie.value_counts(normalize=True), cur.genre_categorie.value_counts(normalize=True)
    for g in ga[ga >= 0.02].index:
        var = gb.get(g, 0) / ga[g] - 1
        if abs(var) >= s["variation_alerte"]:
            alertes.append(f"genre {g} : {ga[g]:.1%} -> {gb.get(g, 0):.1%} des lectures ({var:+.0%})")

    def indicateurs(lect, deb, fin, n):
        u, c, p = t["utilisateurs"], t["contenus"], t["partages"]
        p = p[p.horodatage.between(deb, fin, inclusive="left")]
        actifs = lect.groupby(lect.horodatage.dt.to_period("M")).utilisateur_id.nunique().sum()
        return {"lectures_par_actif": len(lect) / actifs, "taux_aime": lect.aime.mean(),
                "taux_completion": lect.taux_completion.mean(), "taux_partage": lect.partage.mean(),
                "partages_par_actif": len(p) / actifs, "taux_ouverture": p.ouvert.mean(),
                "nouveaux_utilisateurs": u.date_inscription.between(deb, fin, inclusive="left").sum() / n,
                "nouveaux_contenus": c.date_ajout.between(deb, fin, inclusive="left").sum() / n}

    a, b = indicateurs(avant_, ref, d, 3), indicateurs(cur, d, f, 1)
    compar = {}
    for k in a:
        var = b[k] / a[k] - 1
        compar[k] = {"trois_mois_avant": round(float(a[k]), 4), "mois": round(float(b[k]), 4), "variation": round(float(var), 4)}
        if abs(var) >= s["variation_alerte"]:
            alertes.append(f"{k} : {a[k]:.3g} -> {b[k]:.3g} ({var:+.0%})")
    return {"mois": mois, "alertes": alertes, "repartitions": repartitions, "nouveautes": nouveautes, "indicateurs": compar}


def main(mois: str | None = None) -> dict:
    p = lire_params()
    r = surveiller(lire_tables(), mois or p["mois_courant"], p["surveillance"])
    ecrire_json(RAPPORTS / "surveillance" / f"{r['mois']}.json", r)
    print(r["mois"], "|", " ; ".join(r["alertes"]) or "rien à signaler")
    return r


if __name__ == "__main__":
    import sys
    main(sys.argv[1] if len(sys.argv) > 1 else None)
