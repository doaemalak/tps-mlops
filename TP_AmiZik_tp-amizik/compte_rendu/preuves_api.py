"""Preuves H1 à H3 contre l'API en marche -> rapports/preuves/. À lancer avec LIMITE_PAR_MINUTE >= 400 pour la latence."""
import json
import os
import statistics
import sys
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

R = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(R))
load_dotenv(R / ".env")
API, H = os.environ["API_URL"], {"X-API-Key": os.environ["API_KEY"]}
P = R / "rapports" / "preuves"
s = requests.Session()


def montrer(chemin, h=H, court=False):
    r = s.get(API + chemin, headers=h, timeout=20)
    corps = r.json()
    if court and "recommandations" in corps:
        corps["recommandations"] = corps["recommandations"][:3]
    return f"GET {chemin}\nHTTP {r.status_code}\n{json.dumps(corps, indent=1, ensure_ascii=False)}\n"


if __name__ == "__main__":
    import csv
    i = {x["utilisateur_id"] for x in csv.DictReader(open(R / "data/prepared/propre/interactions.csv", encoding="utf-8"))}
    u = [x["utilisateur_id"] for x in csv.DictReader(open(R / "data/prepared/propre/utilisateurs.csv", encoding="utf-8"))]
    nouveau = [x for x in u if x not in i][-1]
    (P / "api_reponses.txt").write_text("\n".join([montrer("/health"), montrer("/model-info"), montrer("/recommandations/U00004?k=3"),
                                                   montrer(f"/recommandations/{nouveau}?k=3"), montrer("/recommandations/U99999?k=2")]), encoding="utf-8")
    (P / "trois_recommandations.txt").write_text(montrer("/recommandations/U00004?k=12").replace("\n  ", " "), encoding="utf-8")
    d = []
    for n in range(100):
        t = time.perf_counter()
        r = s.get(f"{API}/recommandations/{u[n * 7]}?k=10", headers=H)
        d.append((time.perf_counter() - t) * 1000)
        assert r.status_code == 200, r.text
    (P / "latence.txt").write_text(f"100 appels à /recommandations, 100 utilisateurs différents, k = 10\nmoyenne {statistics.mean(d):.1f} ms | "
                                   f"médiane {statistics.median(d):.1f} ms | 95e centile {sorted(d)[94]:.1f} ms | max {max(d):.1f} ms\n", encoding="utf-8")
    lignes = ["Sans clé            -> " + str(s.get(API + "/recommandations/U00004").status_code),
              "Mauvaise clé        -> " + str(s.get(API + "/recommandations/U00004", headers={"X-API-Key": "x"}).status_code),
              "k = 0               -> " + str(s.get(API + "/recommandations/U00004?k=0", headers=H).status_code),
              "k = 51              -> " + str(s.get(API + "/recommandations/U00004?k=51", headers=H).status_code),
              "identifiant « abc » -> " + str(s.get(API + "/recommandations/abc", headers=H).status_code)]
    n = 0
    while (r := s.get(API + "/recommandations/U00004?k=1", headers=H)).status_code == 200:
        n += 1
    lignes.append(f"après {n} appels acceptés de plus dans la minute -> {r.status_code}, Retry-After : {r.headers.get('Retry-After')} s")
    (P / "api_codes.txt").write_text("\n".join(lignes) + "\n", encoding="utf-8")
    for f in ("api_reponses", "trois_recommandations", "latence", "api_codes"):
        print((P / f"{f}.txt").read_text(encoding="utf-8")[:1500])
