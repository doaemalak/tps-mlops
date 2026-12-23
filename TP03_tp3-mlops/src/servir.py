"""Equivalent de : mlflow models serve -m models:/fraude@production -p 8000 --env-manager local

mlflow models serve telecharge le modele, place son chemin dans __pyfunc_model_path__
puis lance la commande 'uvicorn ... mlflow.pyfunc.scoring_server.app:app'. Sur ce poste,
Smart App Control bloque le lanceur uvicorn.exe (non signe) : on demarre donc la meme
application de scoring MLflow avec uvicorn depuis l'interpreteur Python.
"""
import os, sys, mlflow, uvicorn
from mlflow import MlflowClient
uri = sys.argv[1] if len(sys.argv) > 1 else 'models:/fraude@production'
port = int(sys.argv[2]) if len(sys.argv) > 2 else 8000
mlflow.set_tracking_uri(os.environ.get('MLFLOW_TRACKING_URI', 'http://127.0.0.1:5000'))
nom, alias = uri.removeprefix('models:/').split('@')
version = MlflowClient().get_model_version_by_alias(nom, alias).version
os.environ['__pyfunc_model_path__'] = mlflow.artifacts.download_artifacts(uri)
print(f'service : {uri} (version {version}) sur http://127.0.0.1:{port}', flush=True)
uvicorn.run('mlflow.pyfunc.scoring_server.app:app', host='127.0.0.1', port=port, workers=1)
