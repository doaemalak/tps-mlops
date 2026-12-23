"""Phase B : compare les algorithmes sur le meme decoupage, un run MLflow par algorithme.

Usage : python src/comparer.py [jeu_de_variables]
    complet  (defaut) toutes les variables de variables.VARIABLES
    simple   colonnes numeriques d'origine + deux variables simples (point de controle)
    sans_X   toutes les variables sauf X (mesure de l'apport de X, defi bonus)
    avec_X   variables simples + la seule variable X (apport propre de X, defi bonus)
"""
import sys, time, hashlib, mlflow
from sklearn.model_selection import train_test_split
from sklearn.metrics import f1_score, precision_score, recall_score
sys.path.insert(0, 'src')
from variables import charger_brut, preparer_tableau, separer, FICHIER_BRUT, VARIABLES
from algorithmes import CATALOGUE, construire

SIMPLES = ['ppv', 'ph', 'prix_br', 'taux_remboursement', 'dosage', 'ratio_ph_ppv', 'nb_composants']
jeu = sys.argv[1] if len(sys.argv) > 1 else 'complet'
if jeu == 'complet':
    colonnes = VARIABLES
elif jeu == 'simple':
    colonnes = SIMPLES
elif jeu.startswith('sans_') and jeu[5:] in VARIABLES:
    colonnes = [v for v in VARIABLES if v != jeu[5:]]
elif jeu.startswith('avec_') and jeu[5:] in VARIABLES:
    colonnes = SIMPLES + [jeu[5:]]
else:
    raise SystemExit(f'jeu de variables inconnu : {jeu}')

X, y = separer(preparer_tableau(charger_brut()))
X = X[colonnes]
Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.25, random_state=42)
md5 = hashlib.md5(open(FICHIER_BRUT, 'rb').read()).hexdigest()

mlflow.set_tracking_uri('http://127.0.0.1:5000')
mlflow.set_experiment('medicaments-exploration')
print(f'jeu de variables : {jeu} ({len(colonnes)} variables) | train {len(Xtr)} / test {len(Xte)}')
print(f"{'algorithme':24s} {'famille':30s} {'F1':>6s} {'prec.':>6s} {'rappel':>6s} {'duree':>8s}")
for nom, (famille, echelle, _) in CATALOGUE.items():
    with mlflow.start_run(run_name=f'{nom} | {jeu}'):
        modele = construire(nom)
        debut = time.perf_counter()
        modele.fit(Xtr, ytr)
        duree = time.perf_counter() - debut
        pred = modele.predict(Xte)
        mets = {'f1': f1_score(yte, pred), 'precision': precision_score(yte, pred),
                'recall': recall_score(yte, pred), 'duree_entrainement_s': duree}
        mlflow.log_params({'algorithme': nom, 'famille': famille, 'mise_a_echelle': echelle,
                           'nb_variables': len(colonnes), 'jeu_de_variables': jeu,
                           'test_size': 0.25, 'random_state': 42})
        mlflow.log_metrics(mets)
        mlflow.set_tags({'jeu_de_donnees': 'referentiel des medicaments CNOPS 2014',
                         'source': 'data.gov.ma - ref-des-medicaments-cnops-2014.xlsx',
                         'donnees_md5': md5})
        print(f"{nom:24s} {famille:30s} {mets['f1']:6.4f} {mets['precision']:6.4f} "
              f"{mets['recall']:6.4f} {duree:7.2f}s")
