"""C7 : ce que devient nb_meme_dci quand on applique la preparation a une seule ligne, comme une application le ferait."""
import sys
import mlflow
sys.path.insert(0, 'src')
from commun import lire_brut, ligne_medicament, params
from preparation import construire_variables, VARIABLES
from suivi import connecter

P = connecter(params())
modele = mlflow.sklearn.load_model(f"models:/{P['mlflow']['modele_rf']}@production")
brut = lire_brut()
ligne = ligne_medicament(brut, P)
fichier = construire_variables(brut).loc[ligne.index, VARIABLES]
seule = construire_variables(ligne)[VARIABLES]
for nom, x in (('calcule sur tout le fichier', fichier), ('calcule sur la ligne seule', seule)):
    print(f"{nom:28s} nb_meme_dci {int(x['nb_meme_dci'].iloc[0]):3d} | probabilite {modele.predict_proba(x)[0, 1]:.4f}")
nouveau = seule.copy()
for n in (1, 5, 50, 157):
    nouveau['nb_meme_dci'] = n
    print(f"  nb_meme_dci = {n:3d} : probabilite {modele.predict_proba(nouveau)[0, 1]:.4f}")
