"""Etape 11 : rassemble toutes les approches dans MLflow (experience tp5-automl) et produit
reports/comparatif.md a partir des valeurs mesurees (rien n'est recopie a la main).

- reference (regression logistique) recalculee ;
- Orange : les 5 modeles avant / apres ameliorations (reports/orange_resultats.json, produit par
  le workflow Orange) + artefacts : workflow .ows, modele .pkcls, captures des widgets ;
- FLAML : journaux de la recherche attaches au run flaml-60s ;
- rappel du reglage manuel du TP 3 (F1 0.8669, valeur rapportee).
"""
import json, os, pandas as pd, mlflow
from mlflow import MlflowClient
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.metrics import f1_score

mlflow.set_tracking_uri('http://127.0.0.1:5000')
exp = mlflow.set_experiment('tp5-automl')
c = MlflowClient()


def run_existant(nom):
    r = mlflow.search_runs([exp.experiment_id], filter_string=f"attributes.run_name = '{nom}'",
                           order_by=['attributes.start_time DESC'], max_results=1)
    return None if r.empty else r.iloc[0]


def enregistrer(nom, params, metriques, tags=None, artefacts=()):
    if run_existant(nom) is not None:                       # idempotent : pas de doublon
        print('   deja present :', nom); return
    with mlflow.start_run(run_name=nom):
        mlflow.log_params(params); mlflow.log_metrics(metriques); mlflow.set_tags(tags or {})
        for a in artefacts:
            if os.path.exists(a): mlflow.log_artifact(a)
    print('   journalise   :', nom)


# reference
df = pd.read_csv('data/transactions.csv')
X, y = df.drop(columns='fraude'), df['fraude']
Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.25, random_state=42)
f1_ref = f1_score(yte, LogisticRegression(max_iter=1000).fit(Xtr, ytr).predict(Xte))
enregistrer('reference | regression logistique', {'outil': 'scikit-learn', 'modele': 'LogisticRegression'},
            {'f1': f1_ref}, {'approche': 'reference'})
enregistrer('manuel TP3 | rf-500-16 (rapporte)', {'outil': 'reglage manuel', 'modele': 'RandomForest 500/16'},
            {'f1': 0.8669}, {'approche': 'manuel', 'source': 'TP 3, valeur rapportee'})

# Orange
o = json.load(open('reports/orange_resultats.json'))
for etat in ('avant', 'apres'):
    for modele, m in o[etat].items():
        art = []
        if etat == 'apres' and modele == 'Gradient Boosting':
            art = ['captures/orange_confusion_gb.png', 'captures/orange_test_and_score_apres.png',
                   'captures/orange_workflow.png', 'workflows/fraude-tp5.ows', 'models/fraude-gb.pkcls']
        enregistrer(f'orange | {modele} | {etat}',
                    {'outil': 'orange 3.40 (widgets)', 'modele': modele, 'etat': etat,
                     'partage': 'Data Sampler 75 %, replicable, stratifie'},
                    {'f1': m['f1'], 'auc': m['auc'], 'accuracy': m['ca'], 'precision': m['precision'],
                     'recall': m['recall']},
                    {'approche': 'low-code (Orange)'}, art)

# journaux FLAML attaches au run flaml-60s
r60 = run_existant('flaml-60s')
if r60 is not None:
    for a in ('reports/flaml.log', 'reports/flaml_tous_essais.log'):
        if os.path.exists(a): c.log_artifact(r60.run_id, a)
    print('   journaux FLAML attaches a flaml-60s')

# tableau comparatif genere a partir des mesures
def f1_run(nom, cle='f1'):
    r = run_existant(nom); return None if r is None else r[f'metrics.{cle}']


def duree(nom):
    r = run_existant(nom); return None if r is None else r.get('metrics.duree_s')


gb = o['apres']['Gradient Boosting']
lignes = [
    ('Reference (regression logistique)', f1_ref, '5 min', '< 1 s', 'totale (coefficients)', 'MLflow'),
    ('Manuel (TP 3)', 0.8669, '~2 h', '5 min', 'totale', 'MLflow'),
    ('FLAML 10 s', f1_run('flaml-10s'), '5 min', f"{duree('flaml-10s'):.0f} s", 'bonne (journal)', 'MLflow'),
    ('FLAML 60 s', f1_run('flaml-60s'), '5 min', f"{duree('flaml-60s'):.0f} s", 'bonne (journal)', 'MLflow'),
    ('FLAML 120 s', f1_run('flaml-120s'), '5 min', f"{duree('flaml-120s'):.0f} s", 'bonne (journal)', 'MLflow'),
    ('Orange, Gradient Boosting', gb['f1'], '~45 min (etapes 4-6)', f"{o['durees_s'][list(o['durees_s'])[-1]]:.1f} s (5 modeles)",
     'moyenne (reglages visibles, pas de journal)', '.pkcls + .ows'),
    ('KNIME*, meilleur modele (GBT)', f1_run('knime-equivalent | Gradient Boosted Trees'), '~45 min (etapes 7-9)',
     f"{duree('knime-equivalent | Gradient Boosted Trees'):.1f} s", 'moyenne (Scorer par modele)', 'workflow .knwf'),
    ('KNIME*, composant AutoML', f1_run('knime-equivalent | AutoML XGBoost Trees'), '~10 min (etape 10)',
     f"{duree('knime-equivalent | AutoML XGBoost Trees'):.0f} s", 'bonne (classement des familles)',
     'workflow de deploiement'),
]
md = ['| Approche | F1 cl. 1 | Temps humain | Temps machine | Cout | Explicabilite | Export |',
      '|---|---:|---|---|---|---|---|']
md += [f'| {a} | {f:.4f} | {h} | {m} | 0 MAD | {e} | {x} |' for a, f, h, m, e, x in lignes]
md.append('\n*KNIME : equivalent Python du workflow (memes reglages), faute d\'interface graphique sur le poste.')
open('reports/comparatif.md', 'w', encoding='utf-8').write('\n'.join(md) + '\n')
print('\n'.join(md))
rc = run_existant('tableau comparatif')
if rc is None:
    enregistrer('tableau comparatif', {'outil': 'synthese'}, {'f1_meilleur': max(l[1] for l in lignes)},
                {'approche': 'synthese'}, ['reports/comparatif.md'])
else:                                                       # tableau mis a jour avec les dernieres mesures
    c.log_artifact(rc.run_id, 'reports/comparatif.md'); print('   tableau comparatif mis a jour')
