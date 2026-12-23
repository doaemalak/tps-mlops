"""Commun a la phase F : modele de reference (donnees v1), jeux de donnees, medicament personnel."""
import sys
import joblib
sys.path.insert(0, 'src')
from commun import lire_brut, ligne_medicament, params
from preparation import construire_variables, VARIABLES
from suivi import jeux, version_donnees

P = params(); G = P['graine']
if version_donnees(P)[0] != 'donnees-v1':
    raise SystemExit('La phase F porte sur les donnees v1 : git checkout donnees-v1 -- <pointeur> ; dvc checkout ; dvc repro')
modele = joblib.load(P['modele']['fichier'])
Xtr, ytr, Xte, yte = jeux(P)
brut = lire_brut()
ligne = ligne_medicament(brut, P)
CAS = construire_variables(brut).loc[ligne.index, VARIABLES]
proba = lambda d, m=modele: float(m.predict_proba(d)[0, 1])
