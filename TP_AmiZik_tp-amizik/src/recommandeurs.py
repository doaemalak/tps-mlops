"""Les recommandeurs : popularité, amis, goûts, filtrage collaboratif, et leur somme pondérée (hybride).

Un seul objet, `Recommandeur`, entraîné sur la base « telle qu'elle était » avant une date limite.
Chaque signal donne un score par (utilisateur, contenu) ramené entre 0 et 1 ; les poids de params.yaml
les additionnent. Un contenu déjà lu, ou pas encore en ligne à la date limite, n'est jamais proposé.
"""
from __future__ import annotations

import copy

import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.decomposition import TruncatedSVD

SIGNAUX = ["popularite", "amis", "gouts", "collaboratif"]
LIBELLES = {"rap_marocain": "rap marocain", "pop_arabe": "pop arabe", "andalou_madih": "andalou et madih",
            "pop_internationale": "pop internationale", "rnb": "R&B", "rai": "raï", "amazigh": "la musique amazighe",
            "tech_tutoriel": "tutoriels tech", "voyage_vlog": "vlogs de voyage", "clip_musical": "clips musicaux",
            "culture_actualite": "culture et actualité", "education": "vidéos éducatives"}


def _par_ligne(m: np.ndarray) -> np.ndarray:
    """Ramène chaque ligne entre 0 et 1 (une ligne nulle reste nulle)."""
    haut = m.max(axis=1, keepdims=True)
    return np.divide(m, haut, out=np.zeros_like(m), where=haut > 0)


