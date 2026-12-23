"""Registre : place les alias et interroge le modele par son alias sur le medicament personnel.

  python src/registre.py alias production 2      place l'alias production sur la version 2
  python src/registre.py predire production      charge models:/...@production et predit le medicament personnel
  python src/registre.py signature production    affiche la signature du modele
"""
import sys
import mlflow
from mlflow import MlflowClient
sys.path.insert(0, 'src')
from commun import lire_brut, ligne_medicament, params
from preparation import construire_variables, VARIABLES
from suivi import connecter, version_donnees

P = connecter(params()); NOM = P['mlflow']['modele_rf']; client = MlflowClient()
action = sys.argv[1]
if action == 'alias':
    client.set_registered_model_alias(NOM, sys.argv[2], sys.argv[3])
for v in client.search_model_versions(f"name='{NOM}'", order_by=['version_number ASC']):
    if action == 'alias':                    # search_model_versions ne renvoie pas les alias
        complet = client.get_model_version(NOM, v.version)
        print(f"version {v.version} : alias {list(complet.aliases)} | donnees {client.get_run(v.run_id).data.tags.get('donnees_version')}")
if action == 'predire':
    alias = sys.argv[2]
    uri = f'models:/{NOM}@{alias}'
    modele = mlflow.sklearn.load_model(uri)
    brut = lire_brut()
    X = construire_variables(brut)[VARIABLES]
    ligne = ligne_medicament(brut, P)
    x = X.loc[ligne.index]
    v = client.get_model_version_by_alias(NOM, alias)
    print(f"{uri} -> version {v.version} (entrainee sur {client.get_run(v.run_id).data.tags.get('donnees_version')}) ; donnees lues : {version_donnees(P)[0]}")
    print(f"medicament personnel : {ligne['NOM'].iloc[0]} | CODE {ligne['CODE'].iloc[0]} | nb_meme_dci {int(x['nb_meme_dci'].iloc[0])}")
    print(f"probabilite de non remboursement : {modele.predict_proba(x)[0, 1]:.4f} | classe predite : {modele.predict(x)[0]}")
if action == 'signature':
    info = mlflow.models.get_model_info(f'models:/{NOM}@{sys.argv[2]}')
    print(info.signature)
    entrees = info.signature.inputs.inputs
    print('nombre d entrees :', len(entrees))
    for e in entrees:
        print(f'  {e.name:12s} {e.type}')
    print('exemple d entree journalise :', info.saved_input_example_info is not None and info.saved_input_example_info.get('artifact_path'))
