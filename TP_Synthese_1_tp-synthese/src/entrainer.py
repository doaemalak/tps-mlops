"""Etape 2 : lit train.csv, entraine l'algorithme choisi dans params.yaml, ecrit le modele.

Usage : python src/entrainer.py [algorithme]   (argument optionnel : surcharge de params.yaml,
utilise par 'mlflow run -P algorithme=...')
"""
import sys, os, json, time, yaml, joblib, pandas as pd
sys.path.insert(0, 'src')
from algorithmes import construire
from variables import CIBLE

P = yaml.safe_load(open('params.yaml'))['entrainement']
algo = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else P['algorithme']
hyper = P['hyperparametres'].get(algo, {})
tr = pd.read_csv('data/prepare/train.csv')                 # seule entree : sortie de l'etape 1
X, y = tr.drop(columns=CIBLE).astype('float64'), tr[CIBLE]
modele = construire(algo, hyper, P['random_state'])
debut = time.perf_counter()
modele.fit(X, y)
duree = time.perf_counter() - debut
os.makedirs('models', exist_ok=True)
joblib.dump(modele, 'models/model.pkl')
json.dump({'algorithme': algo, 'hyperparametres': hyper, 'duree_entrainement_s': round(duree, 3)},
          open('models/infos.json', 'w'), indent=2)
print(f'entrainement : {algo} {hyper} en {duree:.2f} s -> models/model.pkl')
