"""Captures des vraies interfaces (Edge piloté par Playwright). Tous les services doivent tourner.
Usage : pip install playwright ; python compte_rendu/faire_captures.py"""
import json
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

C = Path(__file__).resolve().parents[1] / "captures"


def prefect(chemin, corps):
    r = urllib.request.Request("http://127.0.0.1:4200/api" + chemin, json.dumps(corps).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r))


with sync_playwright() as p:
    nav = p.chromium.launch(channel="msedge")
    page = nav.new_page(viewport={"width": 1360, "height": 850}, locale="fr-FR")

    def prendre(url, nom, attente=4000, entier=False):
        try:
            page.goto(url, wait_until="load")
            if ":5000" in url:                       # l'interface MLflow charge tard et ouvre un panneau d'aide
                page.wait_for_selector(".ag-row, table tbody tr, [role=row] a", timeout=45000)
                fermer = page.locator("button[aria-label='Close']")
                if fermer.count():
                    fermer.last.click()
            page.wait_for_timeout(attente)
            page.screenshot(path=C / f"{nom}.png", full_page=entier)
            print("ok", nom)
        except Exception as e:
            print("ÉCHEC", nom, type(e).__name__, str(e)[:150])

    exp = json.load(urllib.request.urlopen("http://127.0.0.1:5000/api/2.0/mlflow/experiments/get-by-name?experiment_name=amizik-reco"))
    prendre("http://127.0.0.1:5000/#/models/amizik-reco", "mlflow_registre", 6000)
    prendre(f"http://127.0.0.1:5000/#/experiments/{exp['experiment']['experiment_id']}/runs?searchFilter=tags.etape%3D%27comparaison%27%20and%20tags.mois_teste%3D%272026-06%27", "mlflow_runs", 7000)
    runs = prefect("/flow_runs/filter", {"sort": "START_TIME_DESC", "limit": 1, "flow_runs": {"state": {"type": {"any_": ["COMPLETED"]}}}})
    prendre("http://127.0.0.1:4200/runs", "prefect_executions", 6000)
    prendre(f"http://127.0.0.1:4200/runs/flow-run/{runs[0]['id']}", "prefect_flux", 7000)
    prendre("http://127.0.0.1:1880/amizik", "nodered_tableau", 1500, True)
    prendre("http://127.0.0.1:1880/", "nodered_flux", 5000)
    page = nav.new_page(viewport={"width": 1360, "height": 850}, locale="fr-FR")      # l'éditeur Node-RED retient son onglet
    page.goto("http://127.0.0.1:5050/connexion")
    page.fill("#u", "U00004")
    page.click("button.principal")
    prendre("http://127.0.0.1:5050/", "site_pour_toi", 800)
    prendre("http://127.0.0.1:5050/amis", "site_amis", 800)
    page.goto("http://127.0.0.1:5050/")
    page.click(".grille a")
    page.wait_for_timeout(800)
    page.screenshot(path=C / "site_contenu.png")
    prendre("http://127.0.0.1:5050/profil", "site_profil", 800)
    nav.close()
