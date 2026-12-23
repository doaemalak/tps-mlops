"""Partie B (etapes 7 a 10) : equivalent Python du workflow KNIME, faute d'interface graphique.

Reproduit le protocole des noeuds KNIME, avec les memes reglages :
  2  Number to String        -> cible traitee comme une categorie (classification)
  3  Table Partitioner       -> 75 % / 25 %, stratifie sur fraude, graine 42
  4-5   Logistic Regression Learner / Predictor
  7-8   Random Forest Learner (100 modeles, graine fixe) / Predictor
  10-11 Gradient Boosted Trees Learner (100 modeles, profondeur 4, taux 0,1) / Predictor
  6, 9, 12  Scorer           -> matrice de confusion + statistiques par classe (F-measure classe 1)
  13 Composant AutoML        -> partage 80/20 stratifie, plusieurs familles reglees par validation
                                croisee, meilleur modele selon la F-measure
  14 Workflow Writer         -> export du modele retenu (models/knime-automl-equivalent.joblib)
Chaque resultat est journalise dans MLflow (experience tp5-automl).
"""
import sys, time, json, joblib, numpy as np, pandas as pd, mlflow
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from sklearn.model_selection import train_test_split, GridSearchCV, StratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from sklearn.metrics import (confusion_matrix, precision_recall_fscore_support, accuracy_score,
                             ConfusionMatrixDisplay)
from xgboost import XGBClassifier

GRAINE = 42
df = pd.read_csv('data/transactions.csv')
df['fraude'] = df['fraude'].astype(str)                       # noeud 2 : Number to String
X, y = df.drop(columns='fraude'), df['fraude']
mlflow.set_tracking_uri('http://127.0.0.1:5000')
mlflow.set_experiment('tp5-automl')


def scorer(nom, yv, pred, duree, params, extra_tags=None):
    """Noeud Scorer : matrice de confusion + statistiques par classe, journalisees dans MLflow."""
    cm = confusion_matrix(yv, pred, labels=['0', '1'])
    p, r, f, s = precision_recall_fscore_support(yv, pred, labels=['0', '1'], zero_division=0)
    print(f'\n== Scorer : {nom}  ({duree:.2f} s)')
    print(f"   matrice      predit 0  predit 1   total\n   reel 0      {cm[0,0]:8d}  {cm[0,1]:8d}  {cm[0].sum():6d}"
          f"\n   reel 1      {cm[1,0]:8d}  {cm[1,1]:8d}  {cm[1].sum():6d}")
    print('   classe  Precision  Recall  F-measure')
    for i, c in enumerate(['0', '1']):
        print(f'   {c:>6}  {p[i]:9.3f}  {r[i]:6.3f}  {f[i]:9.3f}')
    print(f'   exactitude (accuracy) : {accuracy_score(yv, pred):.3f}')
    ConfusionMatrixDisplay(cm, display_labels=['0', '1']).plot(cmap='Blues', colorbar=False)
    plt.title(nom); fichier = f"reports/confusion_{nom.replace(' ', '_').lower()}.png"
    plt.savefig(fichier, dpi=100, bbox_inches='tight'); plt.close()
    with mlflow.start_run(run_name=f'knime-equivalent | {nom}'):
        mlflow.log_params({'outil': 'knime (equivalent python)', **params})
        mlflow.log_metrics({'f1': f[1], 'precision': p[1], 'recall': r[1],
                            'accuracy': accuracy_score(yv, pred), 'duree_s': duree})
        mlflow.set_tags({'protocole': params.get('partage', ''), **(extra_tags or {})})
        mlflow.log_artifact(fichier)
    return f[1]


mode = sys.argv[1] if len(sys.argv) > 1 else 'tout'

