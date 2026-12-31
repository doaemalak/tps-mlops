"""Registre, activité du site, alertes et recherche de la clé -> rapports/preuves/"""
import os
import shutil
import subprocess
from pathlib import Path

import mlflow
from dotenv import load_dotenv

R = Path(__file__).resolve().parents[1]
load_dotenv(R / ".env")
P = R / "rapports" / "preuves"
mlflow.set_tracking_uri("http://127.0.0.1:5000")
c = mlflow.MlflowClient()
v = sorted(c.search_model_versions("name='amizik-reco'"), key=lambda x: int(x.version))
alias = {str(n): a for a, n in c.get_registered_model("amizik-reco").aliases.items()}
lignes = [f"{'v':>3} {'role':10} {'methode':18} {'mois':8} {'verdict':18} {'commit':8} {'donnees_md5':10} alias"]
for x in v:
    t = x.tags
    lignes.append(f"{x.version:>3} {t['role']:10} {t['methode']:18} {t['mois_donnees']:8} {t['verdict']:18} {t['commit']:8} {t['donnees_md5'][:8]:10} {alias.get(x.version, '')}")
(P / "registre.txt").write_text("\n".join(lignes) + "\n", encoding="utf-8")
(P / "site_activite.txt").write_text("\n".join(f"data/site/{f}\n" + (R / "data/site" / f).read_text(encoding="utf-8")
                                               for f in ("interactions.csv", "partages.csv")), encoding="utf-8")
(P / "alertes.txt").write_text("rapports/alertes.log (dernières lignes)\n" + "\n".join(
    (R / "rapports/alertes.log").read_text(encoding="utf-8").strip().splitlines()[-9:]) + "\n", encoding="utf-8")
cle = os.environ["API_KEY"]


def compter(texte):
    return texte.count(cle.encode())


git = b"".join(subprocess.run(["git", *a], cwd=R, capture_output=True).stdout for a in (["log", "--all", "-p"], ["ls-files", "-z"]))
sortie = [f"toutes les versions de tous les fichiers dans Git : {compter(git)} occurrence(s) de la clé"]
if shutil.which("docker"):
    for image in ("amizik-api:1.0", "amizik-site:1.0"):
        h = subprocess.run(["docker", "history", "--no-trunc", image], capture_output=True).stdout
        i = subprocess.run(["docker", "inspect", image], capture_output=True).stdout
        f = subprocess.run(["docker", "run", "--rm", "--entrypoint", "sh", image, "-c", "ls -a /app; cat /app/.env 2>&1; grep -rl API_KEY /app"], capture_output=True)
        assert h and i, f"image {image} absente"
        sortie.append(f"{image} : historique {compter(h)}, configuration {compter(i)}, .env présent : {'non' if b'No such file' in f.stdout else 'OUI'}")
(P / "cle_absente.txt").write_text("\n".join(sortie) + "\n", encoding="utf-8")
for f in ("registre", "site_activite", "alertes", "cle_absente"):
    print((P / f"{f}.txt").read_text(encoding="utf-8"))
