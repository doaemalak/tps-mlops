"""Catalogue des algorithmes compares (RandomForest et LightGBM interdits par le cahier des charges).

Les modeles sensibles a l'echelle des variables (distances, marges, descente de gradient)
sont places dans un Pipeline derriere un StandardScaler : la normalisation est apprise sur
le seul jeu d'entrainement, a chaque fit, donc aucune information du test ne fuit.
Les arbres et le bayesien naif gaussien n'en ont pas besoin.
"""
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.neighbors import KNeighborsClassifier
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import GradientBoostingClassifier, HistGradientBoostingClassifier
from sklearn.svm import SVC
from sklearn.naive_bayes import GaussianNB
from sklearn.neural_network import MLPClassifier

# nom -> (famille, besoin de mise a l'echelle, constructeur(hyperparametres, graine))
CATALOGUE = {
    'regression_logistique': ('modele lineaire', True,
        lambda h, s: LogisticRegression(C=h.get('C', 1.0), max_iter=2000)),
    'knn': ('plus proches voisins', True,
        lambda h, s: KNeighborsClassifier(n_neighbors=h.get('n_neighbors', 15))),
    'arbre_decision': ('arbre de decision seul', False,
        lambda h, s: DecisionTreeClassifier(max_depth=h.get('max_depth', 10), random_state=s)),
    'gradient_boosting': ('boosting de gradient', False,
        lambda h, s: GradientBoostingClassifier(n_estimators=h.get('n_estimators', 300),
                                                learning_rate=h.get('learning_rate', 0.1),
                                                max_depth=h.get('max_depth', 3), random_state=s)),
    'hist_gradient_boosting': ('boosting de gradient', False,
        lambda h, s: HistGradientBoostingClassifier(max_iter=h.get('max_iter', 300),
                                                    learning_rate=h.get('learning_rate', 0.1),
                                                    max_leaf_nodes=h.get('max_leaf_nodes', 31),
                                                    random_state=s)),
    'svm_rbf': ('machine a vecteurs de support', True,
        lambda h, s: SVC(C=h.get('C', 1.0), kernel='rbf', random_state=s)),
    'bayes_naif': ('bayesien naif', False,
        lambda h, s: GaussianNB()),
    'reseau_neurones': ('reseau de neurones simple', True,
        lambda h, s: MLPClassifier(hidden_layer_sizes=tuple(h.get('couches', [32, 16])),
                                   max_iter=h.get('max_iter', 1000), early_stopping=True,
                                   random_state=s)),
}


def construire(nom, hyperparametres=None, graine=42):
    """Renvoie un estimateur scikit-learn pret a entrainer (avec mise a l'echelle si besoin)."""
    if nom not in CATALOGUE:
        raise SystemExit(f"algorithme inconnu : {nom} (choix : {', '.join(CATALOGUE)})")
    famille, echelle, fabrique = CATALOGUE[nom]
    modele = fabrique(hyperparametres or {}, graine)
    return make_pipeline(StandardScaler(), modele) if echelle else modele
