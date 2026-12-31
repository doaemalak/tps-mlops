"""Prédire l'ouverture d'un partage : variables connues à l'envoi, entraînement, modèle servi.

Les variables d'un partage envoyé pendant le mois m viennent d'une photo de la base au 1er du mois m :
`date_ouverture` et tout ce qui suit l'envoi restent hors de portée, et l'API calcule exactement pareil.
"""
import numpy as np
import pandas as pd

from src.commun import avant, debut, decaler

VARIABLES = ["gout_genre", "gout_relatif", "completion_genre", "deja_lu", "popularite", "est_video", "duree_s",
             "partages_paire", "ouverts_paire", "taux_paire", "taux_destinataire", "taux_emetteur", "amis_communs",
             "anciennete_jours", "nb_amis_destinataire", "lectures_destinataire", "heure", "week_end"]
RELATION = ["partages_paire", "ouverts_paire", "taux_paire", "taux_destinataire", "taux_emetteur", "amis_communs",
            "anciennete_jours", "nb_amis_destinataire"]
CONTENU = ["gout_genre", "gout_relatif", "completion_genre", "deja_lu", "popularite", "est_video", "duree_s"]


class Photo:
    """Résumé de la base à une date : tout ce qu'il faut pour calculer les variables d'un partage."""

    def __init__(self, t: dict, limite: pd.Timestamp):
        t = avant(t, limite)
        self.limite = limite
        i = t["interactions"].merge(t["contenus"][["contenu_id", "genre_categorie"]], on="contenu_id")
        g = i.groupby(["utilisateur_id", "genre_categorie"]).taux_completion.agg(["size", "mean"])
        self.lectures = i.groupby("utilisateur_id").size().to_dict()
        self.part = {k: v / self.lectures[k[0]] for k, v in g["size"].items()}
        self.completion = g["mean"].to_dict()
        self.part_globale = (i.genre_categorie.value_counts(normalize=True)).to_dict()
        self.vus = set(zip(i.utilisateur_id, i.contenu_id))
        mois = i[i.horodatage >= limite - pd.DateOffset(months=1)].contenu_id.value_counts()
        self.pop = (mois / max(mois.max(), 1)).to_dict() if len(mois) else {}
        s = t["partages"].copy()
        s["ouvert"] = ((s.ouvert == 1) & (pd.to_datetime(s.date_ouverture) < limite)).astype(int)
        self.moyenne = float(s.ouvert.mean()) if len(s) else 0.5
        paire = s.groupby([s[["emetteur_id", "destinataire_id"]].min(axis=1),
                           s[["emetteur_id", "destinataire_id"]].max(axis=1)]).ouvert.agg(["size", "sum"])
        self.paire = {k: (int(n), int(o)) for k, n, o in zip(paire.index, paire["size"], paire["sum"])}
        self.recus = {k: (int(n), int(o)) for k, n, o in s.groupby("destinataire_id").ouvert.agg(["size", "sum"]).itertuples()}
        self.envoyes = {k: (int(n), int(o)) for k, n, o in s.groupby("emetteur_id").ouvert.agg(["size", "sum"]).itertuples()}
        self.voisins: dict[str, set] = {}
        self.lien = {}
        for a, b, d in zip(t["amities"].utilisateur_a, t["amities"].utilisateur_b, t["amities"].date_creation):
            self.voisins.setdefault(a, set()).add(b)
            self.voisins.setdefault(b, set()).add(a)
            self.lien[(a, b)] = d
        c = t["contenus"]
        self.contenus = {r.contenu_id: (r.genre_categorie, r.type, r.duree_s) for r in c.itertuples()}

    def _taux(self, n_o, m=5):
        n, o = n_o
        return (o + m * self.moyenne) / (n + m)

    def variables(self, partages: pd.DataFrame, contenus=None, liens=None) -> pd.DataFrame:
        """`contenus` et `liens` complètent la photo pour ce qui est né dans le mois mais avant l'envoi."""
        contenus, liens = contenus or self.contenus, liens or self.lien
        lignes = []
        for e, d, c, h in zip(partages.emetteur_id, partages.destinataire_id, partages.contenu_id, partages.horodatage):
            genre, type_, duree = contenus[c]
            p = (min(e, d), max(e, d))
            np_, op = self.paire.get(p, (0, 0))
            part, glob = self.part.get((d, genre), 0.0), self.part_globale.get(genre, 0.0)
            ve, vd = self.voisins.get(e, set()), self.voisins.get(d, set())
            lignes.append((part, part / glob if glob else 0.0, self.completion.get((d, genre), 0.0), float((d, c) in self.vus),
                           self.pop.get(c, 0.0), float(type_ == "video"), duree, np_, op, self._taux((np_, op)),
                           self._taux(self.recus.get(d, (0, 0))), self._taux(self.envoyes.get(e, (0, 0))), len(ve & vd),
                           max((h - liens[p]).days, 0) if p in liens else 0, len(vd), self.lectures.get(d, 0),
                           h.hour, float(h.dayofweek >= 5)))
        return pd.DataFrame(lignes, columns=VARIABLES, index=partages.index).astype(float)


def table_apprentissage(t: dict, premier_mois: str, dernier_mois: str) -> pd.DataFrame:
    """Une ligne par partage, du premier au dernier mois inclus."""
    contenus = {r.contenu_id: (r.genre_categorie, r.type, r.duree_s) for r in t["contenus"].itertuples()}
    liens = {(r.utilisateur_a, r.utilisateur_b): r.date_creation for r in t["amities"].itertuples()}
    blocs, m = [], premier_mois
    while m <= dernier_mois:
        s = t["partages"]
        s = s[(s.horodatage >= debut(m)) & (s.horodatage < debut(decaler(m, 1)))]
        x = Photo(t, debut(m)).variables(s, contenus, liens)
        blocs.append(x.assign(partage_id=s.partage_id, mois=m, ouvert=s.ouvert))
        m = decaler(m, 1)
    return pd.concat(blocs, ignore_index=True)


class ModelePartage:
    """Classifieur + photo : reçoit un contenu et un utilisateur, classe ses amis."""

    def __init__(self, classifieur, seuil: float, photo: Photo):
        self.classifieur, self.seuil, self.photo = classifieur, seuil, photo

    def probabilites(self, x: pd.DataFrame) -> np.ndarray:
        return self.classifieur.predict_proba(x[VARIABLES])[:, 1]

    def suggerer(self, utilisateur_id: str, contenu_id: str, k: int, quand: pd.Timestamp) -> list[dict]:
        amis = sorted(self.photo.voisins.get(utilisateur_id, ()))
        if contenu_id not in self.photo.contenus or not amis:
            return []
        s = pd.DataFrame({"emetteur_id": utilisateur_id, "destinataire_id": amis, "contenu_id": contenu_id, "horodatage": quand})
        x = self.photo.variables(s)
        s["probabilite"], s["deja_lu"] = self.probabilites(x), x.deja_lu
        s = s[s.deja_lu == 0].sort_values(["probabilite", "destinataire_id"], ascending=[False, True]).head(k)
        return [{"ami_id": r.destinataire_id, "probabilite": round(float(r.probabilite), 3),
                 "ouvrirait": bool(r.probabilite >= self.seuil)} for r in s.itertuples()]