class Recommandeur:
    def __init__(self, reco: dict, cible: dict, graine: int, poids: dict[str, float], nom: str = "hybride"):
        self.reco, self.cible, self.graine, self.nom = reco, cible, graine, nom
        self.poids = {s: float(poids.get(s, 0)) for s in SIGNAUX}

    def avec(self, nom: str, poids: dict[str, float]) -> "Recommandeur":
        """Le même apprentissage, vu avec d'autres poids (les tables ne sont pas recopiées)."""
        autre = copy.copy(self)
        autre.nom, autre.poids = nom, {s: float(poids.get(s, 0)) for s in SIGNAUX}
        return autre

    # ------------------------------------------------------------------ apprentissage
    def entrainer(self, t: dict, limite: pd.Timestamp) -> "Recommandeur":
        """`t` : tables déjà coupées par commun.avant(tables, limite)."""
        r = self.reco
        i, c, u = t["interactions"], t["contenus"], t["utilisateurs"]
        assert i.horodatage.max() < limite and c.date_ajout.max() < limite, "fuite du futur"
        self.limite = limite
        self.utilisateurs = u.utilisateur_id.to_numpy()
        self.contenus = c.contenu_id.to_numpy()
        self.pos_u = {x: n for n, x in enumerate(self.utilisateurs)}
        self.pos_c = {x: n for n, x in enumerate(self.contenus)}
        nu, nc = len(self.utilisateurs), len(self.contenus)
        lu = i.utilisateur_id.map(self.pos_u).to_numpy()
        lc = i.contenu_id.map(self.pos_c).to_numpy()
        apprecie = ((i.taux_completion >= self.cible["seuil_completion"]) | (i.aime == 1)).to_numpy()
        note = (i.taux_completion + r["poids_aime"] * i.aime).to_numpy(dtype=float)
        age = ((limite - i.horodatage).dt.total_seconds() / 86400).to_numpy()

        def matrice(v, masque=slice(None)):
            return sparse.csr_matrix((v[masque], (lu[masque], lc[masque])), shape=(nu, nc))

        self.deja_lu = matrice(np.ones(len(i))).tocsr()
        self.deja_lu.data[:] = 1

        # popularité : lectures du mois précédent
        recent = (i.horodatage >= limite - pd.DateOffset(months=1)).to_numpy()
        self.lectures_mois = np.bincount(lc[recent], minlength=nc).astype(float)
        self.pop = self.lectures_mois / max(self.lectures_mois.max(), 1)
        self.rang_pop = pd.Series(-self.lectures_mois).rank(method="first").to_numpy()

        # amis : ce qu'ils ont apprécié récemment, pondéré par la force du lien
        a = t["amities"]
        x, y = a.utilisateur_a.map(self.pos_u).to_numpy(), a.utilisateur_b.map(self.pos_u).to_numpy()
        lien = sparse.csr_matrix((np.ones(2 * len(a)), (np.r_[x, y], np.r_[y, x])), shape=(nu, nu))
        self.amis = lien
        annees = ((limite - a.date_creation).dt.days / 365.25).to_numpy()
        anc = sparse.csr_matrix((np.r_[annees, annees], (np.r_[x, y], np.r_[y, x])), shape=(nu, nu))
        s = t["partages"][t["partages"].ouvert == 1]
        # une ouverture postérieure à la limite n'est pas encore connue
        s = s[pd.to_datetime(s.date_ouverture) < limite]
        e, d = s.emetteur_id.map(self.pos_u).to_numpy(), s.destinataire_id.map(self.pos_u).to_numpy()
        ouverts = sparse.csr_matrix((np.ones(2 * len(s)), (np.r_[e, d], np.r_[d, e])), shape=(nu, nu))
        ouverts.data = np.log1p(ouverts.data)
        communs = (lien @ lien).multiply(lien).tocsr()
        communs.data = np.log1p(communs.data)
        self.force = (lien + r["lien_partages"] * ouverts.multiply(lien) + r["lien_anciennete"] * anc
                      + r["lien_amis_communs"] * communs / np.log(20)).tocsr()
        decroit = 0.5 ** (age / r["demi_vie_amis_jours"])
        signal = matrice(note * decroit, apprecie)
        self.s_amis = (self.force @ signal).tocsr()
        # faits exacts, pour les raisons : amis ayant cliqué « J'aime », amis ayant apprécié
        aime = matrice(np.ones(len(i)), (i.aime == 1).to_numpy())
        aime.data[:] = 1
        app = matrice(np.ones(len(i)), apprecie)
        app.data[:] = 1
        self.nb_amis_aiment = (lien @ aime).tocsr()
        self.nb_amis_apprecient = (lien @ app).tocsr()

        # goûts : profil par genre, puis les contenus les mieux notés de ces genres
        self.genres = np.array(sorted(c.genre_categorie.unique()))
        pos_g = {g: n for n, g in enumerate(self.genres)}
        self.genre_c = c.genre_categorie.map(pos_g).to_numpy()
        lg = self.genre_c[lc]
        brut = np.zeros((nu, len(self.genres)))
        np.add.at(brut, (lu, lg), note)
        self.lectures_genre = np.zeros_like(brut)
        np.add.at(self.lectures_genre, (lu, lg), 1)
        a_priori = brut.sum(0) / brut.sum()
        self.interets = np.zeros_like(brut)
        for n, v in enumerate(u.centres_interet_declares.fillna("")):
            for g in v.split("|"):
                if g in pos_g:
                    self.interets[n, pos_g[g]] = 1
        self.profil = (brut + r["gouts_lissage"] * a_priori) / (brut.sum(1, keepdims=True) + r["gouts_lissage"])
        vues = np.bincount(lc, minlength=nc)
        moy = note.mean()
        qualite = (np.bincount(lc, weights=note, minlength=nc) + 10 * moy) / (vues + 10)
        self.qualite = qualite / qualite.max() * np.sqrt(self.pop)

        # filtrage collaboratif : factorisation de la matrice utilisateurs x contenus
        m = matrice(note).tocsr()
        m.data = np.log1p(m.data)
        k = min(r["facteurs"], min(m.shape) - 1)
        svd = TruncatedSVD(k, random_state=self.graine, n_iter=7)
        self.fu = svd.fit_transform(m).astype(np.float32)
        self.fc = svd.components_.T.astype(np.float32)
        # « J'aime » des sept derniers jours, pour la page « Tes amis écoutent »
        r7 = i[(i.aime == 1) & (i.horodatage >= limite - pd.Timedelta(days=7))]
        self.aimes_semaine = r7[["utilisateur_id", "contenu_id", "horodatage"]].reset_index(drop=True)
        self.nouveau = np.asarray(self.deja_lu.sum(1)).ravel() == 0
        self.a_des_amis = np.asarray(self.s_amis.sum(1)).ravel() > 0
        return self

    # ------------------------------------------------------------------ scores
    def signaux(self, lignes: np.ndarray) -> dict[str, np.ndarray]:
        lignes = np.asarray(lignes)
        n = len(lignes)
        return {"popularite": np.repeat(self.pop[None], n, 0),
                "amis": _par_ligne(self.s_amis[lignes].toarray()),
                "gouts": _par_ligne(self.profil[lignes][:, self.genre_c] * self.qualite),
                "collaboratif": _par_ligne(np.clip(self.fu[lignes] @ self.fc.T, 0, None).astype(float))}

    def contributions(self, lignes: np.ndarray) -> dict[str, np.ndarray]:
        """Part de chaque signal dans le score ; règle de repli pour qui n'a encore rien lu."""
        s = self.signaux(lignes)
        c = {k: self.poids[k] * s[k] for k in SIGNAUX}
        if self.nom != "popularite":
            for n, u in enumerate(lignes):
                if not self.nouveau[u]:
                    continue
                for k in SIGNAUX:
                    c[k][n] = 0
                if self.a_des_amis[u]:
                    c["amis"][n] = s["amis"][n]
                elif self.interets[u].any():
                    c["gouts"][n] = self.interets[u][self.genre_c] * self.qualite
                c["popularite"][n] = 0.01 * self.pop       # départage et complète la liste
        return c

    def scores(self, lignes: np.ndarray) -> np.ndarray:
        s = sum(self.contributions(lignes).values()) + 1e-6 * self.pop
        s[self.deja_lu[lignes].toarray() > 0] = -np.inf
        return s

    @staticmethod
    def premiers(s: np.ndarray, k: int) -> np.ndarray:
        """Indices des k meilleurs scores, tri stable pour un résultat rejouable."""
        return np.argsort(-s, axis=1, kind="stable")[:, :k]

    # ------------------------------------------------------------------ service
    def amis_ecoutent(self, utilisateur_id: str, k: int = 20) -> list[dict]:
        """Ce que les amis ont aimé dans les sept jours précédant la date des données."""
        if utilisateur_id not in self.pos_u:
            return []
        amis = set(self.utilisateurs[self.amis[self.pos_u[utilisateur_id]].indices])
        a = self.aimes_semaine[self.aimes_semaine.utilisateur_id.isin(amis)]
        g = a.groupby("contenu_id").agg(amis=("utilisateur_id", lambda x: sorted(set(x))), dernier=("horodatage", "max"))
        g["n"] = g.amis.str.len()
        g = g.sort_values(["n", "dernier"], ascending=False).head(k)
        return [{"contenu_id": c, "amis": r.amis, "dernier": str(r.dernier)} for c, r in g.iterrows()]

    def raison(self, u: int, c: int, contributions: dict[str, float]) -> tuple[str, str]:
        """Raison = le signal qui pèse le plus dont l'énoncé est vrai dans les données."""
        genre = self.genres[self.genre_c[c]]
        libelle = LIBELLES.get(genre, genre)
        for signal in sorted(contributions, key=contributions.get, reverse=True):
            if contributions[signal] <= 0:
                continue
            if signal == "amis":
                n = int(self.nb_amis_aiment[u, c])
                if n:
                    return signal, f"{n} de vos amis l'ont aimé" if n > 1 else "un de vos amis l'a aimé"
                n = int(self.nb_amis_apprecient[u, c])
                if n:
                    return signal, f"{n} de vos amis l'ont écouté" if n > 1 else "un de vos amis l'a écouté"
            elif signal == "gouts":
                favoris = np.argsort(-self.lectures_genre[u], kind="stable")[:3]
                if self.genre_c[c] in favoris and self.lectures_genre[u, self.genre_c[c]] > 0:
                    return signal, f"dans un de vos genres favoris : {libelle}"
                if self.nouveau[u] and self.interets[u, self.genre_c[c]]:
                    return signal, f"dans vos centres d'intérêt déclarés : {libelle}"
            elif signal == "popularite" and self.rang_pop[c] <= self.reco["tendance_rang"]:
                return signal, "tendance ce mois-ci"
            elif signal == "collaboratif":
                return signal, "apprécié par des personnes aux goûts proches des vôtres"
        return "popularite", "à découvrir dans le catalogue"

    def recommander(self, utilisateur_id: str, k: int = 10) -> list[dict]:
        """Utilisateur inconnu : les tendances. Sinon ses k meilleurs contenus non lus."""
        if utilisateur_id not in self.pos_u:
            ordre = np.argsort(self.rang_pop)[:k]
            return [{"contenu_id": self.contenus[c], "score": round(float(self.pop[c]), 4),
                     "signal": "popularite", "raison": "tendance ce mois-ci"} for c in ordre]
        u = self.pos_u[utilisateur_id]
        contrib = self.contributions(np.array([u]))
        s = self.scores(np.array([u]))
        resultat = []
        for c in self.premiers(s, k)[0]:
            if not np.isfinite(s[0, c]):
                break
            signal, raison = self.raison(u, c, {n: float(v[0, c]) for n, v in contrib.items()})
            resultat.append({"contenu_id": self.contenus[c], "score": round(float(s[0, c]), 4),
                             "signal": signal, "raison": raison})
        return resultat
