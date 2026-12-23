"""C6 : appelle le service du port 8000 avec le medicament personnel, puis sans la variable dosage."""
import json, sys
import requests
sys.path.insert(0, 'src')
from commun import lire_brut, ligne_medicament, params
from preparation import construire_variables, VARIABLES

P = params()
url = f"http://127.0.0.1:{P['services']['rf']}/invocations"
brut = lire_brut()
x = construire_variables(brut).loc[ligne_medicament(brut, P).index, VARIABLES].iloc[0].to_dict()
x = {k: (int(v) if k in ('generique', 'nb_meme_dci', 'injectable', 'comprime') else float(v)) for k, v in x.items()}
for titre, ligne in (('requete valide', x), ('requete sans dosage', {k: v for k, v in x.items() if k != 'dosage'})):
    corps = {'dataframe_records': [ligne]}
    r = requests.post(url, json=corps, timeout=30)
    texte = r.text if len(r.text) < 400 else r.text[:90] + ' [...] ' + r.text[-230:]   # le message utile est a la fin
    print(f'--- {titre}\ncorps : {json.dumps(corps)}\nHTTP {r.status_code}\nreponse : {texte}')
