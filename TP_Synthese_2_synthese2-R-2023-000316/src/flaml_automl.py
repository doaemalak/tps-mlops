"""D1 et D2 : FLAML avec les budgets de params.yaml, meme decoupage, meme graine, meme metrique."""
import json, os, sys
import joblib
import mlflow
from flaml import AutoML
sys.path.insert(0, 'src')
from commun import params
from suivi import connecter, etiquettes, jeux, mesures

P = connecter(params()); G = P['graine']
Xtr, ytr, Xte, yte = jeux(P)
print('modele de reference :', json.load(open(P['modele']['metriques'])), '| donnees', etiquettes(P)['donnees_version'])
resultats = {}
for budget in P['automl']['flaml_budgets']:
    a = AutoML()
    a.fit(Xtr, ytr, task='classification', metric='f1', time_budget=budget, seed=G, verbose=0)
    m = mesures(a, Xte, yte)
    essais = len(a.config_history)
    print(f"budget {budget:3d} s : modele retenu {a.best_estimator} | F1 validation interne {1 - a.best_loss:.4f} | F1 test {m['f1']} | precision {m['precision']} | rappel {m['recall']} | {essais} essais")
    print('   reglages :', {k: (round(v, 4) if isinstance(v, float) else v) for k, v in a.best_config.items()})
    joblib.dump(a.model.estimator, f'models/flaml_{budget}.pkl')
    resultats[budget] = {'estimateur': a.best_estimator, **m, 'essais': essais}
    with mlflow.start_run(run_name=f"flaml {budget} s | {P['matricule']}"):
        mlflow.log_params({'outil': 'flaml', 'budget_s': budget, 'modele': a.best_estimator, 'graine': G, 'essais': essais})
        mlflow.log_metrics(m)
        mlflow.set_tags(etiquettes(P))
os.makedirs('reports', exist_ok=True)
json.dump(resultats, open('reports/flaml.json', 'w', newline='\n'), indent=2)
