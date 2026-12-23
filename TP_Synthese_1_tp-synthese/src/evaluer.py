"""Etape 3 : lit le modele et test.csv, ecrit metrics.json et la matrice de confusion."""
import sys, os, json, joblib, pandas as pd
import matplotlib; matplotlib.use('Agg')                 # pas de fenetre graphique
import matplotlib.pyplot as plt
from sklearn.metrics import f1_score, precision_score, recall_score, ConfusionMatrixDisplay
sys.path.insert(0, 'src')
from variables import CIBLE

te = pd.read_csv('data/prepare/test.csv')
X, y = te.drop(columns=CIBLE).astype('float64'), te[CIBLE]
modele = joblib.load('models/model.pkl')
pred = modele.predict(X)
mets = {'f1': round(f1_score(y, pred), 4),               # F1 de la classe 1 = generique
        'precision': round(precision_score(y, pred), 4),
        'recall': round(recall_score(y, pred), 4)}
os.makedirs('reports', exist_ok=True)
json.dump(mets, open('reports/metrics.json', 'w'), indent=2)
ConfusionMatrixDisplay.from_predictions(y, pred, display_labels=['princeps (0)', 'generique (1)'],
                                        cmap='Blues')
plt.title(json.load(open('models/infos.json'))['algorithme'])
plt.savefig('reports/confusion.png', dpi=110, bbox_inches='tight')
print('evaluation :', mets)
