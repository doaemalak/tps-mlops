"""Produit les captures demandees dans les livrables du TP 10, a partir des sorties reelles
enregistrees par run_tp10.ps1 dans reports/. Chaque image reproduit une fenetre de terminal.
Usage : python faire_captures.py   (necessite Pillow)"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

RACINE = Path(__file__).parent
REPORTS, CAPTURES = RACINE / "reports", RACINE / "captures"
INVITE = "PS C:\\Users\\douae\\mlops\\tp10-mlops\\tp10-api> "
POLICE = ImageFont.truetype("C:/Windows/Fonts/consola.ttf", 15)
GRAS = ImageFont.truetype("C:/Windows/Fonts/consolab.ttf", 15)
FOND, TEXTE, JAUNE, VERT, ROUGE, GRIS = "#0c0c0c", "#cccccc", "#f9f1a5", "#16c60c", "#e74856", "#767676"
LARGEUR_MAX = 130


def lire(nom):
    return (REPORTS / nom).read_text(encoding="ascii", errors="replace").splitlines()


def couleur(ligne):
    if ligne.startswith(INVITE):
        return JAUNE
    if ligne == "root" or "modele_pirate.pkl" in ligne and not ligne.startswith("touch") or \
            any(m in ligne for m in ("CLE TROUVEE", "X-API-Key: admin", "INTERNAL SERVER ERROR", "-> 500")):
        return ROUGE                                  # ce que l'attaquant obtient
    if ligne == "app" or any(m in ligne for m in ("422", "-> 401", "echec", "Permission denied")):
        return VERT                                   # ce qui le bloque
    if ligne.startswith("#"):
        return GRIS
    return TEXTE


def dessiner(nom, titre, lignes):
    coupees = []
    for l in lignes:
        l = l.replace("\t", "    ")
        while len(l) > LARGEUR_MAX:
            coupees.append(l[:LARGEUR_MAX]); l = l[LARGEUR_MAX:]
        coupees.append(l)
    h_ligne, marge, barre = 19, 14, 32
    largeur = 2 * marge + 8.3 * LARGEUR_MAX
    hauteur = barre + 2 * marge + h_ligne * len(coupees)
    img = Image.new("RGB", (int(largeur), int(hauteur)), FOND)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, largeur, barre], fill="#1f1f1f")
    d.text((marge, 8), titre, font=GRAS, fill="#ffffff")
    for i, c in enumerate(("#ff5f57", "#febc2e", "#28c840")):
        x = largeur - 20 - i * 22
        d.ellipse([x - 6, 10, x + 6, 22], fill=c)
    y = barre + marge
    for l in coupees:
        d.text((marge, y), l, font=POLICE, fill=couleur(l))
        y += h_ligne
    CAPTURES.mkdir(exist_ok=True)
    img.save(CAPTURES / nom)
    print("capture :", CAPTURES / nom)


def sections(lignes):
    """Decoupe une sortie en blocs qui commencent par une ligne '== ...'."""
    blocs, courant = [], None
    for l in lignes:
        if l.startswith("== "):
            courant = [l[3:]]; blocs.append(courant)
        elif courant is not None:
            courant.append(l)
    return blocs


# --- etape 2 : Flask (500) contre FastAPI (422) sur montant=abc
lignes = []
for bloc in sections(lire("etape02_flask_vs_fastapi.txt")):
    lignes.append(INVITE + "python appel.py " + bloc[0])
    lignes += [l for l in bloc[1:] if not l.startswith("WARNING")]
avert = [l for l in lire("etape02_flask_vs_fastapi.txt") if "development server" in l]
lignes += ["", "# terminal 1 (flask --app flask_app run --port 5000) :"] + avert
dessiner("c1_etape02_flask_vs_fastapi.png", "Etape 2 - montant=abc : Flask 500, FastAPI 422", lignes)

# --- etape 9 : l'espion en HTTP puis en HTTPS
blocs = sections(lire("etape09_espion.txt"))
for i, (proto, n) in enumerate((("HTTP", "c2_etape09_espion_http.png"), ("HTTPS", "c3_etape09_espion_https.png"))):
    client, espion = blocs[2 * i], blocs[2 * i + 1]
    e, c = espion[0].split()[1], espion[0].split()[3]
    lignes = ["# terminal 4", INVITE + f"python attaques/espion.py {e} {c}"] + espion[1:]
    cle = "admin" if proto == "HTTP" else "$CLE"
    lignes += ["", "# terminal 3", INVITE + client[0].replace("client : ", "python appel.py ") + f" --cle {cle}"]
    lignes += client[1:]
    dessiner(n, f"Etape 9 - espion devant la version {proto} (port {e} -> {c})", lignes)

# --- etape 10 : attaque par dictionnaire sur les deux versions
lignes = []
for bloc in sections(lire("etape10_dictionnaire.txt")):
    url = bloc[0].split("(")[1].rstrip(")") + "/v1/predict"
    lignes += [INVITE + f"python attaques/deviner_cle.py {url}"] + bloc[1:] + [""]
dessiner("c4_etape10_dictionnaire.png", "Etape 10 - attaque par dictionnaire : brouillon puis version securisee", lignes)

# --- etape 15 : whoami et touch dans les deux conteneurs
sortie = lire("etape15_conteneurs.txt")
blocs = sections(sortie)
debut = sortie[:sortie.index("== " + blocs[0][0])]
lignes = [INVITE + "docker run -d --name mauvais -p 8081:8000 fraude-api:mauvais", debut[0],
          INVITE + "docker run -d --name securisee -p 8082:8000 --env-file .env fraude-api:securisee", debut[1],
          INVITE + "python appel.py POST http://127.0.0.1:8082/v1/predict --cle $CLE"] + debut[2:]
for bloc in blocs:
    nom = bloc[0].split()[0]
    sorties = bloc[1:]
    whoami, reste = sorties[0], sorties[1:]
    lignes += [INVITE + f"docker exec {nom} whoami", whoami,
               INVITE + f"docker exec {nom} touch models/modele_pirate.pkl"]
    touch = [l for l in reste if "touch:" in l]
    lignes += touch + [INVITE + f"docker exec {nom} ls -l models"] + [l for l in reste if l not in touch]
dessiner("c5_etape15_conteneurs.png", "Etape 15 - whoami et touch : conteneur root contre conteneur sans privileges", lignes)
