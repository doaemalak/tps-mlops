import sys
from mlflow import MlflowClient
import mlflow, pandas as pd
mlflow.set_tracking_uri('http://127.0.0.1:5000')
c = MlflowClient()
candidate = sys.argv[1] if len(sys.argv) > 1 else '2'   # version promue puis retiree
stable = sys.argv[2] if len(sys.argv) > 2 else '1'      # version de repli
# montant en float : la signature du modele impose le type double
X = pd.DataFrame([{'montant': 8500.0, 'anciennete': 3, 'freq_24h': 9, 'nuit': 1},
                  {'montant': 1500.0, 'anciennete': 20, 'freq_24h': 5, 'nuit': 1}])

def servir():                                   # le "client" : ne connait que l'alias
    m = mlflow.pyfunc.load_model('models:/fraude@production')
    proba = m.get_raw_model().predict_proba(X)[:, 1]
    v = c.get_model_version_by_alias('fraude', 'production').version
    print(f'servi : {m.predict(X)} | version {v} | P(fraude) = {proba.round(3)}')

c.set_registered_model_alias('fraude', 'production', candidate)   # on promeut la candidate
servir()
c.set_registered_model_alias('fraude', 'production', stable)      # retour arriere immediat
servir()
