"""Vérité de test et métriques, communes à tous les recommandeurs."""
import numpy as np
import pandas as pd

from src.commun import avant, debut, decaler


def verite(tables: dict, mois: str, cible: dict) -> tuple[pd.DataFrame, dict]:
    """Contenus appréciés pendant `mois`, jamais lus avant, par des utilisateurs déjà inscrits.

    Seuls les contenus en ligne avant le mois peuvent être recommandés : les autres sont comptés à part.
    """
    d, f = debut(mois), debut(decaler(mois, 1))
    i = tables["interactions"]
    passe = i[i.horodatage < d]
    m = i[(i.horodatage >= d) & (i.horodatage < f)]
    inscrits = set(tables["utilisateurs"][tables["utilisateurs"].date_inscription < d].utilisateur_id)
    m = m[m.utilisateur_id.isin(inscrits)]
    app = m[(m.taux_completion >= cible["seuil_completion"]) | (m.aime == 1)]
    paires = app[["utilisateur_id", "contenu_id"]].drop_duplicates()
    paires = paires.merge(passe[["utilisateur_id", "contenu_id"]].drop_duplicates(), how="left", indicator=True)
    deja = int((paires._merge == "both").sum())
    paires = paires[paires._merge == "left_only"].drop(columns="_merge")
    en_ligne = set(tables["contenus"][tables["contenus"].date_ajout < d].contenu_id)
    ok = paires.contenu_id.isin(en_ligne)
    v = paires[ok].sort_values(["utilisateur_id", "contenu_id"]).reset_index(drop=True)
    infos = {"mois": mois, "historique_debut": str(passe.horodatage.min()), "historique_fin": str(passe.horodatage.max()),
             "test_debut": str(m.horodatage.min()), "test_fin": str(m.horodatage.max()),
             "utilisateurs_actifs": int(m.utilisateur_id.nunique()), "utilisateurs": int(v.utilisateur_id.nunique()),
             "contenus": int(v.contenu_id.nunique()), "paires": len(v),
             "moyenne_par_utilisateur": round(len(v) / max(v.utilisateur_id.nunique(), 1), 2),
             "paires_deja_lues_ecartees": deja, "paires_publiees_pendant_le_mois_ecartees": int((~ok).sum())}
    return v, infos


def mesurer(modele, v: pd.DataFrame, utilisateurs: pd.DataFrame, mois: str, p: dict) -> dict:
    """Recall@K, Precision@k, NDCG@k et couverture, pour tous puis pour les inscrits récents."""
    kr, kp = p["k_recall"], p["k_precision"]
    par_u = v.groupby("utilisateur_id").contenu_id.apply(set)
    par_u = par_u[[u in modele.pos_u for u in par_u.index]]
    lignes = np.array([modele.pos_u[u] for u in par_u.index])
    top = modele.premiers(modele.scores(lignes), kr)
    touche = np.array([[c in vrai for c in modele.contenus[t]] for t, vrai in zip(top, par_u)], dtype=float)
    n = np.array([len(x) for x in par_u])
    gain = 1 / np.log2(np.arange(kp) + 2)
    ideal = np.array([gain[:min(x, kp)].sum() for x in n])
    par_utilisateur = pd.DataFrame({
        f"recall_{kr}": touche.sum(1) / n, f"precision_{kp}": touche[:, :kp].mean(1),
        f"ndcg_{kp}": (touche[:, :kp] * gain).sum(1) / ideal}, index=par_u.index)
    inscription = utilisateurs.set_index("utilisateur_id").date_inscription.reindex(par_u.index)
    recent = (inscription >= debut(mois) - pd.Timedelta(days=p["jours_recent"])).to_numpy()
    res = {k: float(x) for k, x in par_utilisateur.mean().items()}
    res["couverture"] = len(np.unique(top)) / len(modele.contenus)
    res.update({f"{k}_recents": float(x) for k, x in par_utilisateur[recent].mean().items()})
    res["couverture_recents"] = len(np.unique(top[recent])) / len(modele.contenus)
    res["nb_utilisateurs"], res["nb_recents"] = len(par_u), int(recent.sum())
    return {k: round(x, 5) if isinstance(x, float) else x for k, x in res.items()}