if mode in ('scorers', 'tout'):
    # noeud 3 : Table Partitioner, relatif 75 %, stratifie sur fraude, graine 42
    Xtr, Xte, ytr, yte = train_test_split(X, y, train_size=0.75, stratify=y, random_state=GRAINE)
    print(f'noeud 3 : sortie haute {len(ytr)} lignes ({(ytr == "1").sum()} fraudes) | '
          f'sortie basse {len(yte)} lignes ({(yte == "1").sum()} fraudes)')
    modeles = {
        'Logistic Regression': (LogisticRegression(max_iter=1000), {}),
        'Random Forest': (RandomForestClassifier(n_estimators=100, random_state=GRAINE),
                          {'n_modeles': 100, 'graine': GRAINE}),
        'Gradient Boosted Trees': (GradientBoostingClassifier(n_estimators=100, max_depth=4,
                                                              learning_rate=0.1, random_state=GRAINE),
                                   {'n_modeles': 100, 'profondeur': 4, 'taux': 0.1}),
    }
    for nom, (m, hp) in modeles.items():                   # Learner -> Predictor -> Scorer
        t0 = time.perf_counter(); m.fit(Xtr, ytr); duree = time.perf_counter() - t0
        scorer(nom, yte, m.predict(Xte), duree,
               {'modele': nom, 'partage': '75/25 stratifie seed 42', **hp})

if mode in ('automl', 'tout'):
    # noeud 13 : composant AutoML (partage 80/20 stratifie, reglage par validation croisee)
    Xtr, Xte, ytr, yte = train_test_split(X, y, train_size=0.8, stratify=y, random_state=GRAINE)
    yb_tr = (ytr == '1').astype(int)                       # XGBoost veut des classes 0/1 numeriques
    cv = StratifiedKFold(5, shuffle=True, random_state=GRAINE)
    familles = {
        'Logistic Regression': (make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)),
                                {'logisticregression__C': [0.1, 1, 10]}),
        'Decision Tree': (DecisionTreeClassifier(random_state=GRAINE), {'max_depth': [4, 8, 12, None]}),
        'Random Forest': (RandomForestClassifier(random_state=GRAINE),
                          {'n_estimators': [100, 300], 'max_depth': [8, 16, None]}),
        'Gradient Boosted Trees': (GradientBoostingClassifier(random_state=GRAINE),
                                   {'n_estimators': [100, 300], 'max_depth': [3, 4], 'learning_rate': [0.05, 0.1]}),
        'XGBoost Trees': (XGBClassifier(random_state=GRAINE, verbosity=0),
                          {'n_estimators': [100, 300], 'max_depth': [3, 6], 'learning_rate': [0.05, 0.1]}),
    }
    classement = []
    t_total = time.perf_counter()
    for nom, (m, grille) in familles.items():
        g = GridSearchCV(m, grille, scoring='f1', cv=cv, n_jobs=-1).fit(Xtr, yb_tr)
        classement.append((g.best_score_, nom, g.best_params_, g.best_estimator_))
        print(f'   {nom:24s} F1 validation croisee = {g.best_score_:.4f} | {g.best_params_}')
    duree = time.perf_counter() - t_total
    classement.sort(key=lambda t: t[0], reverse=True)
    score_cv, nom, params, meilleur = classement[0]
    print(f'composant AutoML : modele retenu = {nom} (F1 validation croisee {score_cv:.4f}), {duree:.0f} s')
    pred = np.where(meilleur.predict(Xte) == 1, '1', '0')
    with open('reports/automl_classement.json', 'w') as fh:
        json.dump([{'modele': n, 'f1_cv': round(s, 4), 'params': {k: str(v) for k, v in p.items()}}
                   for s, n, p, _ in classement], fh, indent=2)
    joblib.dump(meilleur, 'models/knime-automl-equivalent.joblib')   # noeud 14 : Workflow Writer
    scorer(f'AutoML {nom}', yte, pred, duree,
           {'modele': f'AutoML -> {nom}', 'partage': '80/20 stratifie seed 42', 'f1_cv': round(score_cv, 4)},
           {'classement': ' > '.join(f'{n} {s:.3f}' for s, n, _, _ in classement)})
