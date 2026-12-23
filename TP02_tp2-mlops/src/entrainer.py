import yaml, pandas as pd, numpy as np, joblib
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import FunctionTransformer, StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.model_selection import StratifiedKFold, TunedThresholdClassifierCV
p = yaml.safe_load(open('params.yaml'))['entrainement']
tr = pd.read_csv('data/prepare/train.csv')                # entree : sortie de l'etape 1
X, y = tr.drop(columns='fraude'), tr['fraude']

if p['modele'] == 'random_forest':
    m = RandomForestClassifier(n_estimators=p['n_estimators'], max_depth=p['max_depth'],
                               random_state=p['random_state'])
elif p['modele'] == 'regression_logistique':
    # la fraude a ete generee a partir de log10(montant) (TP 1) : on donne au modele
    # la meme echelle, ce qui rend la frontiere de decision lineaire
    etapes = [StandardScaler(), LogisticRegression(C=p['C'], max_iter=1000)]
    if p['log_montant']:
        etapes.insert(0, ColumnTransformer([('log', FunctionTransformer(np.log10), ['montant'])],
                                           remainder='passthrough'))
    m = make_pipeline(*etapes)
else:
    raise SystemExit(f"modele inconnu : {p['modele']}")

if p['ajuster_seuil']:
    # seuil de decision choisi par validation croisee sur le train uniquement (jamais sur le test)
    cv = StratifiedKFold(p['cv_folds'], shuffle=True, random_state=p['random_state'])
    m = TunedThresholdClassifierCV(m, scoring='f1', cv=cv)

m.fit(X, y)
joblib.dump(m, 'models/model.pkl')                        # sortie : l'artefact modele
seuil = f" (seuil de decision {m.best_threshold_:.3f})" if p['ajuster_seuil'] else ''
print(f"entrainement : {p['modele']}{seuil} ecrit dans models/model.pkl")
