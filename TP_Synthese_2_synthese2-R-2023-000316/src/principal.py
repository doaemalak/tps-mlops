"""Script principal (MLproject) : entraine, evalue et journalise la foret de reference sur les donnees preparees."""
import argparse, sys
import mlflow
from sklearn.ensemble import RandomForestClassifier
sys.path.insert(0, 'src')
from commun import params
from suivi import connecter, etiquettes, jeux, journaliser_modele, mesures

P = params()
a = argparse.ArgumentParser()
a.add_argument('--profondeur', type=int, default=P['entrainement']['max_depth'])
args = a.parse_args()
connecter(P)
Xtr, ytr, Xte, yte = jeux(P)
modele = RandomForestClassifier(n_estimators=P['entrainement']['n_estimators'], max_depth=args.profondeur,
                                random_state=P['graine']).fit(Xtr, ytr)
m = mesures(modele, Xte, yte)
with mlflow.start_run(run_name=f"principal profondeur {args.profondeur} | {P['matricule']}"):
    mlflow.log_params({'algorithme': 'foret', 'n_estimators': P['entrainement']['n_estimators'],
                       'max_depth': args.profondeur, 'graine': P['graine']})
    mlflow.log_metrics(m)
    mlflow.set_tags(etiquettes(P))
    journaliser_modele(modele, Xtr, P)
print(f"profondeur {args.profondeur} : F1 {m['f1']}, precision {m['precision']}, rappel {m['recall']}")
