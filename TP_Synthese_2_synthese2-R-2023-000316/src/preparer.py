"""Etape 1 du pipeline : valide le fichier brut, construit les variables, decoupe en train / test."""
import os, sys
from sklearn.model_selection import train_test_split
sys.path.insert(0, 'src')
from commun import params, lire_brut
from preparation import construire_variables, CIBLE
from validation import exiger_conforme

P = params()
brut = lire_brut()
exiger_conforme(brut, P['validation'])
tableau = construire_variables(brut)
train, test = train_test_split(tableau, test_size=P['preparation']['test_size'],
                               stratify=tableau[CIBLE], random_state=P['graine'])
os.makedirs(os.path.dirname(P['donnees']['train']), exist_ok=True)
train.to_csv(P['donnees']['train'], index=False, lineterminator='\n')    # LF : meme empreinte sur toute machine
test.to_csv(P['donnees']['test'], index=False, lineterminator='\n')
print(f"preparation : {len(train)} lignes d'entrainement, {len(test)} de test (graine {P['graine']})")
