"""Question 2 : la recherche AutoML est-elle reproductible ? (aucun enregistrement au registre)

- H2O, budget en modeles (max_models=10, seed=42) : relance et comparaison avec le classement initial ;
- H2O, budget en secondes (max_runtime_secs=45, seed=42) : deux lancements compares ;
- FLAML, budget en essais (max_iter=25, seed=42) : deux lancements compares.
"""
import h2o, pandas as pd
from h2o.automl import H2OAutoML
from flaml import AutoML
from sklearn.model_selection import train_test_split
from sklearn.metrics import f1_score

h2o.init(url='http://127.0.0.1:54321')
h2o.no_progress()
df = pd.read_csv('data/transactions.csv')
tr, te = train_test_split(df, test_size=0.25, random_state=42)
htr = h2o.H2OFrame(tr); hte = h2o.H2OFrame(te)
for f in (htr, hte):
    f['fraude'] = f['fraude'].asfactor()


def h2o_automl(etiquette, **budget):
    aml = H2OAutoML(seed=42, exclude_algos=['DeepLearning'], sort_metric='AUC', project_name=etiquette, **budget)
    aml.train(y='fraude', training_frame=htr)
    lb = aml.leaderboard.as_data_frame()
    f1 = f1_score(te['fraude'], aml.leader.predict(hte).as_data_frame()['predict'].astype(int))
    familles = [m.split('_AutoML')[0] for m in lb['model_id']]
    print(f'{etiquette:14s} {len(lb):2d} modeles | AUC du meilleur {lb["auc"][0]:.6f} | F1 test {f1:.4f} | '
          f'classement : {", ".join(familles[:6])}')
    return len(lb), round(lb['auc'][0], 6), round(f1, 4), familles


print('--- H2O, budget en modeles (max_models=10, seed=42)')
a = h2o_automl('repro_modeles', max_models=10)
print('   identique au premier lancement (AUC 0.986956, F1 0.8613) :', (a[1], a[2]) == (0.986956, 0.8613))

print('--- H2O, budget en secondes (max_runtime_secs=45, seed=42), deux fois')
s1 = h2o_automl('repro_temps_1', max_runtime_secs=45)
s2 = h2o_automl('repro_temps_2', max_runtime_secs=45)
print('   deux lancements identiques :', s1 == s2)

print('--- FLAML, budget en essais (max_iter=25, seed=42), deux fois')
X, y = df.drop(columns='fraude'), df['fraude']
Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.25, random_state=42)
res = []
for i in (1, 2):
    m = AutoML(); m.fit(Xtr, ytr, task='classification', metric='f1', time_budget=-1, max_iter=25, seed=42, verbose=0)
    res.append((m.best_estimator, round(f1_score(yte, m.predict(Xte)), 4)))
    print(f'flaml lancement {i} : {res[-1][0]} | F1 test {res[-1][1]}')
print('   deux lancements identiques :', res[0] == res[1])
