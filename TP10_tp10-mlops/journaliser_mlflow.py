"""Ajout au TP 10 : les mesures du TP dans MLflow (experience tp10-api-securite), lues dans les sorties
reelles de reports/ ecrites par run_tp10.ps1. Serveur : celui du TP 1 (tp-mlops, http://127.0.0.1:5000).
Usage : python journaliser_mlflow.py   (depuis le dossier tp10-mlops, avec un Python qui a mlflow)"""
import re
from pathlib import Path

import joblib, mlflow, pandas as pd

RACINE = Path(__file__).parent
R, A = RACINE / 'reports', RACINE / 'tp10-api'
lire = lambda n: (R / n).read_text(encoding='utf-8-sig', errors='replace')
CHARGE = r'(\d+) requetes, (\d+) clients : (\d+) req/s, mediane ([\d.]+) ms, p95 ([\d.]+) ms'


def mesures(fichier):                         # [(req/s, mediane, p95), ...] dans l'ordre du fichier
    return [(float(m[2]), float(m[3]), float(m[4])) for m in re.findall(CHARGE, lire(fichier))]


def codes(texte, code):                       # "HTTP 429 : 40" -> 40
    m = re.search(rf'HTTP {code} : (\d+)', texte)
    return int(m.group(1)) if m else 0


une_fois, recharge = mesures('etape06_chargement.txt')[:2]
p1, p2 = mesures('etape07_processus.txt')[:2]
inonder = lire('etape13_inonder.txt').split('Version securisee')
pieges = lire('etape12_entrees_piegees.txt').split('Version securisee')
erreurs = [int(x) for x in re.findall(r'HTTP \d+ - (\d+) caracteres', lire('etape14_erreurs.txt'))]
dico = lire('etape10_dictionnaire.txt')
m = joblib.load(A / 'models' / 'model.pkl')
X = pd.DataFrame([{'montant': 1800.0, 'anciennete': 30, 'freq_24h': 4, 'nuit': 1}])

metriques = {
    'probabilite_benali': round(float(m.predict_proba(X)[0, 1]), 4),
    'tests_reussis': int(re.search(r'(\d+) passed', lire('etape05_pytest.txt')).group(1)),
    'charge_une_fois_req_s': une_fois[0], 'charge_une_fois_mediane_ms': une_fois[1], 'charge_une_fois_p95_ms': une_fois[2],
    'recharge_req_s': recharge[0], 'recharge_mediane_ms': recharge[1], 'recharge_p95_ms': recharge[2],
    'rapport_medianes_recharge': round(recharge[1] / une_fois[1], 1),
    'workers1_req_s': p1[0], 'workers1_mediane_ms': p1[1], 'workers1_p95_ms': p1[2],
    'workers2_req_s': p2[0], 'workers2_mediane_ms': p2[1], 'workers2_p95_ms': p2[2],
    'dictionnaire_essais_brouillon': int(re.search(r'CLE TROUVEE en (\d+) essais', dico).group(1)),
    'dictionnaire_echecs_securisee': int(re.search(r'aucune des (\d+) cles', dico).group(1)),
    'pieges_acceptes_brouillon_200': pieges[0].count('-> 200'),
    'pieges_plantages_brouillon_500': pieges[0].count('-> 500'),
    'pieges_refuses_securisee_422': pieges[1].count('-> 422'),
    'inonder_brouillon_200': codes(inonder[0], 200),
    'inonder_securisee_200': codes(inonder[1], 200), 'inonder_securisee_429': codes(inonder[1], 429),
    'erreur_brouillon_debug_caracteres': erreurs[0],
    'erreur_securisee_caracteres': erreurs[1],
    'erreur_brouillon_corrige_caracteres': erreurs[2],
}
mlflow.set_tracking_uri('http://127.0.0.1:5000')
mlflow.set_experiment('tp10-api-securite')
with mlflow.start_run(run_name='fraude-api REST securisee'):
    mlflow.log_params({'cadre': 'FastAPI', 'serveur': 'uvicorn', 'version_modele': '1.0.0', 'modele_md5': '5bfb2ca0',
                       'scikit_learn': '1.9.1', 'limite_par_minute': 60, 'https': 'trustme (certificat local)',
                       'image': 'fraude-api:securisee', 'utilisateur_conteneur': 'app', 'port_api_local': 8010})
    mlflow.log_metrics(metriques)
    for f in ('api/main.py', 'api/main_securisee.py', 'Dockerfile', 'requirements.txt', '.dockerignore', '.gitignore'):
        mlflow.log_artifact(str(A / f), 'service')
    for f in sorted(R.glob('etape*.txt')):
        mlflow.log_artifact(str(f), 'sorties')
    for f in ('bilan-tp10.md', 'CR_TP10.pdf'):
        if (RACINE / f).exists():
            mlflow.log_artifact(str(RACINE / f), 'compte-rendu')
    if (RACINE / 'captures').exists():
        mlflow.log_artifacts(str(RACINE / 'captures'), 'captures')
    mlflow.set_tags({'tp': '10', 'partie_cours': 'P08'})
for k, v in metriques.items():
    print(f'{k:38s} {v}')
print('mesures journalisees dans MLflow : experience tp10-api-securite')
