"""Etape 3 du pipeline : mesure le modele sur le test et applique la regle de qualite lue dans params.yaml."""
import json, os, sys
import joblib
import pandas as pd
from sklearn.metrics import f1_score, precision_score, recall_score
sys.path.insert(0, 'src')
from commun import params
from preparation import CIBLE

P = params()
test = pd.read_csv(P['donnees']['test'])
pred = joblib.load(P['modele']['fichier']).predict(test.drop(columns=CIBLE))
mesures = {'f1': round(f1_score(test[CIBLE], pred), 4),
           'precision': round(precision_score(test[CIBLE], pred), 4),
           'recall': round(recall_score(test[CIBLE], pred), 4)}
os.makedirs(os.path.dirname(P['modele']['metriques']), exist_ok=True)
with open(P['modele']['metriques'], 'w', newline='\n') as f:     # LF : meme empreinte sur toute machine
    json.dump(mesures, f, indent=2)
seuil = P['validation']['seuil_f1']
print(f"evaluation : F1 {mesures['f1']}, precision {mesures['precision']}, rappel {mesures['recall']}")
if mesures['f1'] < seuil:
    raise SystemExit(f"MODELE REFUSE : F1 {mesures['f1']} < seuil {seuil} (validation.seuil_f1, params.yaml)")
print(f"regle de qualite : F1 {mesures['f1']} >= seuil {seuil} (validation.seuil_f1, params.yaml)")
