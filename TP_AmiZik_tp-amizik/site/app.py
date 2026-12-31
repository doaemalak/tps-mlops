"""Site AmiZik (Flask). Il lit la base assemblée, appelle l'API côté serveur, et enregistre l'activité
au format du jeu de données. La clé d'API reste ici : elle n'est jamais envoyée au navigateur."""
import csv
import os
import secrets
import threading
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import requests
from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for

RACINE = Path(__file__).resolve().parents[1]
DONNEES = Path(os.getenv("DONNEES", RACINE / "data" / "prepared" / "propre"))
ACTIVITE = Path(os.getenv("ACTIVITE", RACINE / "data" / "site"))
API, CLE = os.getenv("API_URL", "http://127.0.0.1:8000"), os.getenv("API_KEY", "")
INTERACTIONS = ["evenement_id", "utilisateur_id", "contenu_id", "horodatage", "duree_ecoute_s", "taux_completion", "aime",
                "ajout_playlist", "partage", "source", "ami_source_id"]
PARTAGES = ["partage_id", "emetteur_id", "destinataire_id", "contenu_id", "horodatage", "ouvert", "date_ouverture"]
SOURCES = {"accueil", "recherche", "tendances", "bibliotheque", "fil_amis", "partage_ami"}
verrou = threading.Lock()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_SITE") or secrets.token_hex(32)
app.config.update(SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_HTTPONLY=True)


def lire(nom):
    with open(DONNEES / f"{nom}.csv", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


class Base:
    """Catalogue, profils et amis en mémoire ; relus quand le flux mensuel a changé les fichiers."""
    date = None

    def actualiser(self):
        d = (DONNEES / "contenus.csv").stat().st_mtime
        if d == self.date:
            return
        createurs = {c["createur_id"]: c for c in lire("createurs")}
        self.contenus = {c["contenu_id"]: {**c, "createur": createurs.get(c["createur_id"], {}).get("nom", "?"),
                                           "minutes": f"{int(c['duree_s']) // 60}:{int(c['duree_s']) % 60:02d}"} for c in lire("contenus")}
        self.utilisateurs = {u["utilisateur_id"]: u for u in lire("utilisateurs")}
        self.amis = defaultdict(list)
        for a in lire("amities"):
            self.amis[a["utilisateur_a"]].append(a["utilisateur_b"])
            self.amis[a["utilisateur_b"]].append(a["utilisateur_a"])
        self.recents = sorted(self.contenus.values(), key=lambda c: c["date_ajout"], reverse=True)
        self.genres = {t: sorted({c["genre_categorie"] for c in self.contenus.values() if c["type"] == t}) for t in ("musique", "video")}
        self.date = d


base = Base()


def api(chemin, **params):
    """(réponse, message d'erreur lisible) : une panne de l'API ne casse jamais une page."""
    try:
        r = requests.get(f"{API}{chemin}", params=params, headers={"X-API-Key": CLE}, timeout=4)
    except requests.RequestException:
        return None, "Les recommandations sont momentanément indisponibles. Le catalogue, lui, reste ouvert."
    if r.status_code == 429:
        return None, "Beaucoup de monde en ce moment : réessayez dans une minute."
    if not r.ok:
        app.logger.error("API %s -> %s", chemin, r.status_code)
        return None, "Les recommandations se préparent, revenez dans un instant."
    return r.json(), None


def lignes(fichier, colonnes):
    if not (ACTIVITE / fichier).exists():
        return []
    with open(ACTIVITE / fichier, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, fieldnames=None))


def reecrire(fichier, colonnes, contenu):
    ACTIVITE.mkdir(parents=True, exist_ok=True)
    tmp = ACTIVITE / f"{fichier}.tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, colonnes, lineterminator="\n")
        w.writeheader()
        w.writerows(contenu)
    os.replace(tmp, ACTIVITE / fichier)


@app.before_request
def preparer():
    if request.endpoint == "static":
        return None
    base.actualiser()
    g.moi = base.utilisateurs.get(session.get("utilisateur_id"))
    session.setdefault("jeton", secrets.token_hex(16))
    if request.method == "POST" and not secrets.compare_digest(request.form.get("jeton", ""), session["jeton"]):
        abort(400, "Formulaire expiré, rechargez la page")
    if g.moi is None and request.endpoint not in ("connexion", "sante"):
        return redirect(url_for("connexion"))
    return None


@app.template_filter("genre")
def genre(x):
    return {"rnb": "R&B", "rai": "raï", "andalou_madih": "andalou et madih", "tech_tutoriel": "tutoriels tech",
            "voyage_vlog": "vlogs de voyage", "culture_actualite": "culture et actualité"}.get(x, x.replace("_", " "))


@app.get("/sante")
def sante():
    return {"statut": "ok"}


@app.route("/connexion", methods=["GET", "POST"])
def connexion():
    """Démonstration : on choisit un compte simulé, il n'y a pas de mot de passe dans le jeu de données."""
    if request.method == "POST":
        u = request.form.get("utilisateur_id", "").strip().upper()
        if u in base.utilisateurs:
            session["utilisateur_id"] = u
            return redirect(url_for("pour_toi"))
        flash("Ce compte n'existe pas. Exemple : U00004.")
    return render_template("connexion.html", exemples=[*list(base.utilisateurs)[3:6], list(base.utilisateurs)[-1]])


def moi():
    return g.moi["utilisateur_id"]


