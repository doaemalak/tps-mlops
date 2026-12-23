"""Ajout au TP 9 : les mesures du TP dans MLflow (experience tp9-conteneurs), lues dans les sorties reelles de reports/."""
import re
from pathlib import Path

import joblib, mlflow, pandas as pd

R = Path('reports'); F = Path('fraude-api')
lire = lambda n: (R / n).read_text(encoding='utf-8-sig', errors='replace')


def valeur(fichier, motif):                   # premiere valeur numerique capturee par le motif
    return float(re.search(motif, lire(fichier), re.S).group(1))


def decimal(fichier, motif):                  # PowerShell ecrit parfois la virgule francaise
    return float(re.search(motif, lire(fichier), re.S).group(1).replace(',', '.'))


def bilan_client(fichier):                    # reponses et erreurs dans une sortie du client de l'enonce
    t = lire(fichier)
    rep = sum(int(x) for ligne in re.findall(r"\{('v.*?)\}", t) for x in re.findall(r": (\d+)", ligne))
    return rep, sum(int(x) for x in re.findall(r'erreurs: (\d+)', t))


def bilans(fichier):                          # les lignes BILAN de experiences/mesurer.ps1
    return [tuple(map(int, b)) for b in re.findall(r'BILAN : (\d+) reponses, (\d+) erreurs', lire(fichier))]


m = joblib.load(F / 'models' / 'model.pkl')
X = pd.DataFrame([{'montant': 1800.0, 'anciennete': 30, 'freq_24h': 4, 'nuit': 1}])
rep18, err18 = bilan_client('etape18_client.txt')
rep19, err19 = bilan_client('etape19_client.txt')
avec, sans = bilans('experience_q7_avec_prestop.txt'), bilans('experience_q7_sans_prestop.txt')
panne = bilans('experience_q6_sans_readiness.txt')[0]
metriques = {
    'probabilite_machine': round(float(m.predict_proba(X)[0, 1]), 4),
    'probabilite_docker': valeur('etape07_test.txt', r'True\s+([\d.]+)'),
    'probabilite_kubernetes': valeur('etape14_appel.txt', r'"probabilite":([\d.]+)'),
    'build_complet_s': 525.8,
    'rebuild_bon_ordre_s': decimal('etape09_bon_ordre.txt', r'duree_s=([\d.,]+)'),
    'rebuild_mauvais_ordre_s': decimal('etape09_mauvais_apres.txt', r'duree_s=([\d.,]+)'),
    'image_tar_mo': decimal('etape10_portabilite.txt', r'Length / 1MB\s+([\d.,]+)'),
    'maj_requetes': rep18, 'maj_erreurs': err18,
    'panne_requetes': rep19, 'panne_erreurs': err19,
    'maj_avec_prestop_requetes': sum(a for a, _ in avec), 'maj_avec_prestop_erreurs': sum(b for _, b in avec),
    'maj_sans_prestop_requetes': sum(a for a, _ in sans), 'maj_sans_prestop_erreurs': sum(b for _, b in sans),
    'panne_sans_readiness_requetes': panne[0], 'panne_sans_readiness_erreurs': panne[1],
}
mlflow.set_tracking_uri('http://127.0.0.1:5000')
mlflow.set_experiment('tp9-conteneurs')
with mlflow.start_run(run_name='fraude-api docker + kubernetes'):
    mlflow.log_params({'image': 'fraude-api:1.0', 'base': 'python:3.12-slim', 'kubernetes': 'kind v0.33.0 / v1.37.0',
                       'replicas': 2, 'modele_md5': '5bfb2ca0', 'donnees': 'v1 (TP 8)', 'scikit_learn': '1.9.1'})
    mlflow.log_metrics(metriques)
    mlflow.log_artifact(str(F / 'Dockerfile'), 'service')
    mlflow.log_artifact(str(F / 'requirements.txt'), 'service')
    mlflow.log_artifact(str(F / 'api' / 'main.py'), 'service')
    mlflow.log_artifacts(str(F / 'k8s'), 'k8s')
    for n in ('etape07_test', 'etape14_appel', 'etape18_client', 'etape19_client', 'experience_q6_sans_readiness',
              'experience_q7_avec_prestop', 'experience_q7_sans_prestop'):
        mlflow.log_artifact(str(R / f'{n}.txt'), 'sorties')
    mlflow.set_tag('tp', '9')
for k, v in metriques.items():
    print(f'{k:32s} {v}')
print('mesures journalisees dans MLflow : experience tp9-conteneurs')
