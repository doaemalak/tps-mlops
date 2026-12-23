"""F12 : joint les graphiques d'explication et la fiche modele a l'execution du modele de production."""
import sys
from mlflow import MlflowClient
sys.path.insert(0, 'src')
from commun import params
from suivi import connecter

P = connecter(params()); client = MlflowClient(); nom = P['mlflow']['modele_rf']
v = client.get_model_version_by_alias(nom, 'production')
for f in ('shap_medicament.png', 'shap_global.png', 'pdp_ice.png'):
    client.log_artifact(v.run_id, f'reports/{f}', artifact_path='explications')
client.log_artifact(v.run_id, 'MODEL_CARD.md')
client.set_tag(v.run_id, 'revue', 'a valider par le metier')
print(f"{nom}@production -> version {v.version}, run {v.run_id}")
print('artefacts :', [a.path for a in client.list_artifacts(v.run_id) if a.path != 'model'], [a.path for a in client.list_artifacts(v.run_id, 'explications')])
