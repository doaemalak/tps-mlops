"""C1 : au moins quatre executions journalisees (forets de profondeur 8, 12, 16 et regression logistique)."""
import sys
import mlflow
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
sys.path.insert(0, 'src')
from commun import params
from suivi import connecter, etiquettes, jeux, journaliser_modele, mesures

P = connecter(params()); G = P['graine']; E = P['entrainement']
Xtr, ytr, Xte, yte = jeux(P)
configs = [(f'foret profondeur {d}', 'foret', {'n_estimators': E['n_estimators'], 'max_depth': d, 'graine': G},
            RandomForestClassifier(n_estimators=E['n_estimators'], max_depth=d, random_state=G)) for d in (8, 12, 16)]
configs.append(('regression logistique', 'logistique', {'max_iter': 2000, 'graine': G, 'standardisation': True},
                make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, random_state=G))))
print(f"{'execution':26s} {'F1':>7s} {'precision':>10s} {'rappel':>7s}  donnees")
for nom, algo, reglages, modele in configs:
    with mlflow.start_run(run_name=f'{nom} | {P["matricule"]}'):
        modele.fit(Xtr, ytr)
        m = mesures(modele, Xte, yte)
        mlflow.log_params({'algorithme': algo, **reglages})
        mlflow.log_metrics(m)
        mlflow.set_tags(etiquettes(P))
        journaliser_modele(modele, Xtr, P)
        print(f"{nom:26s} {m['f1']:7.4f} {m['precision']:10.4f} {m['recall']:7.4f}  {etiquettes(P)['donnees_version']}")
