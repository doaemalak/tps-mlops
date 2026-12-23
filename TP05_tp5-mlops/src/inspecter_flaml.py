"""Etape 3 : ce que l'AutoML a reellement fait (journal d'audit de la recherche FLAML).

reports/flaml.log            : journal par defaut (log_type='better' : seuls les essais qui ameliorent)
reports/flaml_tous_essais.log : journal complet (log_type='all' : un essai par ligne)
"""
import json, collections, pandas as pd
from flaml import AutoML
from sklearn.model_selection import train_test_split
from sklearn.metrics import f1_score
df = pd.read_csv('data/transactions.csv')
X, y = df.drop(columns='fraude'), df['fraude']
Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.25, random_state=42)
a = AutoML(); a.fit(Xtr, ytr, task='classification', metric='f1',
                    time_budget=60, verbose=0, log_file_name='reports/flaml.log')
print('modeles essayes :', a.estimator_list)           # familles explorees
print('meilleure config :', a.best_config)
print('temps du meilleur essai :', round(a.best_config_train_time, 2), 's')
print('modele retenu :', a.best_estimator, '| F1 validation interne :', round(1 - a.best_loss, 4),
      '| F1 test :', round(f1_score(yte, a.predict(Xte)), 4))
b = AutoML(); b.fit(Xtr, ytr, task='classification', metric='f1', time_budget=60, verbose=0,
                    log_file_name='reports/flaml_tous_essais.log', log_type='all')
with open('reports/flaml_tous_essais.log') as fh:
    essais = [json.loads(l) for l in fh if '"learner"' in l]
with open('reports/flaml.log') as fh:
    nb_lignes = sum(1 for _ in fh)
print('lignes du journal par defaut :', nb_lignes,
      '| essais reels (log_type=all) :', len(essais))
print('essais par famille :', dict(collections.Counter(e['learner'] for e in essais)))
