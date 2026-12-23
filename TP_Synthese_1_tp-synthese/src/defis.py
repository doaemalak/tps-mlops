"""Defis bonus : decoupage par molecule, quasi-doublons train/test, variable tiree du texte.

(L'apport des variables construites se mesure avec src/comparer.py sans_X / avec_X ;
 le choix de l'algorithme en ligne de commande avec mlflow run -P choix_algorithme=...)
"""
import sys, numpy as np, pandas as pd
from sklearn.model_selection import train_test_split, GroupShuffleSplit
from sklearn.metrics import f1_score
sys.path.insert(0, 'src')
from variables import charger_brut, preparer_tableau, separer, VARIABLES
from algorithmes import construire

ALGOS = ['regression_logistique', 'arbre_decision', 'gradient_boosting', 'hist_gradient_boosting']
brut = charger_brut()
X, y = separer(preparer_tableau(brut))
dci = brut['DCI1'].astype(str).str.strip().str.upper()


def f1(algo, Xtr, Xte, ytr, yte):
    return f1_score(yte, construire(algo).fit(Xtr, ytr).predict(Xte))


# 1. quasi-doublons : lignes identiques hors code-barres, presentes des deux cotes du decoupage
cle = pd.util.hash_pandas_object(brut.drop(columns=['CODE', 'PRINCEPS_GENERIQUE']), index=False)
itr, ite = train_test_split(brut.index, test_size=0.25, random_state=42)
jumeaux = cle.loc[ite].isin(set(cle.loc[itr]))
print(f'[doublons] {int(jumeaux.sum())} lignes de test sur {len(ite)} ({jumeaux.mean():.1%}) ont un '
      f'jumeau identique (hors code-barres) dans le train')
mol = dci.loc[ite].isin(set(dci.loc[itr]))
print(f'[doublons] {mol.mean():.1%} des lignes de test ont leur molecule deja vue a l\'entrainement')

# 2. decoupage honnete : toutes les lignes d'une molecule du meme cote
gss = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=42)
gtr, gte = next(gss.split(X, y, groups=dci))
print(f'\n[groupes] test : {len(gte)} lignes, {dci.iloc[gte].nunique()} molecules jamais vues a '
      f"l'entrainement")
print(f"{'algorithme':24s} {'F1 aleatoire':>13s} {'F1 par molecule':>16s} {'ecart':>7s} "
      f"{'F1 sur jumeaux':>15s} {'F1 sans jumeaux':>16s}")
Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.25, random_state=42)
for algo in ALGOS:
    modele = construire(algo).fit(Xtr, ytr)
    pred = pd.Series(modele.predict(Xte), index=Xte.index)
    a = f1_score(yte, pred)
    g = f1(algo, X.iloc[gtr], X.iloc[gte], y.iloc[gtr], y.iloc[gte])
    j = f1_score(yte[jumeaux.values], pred[jumeaux.values])
    s = f1_score(yte[~jumeaux.values], pred[~jumeaux.values])
    print(f'{algo:24s} {a:13.4f} {g:16.4f} {g - a:+7.4f} {j:15.4f} {s:16.4f}')

# 3. variable tiree du texte : forme galenique regroupee en familles (aucune cible utilisee)
forme = brut['FORME'].astype(str).str.upper()
familles = {'injectable': 'INJECT|PERFUSION', 'orale_solide': 'COMPRIME|GELULE|CAPSULE|DRAGEE',
            'orale_liquide': 'BUVABLE|SIROP|SUSPENSION', 'locale': 'CREME|POMMADE|GEL|COLLYRE|SUPPO'}
Xt = X.copy()
for nom, motif in familles.items():
    Xt[f'forme_{nom}'] = forme.str.contains(motif, regex=True).astype('float64')
Xt['freq_forme'] = forme.map(forme.value_counts()).astype('float64')    # effectif de la forme
print(f'\n[texte] variables ajoutees : {[c for c in Xt.columns if c not in VARIABLES]}')
Xttr, Xtte = Xt.loc[Xtr.index], Xt.loc[Xte.index]
for algo in ALGOS:
    a, t = f1(algo, Xtr, Xte, ytr, yte), f1(algo, Xttr, Xtte, ytr, yte)
    print(f'{algo:24s} F1 sans texte {a:.4f} | avec FORME {t:.4f} | apport {t - a:+.4f}')
