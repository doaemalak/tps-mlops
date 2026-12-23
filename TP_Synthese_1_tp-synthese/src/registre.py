"""Phase D : versions, alias, description, prediction par alias, promotion puis retour arriere."""
import sys, yaml, mlflow
from mlflow import MlflowClient
sys.path.insert(0, 'src')
from exemples import variables_pour, EXEMPLES

P = yaml.safe_load(open('params.yaml'))['mlflow']
NOM = P['modele_enregistre']
mlflow.set_tracking_uri(P['tracking_uri'])
c = MlflowClient()

# 1. versions et leur F1 (lu sur le run qui a produit chaque version)
versions = []
for v in c.search_model_versions(f"name='{NOM}'"):
    run = c.get_run(v.run_id)
    versions.append((run.data.metrics['f1'], int(v.version), run.data.params.get('algorithme', '?')))
versions.sort(reverse=True)
print(f'versions de {NOM} :')
for f1, num, algo in sorted(versions, key=lambda t: t[1]):
    print(f'  version {num} : {algo:24s} F1 = {f1:.4f}')
(f1_best, best, algo_best), (f1_cand, cand, algo_cand) = versions[0], versions[1]

# 2. alias et description
c.set_registered_model_alias(NOM, 'production', best)
c.set_registered_model_alias(NOM, 'staging', cand)
c.update_model_version(NOM, best, description=(
    f'{algo_best}, F1 test {f1_best:.4f} (seuil 0.75). Meilleur F1 de la comparaison des '
    f'algorithmes ; promu en production.'))
c.set_model_version_tag(NOM, best, 'validation', 'F1 >= seuil, revue binome')
print(f'alias : production -> v{best} ({algo_best}), staging -> v{cand} ({algo_cand})')

# 3. le client : ne connait que l'alias ; cette fonction ne change jamais
X, infos = variables_pour()


def servir(contexte):
    m = mlflow.pyfunc.load_model(f'models:/{NOM}@production')
    version = c.get_model_version_by_alias(NOM, 'production').version
    proba = m.get_raw_model().predict_proba(X)[:, 1].round(4)
    print(f'[{contexte:16s}] version {version} repond : predictions {m.predict(X).tolist()} '
          f'| P(generique) = {proba.tolist()}')


print('exemples : ' + ' ; '.join(f"{n} ({g})" for n, g in infos.values))
servir('production')
c.set_registered_model_alias(NOM, 'production', cand)          # promotion de la candidate
servir('promotion')
c.set_registered_model_alias(NOM, 'production', best)          # retour arriere
servir('retour arriere')
print(f"alias final : production -> v{c.get_model_version_by_alias(NOM, 'production').version}, "
      f"staging -> v{c.get_model_version_by_alias(NOM, 'staging').version}")
