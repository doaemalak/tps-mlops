"""Etape 2 du pipeline : entraine la foret de reference."""
import os, sys
import joblib
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
sys.path.insert(0, 'src')
from commun import params
from preparation import CIBLE

P = params()
train = pd.read_csv(P['donnees']['train'])
E = P['entrainement']
modele = RandomForestClassifier(n_estimators=E['n_estimators'], max_depth=E['max_depth'],
                                random_state=P['graine']).fit(train.drop(columns=CIBLE), train[CIBLE])
os.makedirs(os.path.dirname(P['modele']['fichier']), exist_ok=True)
joblib.dump(modele, P['modele']['fichier'])
print(f"entrainement : foret {E['n_estimators']} arbres, profondeur {E['max_depth']}, graine {P['graine']}")