@app.get("/")
def pour_toi():
    r, erreur = api(f"/recommandations/{moi()}", k=20)
    lus = {x["contenu_id"] for x in lignes("interactions.csv", INTERACTIONS) if x["utilisateur_id"] == moi()}
    choix = [{**base.contenus[x["contenu_id"]], "raison": x["raison"]} for x in (r or {}).get("recommandations", [])
             if x["contenu_id"] in base.contenus and x["contenu_id"] not in lus][:12]
    return render_template("pour_toi.html", choix=choix, erreur=erreur, profil=(r or {}).get("profil"))


@app.get("/amis")
def amis_ecoutent():
    r, erreur = api(f"/amis-ecoutent/{moi()}", k=20)
    choix = [{**base.contenus[x["contenu_id"]], "amis": x["amis"]} for x in (r or {}).get("contenus", []) if x["contenu_id"] in base.contenus]
    return render_template("amis.html", choix=choix, erreur=erreur, semaine=(r or {}).get("semaine"))


@app.get("/catalogue/<any(musique,video):type_>")
def catalogue(type_):
    q, gr = request.args.get("q", "").strip().lower(), request.args.get("genre", "")
    page = max(request.args.get("page", 1, type=int), 1)
    trouves = [c for c in base.recents if c["type"] == type_ and (not gr or c["genre_categorie"] == gr)
               and (not q or q in c["titre"].lower() or q in c["createur"].lower())]
    return render_template("catalogue.html", type_=type_, choix=trouves[(page - 1) * 24:page * 24], total=len(trouves), page=page,
                           genres=base.genres[type_], genre_choisi=gr, q=q)


@app.get("/contenu/<contenu_id>")
def contenu(contenu_id):
    c = base.contenus.get(contenu_id) or abort(404)
    r, erreur = api("/partage/suggestions", utilisateur_id=moi(), contenu_id=contenu_id, k=5)
    source = request.args.get("source", "accueil")
    ami = request.args.get("ami", "")
    return render_template("contenu.html", c=c, amis=(r or {}).get("amis", []), erreur=erreur, source=source if source in SOURCES else "accueil",
                           ami=ami if ami in base.amis[moi()] else "", tous=sorted(base.amis[moi()]))


@app.post("/lecture/<contenu_id>")
def lecture(contenu_id):
    """Une lecture terminée ou interrompue -> une ligne au format de interactions.csv."""
    c = base.contenus.get(contenu_id) or abort(404)
    duree = min(max(request.form.get("duree_ecoute_s", 0, type=int) or 0, 0), int(c["duree_s"]))
    source, ami = request.form.get("source", "accueil"), request.form.get("ami", "")
    ami = ami if source in ("fil_amis", "partage_ami") and ami in base.amis[moi()] else ""
    if source not in SOURCES or (source in ("fil_amis", "partage_ami") and not ami):
        source = "accueil"
    if duree == 0:
        return redirect(url_for("contenu", contenu_id=contenu_id))
    with verrou:
        toutes = lignes("interactions.csv", INTERACTIONS)
        toutes.append(dict(zip(INTERACTIONS, [f"S{len(toutes) + 1:07d}", moi(), contenu_id, f"{datetime.now():%Y-%m-%d %H:%M:%S}", duree,
                                              round(duree / int(c["duree_s"]), 3), int("aime" in request.form),
                                              int("playlist" in request.form and c["type"] == "musique"), 0, source, ami])))
        reecrire("interactions.csv", INTERACTIONS, toutes)
        # une lecture venue d'un partage reçu l'ouvre
        p = lignes("partages.csv", PARTAGES)
        for x in p:
            if x["destinataire_id"] == moi() and x["contenu_id"] == contenu_id and x["ouvert"] == "0":
                x["ouvert"], x["date_ouverture"] = "1", f"{datetime.now():%Y-%m-%d}"
        reecrire("partages.csv", PARTAGES, p)
    flash("Lecture enregistrée.")
    return redirect(url_for("contenu", contenu_id=contenu_id))


@app.post("/partager/<contenu_id>")
def partager(contenu_id):
    if contenu_id not in base.contenus:
        abort(404)
    ami = request.form.get("ami_id", "")
    if ami not in base.amis[moi()]:
        abort(400, "On ne partage qu'avec ses amis")
    with verrou:
        p = lignes("partages.csv", PARTAGES)
        p.append(dict(zip(PARTAGES, [f"SP{len(p) + 1:06d}", moi(), ami, contenu_id, f"{datetime.now():%Y-%m-%d %H:%M:%S}", 0, ""])))
        reecrire("partages.csv", PARTAGES, p)
        i = lignes("interactions.csv", INTERACTIONS)
        for x in reversed(i):                                   # la dernière lecture devient « partagée »
            if x["utilisateur_id"] == moi() and x["contenu_id"] == contenu_id:
                x["partage"] = 1
                break
        reecrire("interactions.csv", INTERACTIONS, i)
    flash(f"Envoyé à {ami}.")
    return redirect(url_for("contenu", contenu_id=contenu_id))


@app.get("/profil")
def profil():
    i = [x for x in lignes("interactions.csv", INTERACTIONS) if x["utilisateur_id"] == moi()]
    recus = [x for x in lignes("partages.csv", PARTAGES) if x["destinataire_id"] == moi()]
    return render_template("profil.html", lectures=i[::-1][:20], recus=recus[::-1], amis=[base.utilisateurs[a] for a in sorted(base.amis[moi()])],
                           contenus=base.contenus)


@app.errorhandler(404)
@app.errorhandler(400)
def erreur(e):
    return render_template("erreur.html", e=e), e.code


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.getenv("PORT_SITE", "5050")))
