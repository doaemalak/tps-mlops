"""E4 : construit le flux Node-RED (surveillance du service du port 8000 chaque minute) et le deploie par l'API.

Puis exporte le flux deploye, formate, dans nodered/flows.json.
"""
import json, sys
import requests
sys.path.insert(0, 'src')
from commun import lire_brut, ligne_medicament, params
from preparation import construire_variables, VARIABLES

P = params(); NR = 'http://127.0.0.1:1880'; MAT = P['matricule']
brut = lire_brut()
x = construire_variables(brut).loc[ligne_medicament(brut, P).index, VARIABLES].iloc[0].to_dict()
x = {k: (int(v) if k in ('generique', 'nb_meme_dci', 'injectable', 'comprime') else float(v)) for k, v in x.items()}
corps = json.dumps({'dataframe_records': [x]})
nom_med = ligne_medicament(brut, P)['NOM'].iloc[0]


def debug(id, nom, x_, y):
    return {'id': id, 'type': 'debug', 'z': 'alerte', 'name': nom, 'active': True, 'tosidebar': True, 'console': False,
            'tostatus': True, 'complete': 'payload', 'targetType': 'msg', 'statusVal': 'payload', 'statusType': 'auto',
            'x': x_, 'y': y, 'wires': []}


def change(id, nom, texte, x_, y, sortie):
    return {'id': id, 'type': 'change', 'z': 'alerte', 'name': nom,
            'rules': [{'t': 'set', 'p': 'payload', 'pt': 'msg', 'to': texte, 'tot': 'jsonata'}],
            'action': '', 'property': '', 'from': '', 'to': '', 'reg': False, 'x': x_, 'y': y, 'wires': [[sortie]]}


noeuds = [
    {'id': 'alerte', 'type': 'tab', 'label': f'Surveillance {MAT}', 'disabled': False, 'info': ''},
    {'id': 'minute', 'type': 'inject', 'z': 'alerte', 'name': 'Chaque minute', 'props': [{'p': 'payload'}],
     'repeat': '60', 'crontab': '', 'once': True, 'onceDelay': 2, 'topic': '', 'payload': corps, 'payloadType': 'json',
     'x': 150, 'y': 120, 'wires': [['service']]},
    {'id': 'service', 'type': 'http request', 'z': 'alerte', 'name': 'Service port 8000', 'method': 'POST', 'ret': 'obj',
     'paytoqs': 'ignore', 'url': f"http://127.0.0.1:{P['services']['rf']}/invocations", 'tls': '', 'persist': False,
     'proxy': '', 'insecureHTTPParser': False, 'authType': '', 'senderr': False, 'headers': [], 'x': 360, 'y': 120,
     'wires': [['aiguillage']]},
    {'id': 'aiguillage', 'type': 'switch', 'z': 'alerte', 'name': 'Prediction = 1 ?', 'property': 'payload.predictions[0]',
     'propertyType': 'msg', 'rules': [{'t': 'eq', 'v': '1', 'vt': 'num'}, {'t': 'eq', 'v': '0', 'vt': 'num'}],
     'checkall': 'true', 'repair': False, 'outputs': 2, 'x': 570, 'y': 120, 'wires': [['message'], ['normal']]},
    change('message', "Message d'alerte", f"'ALERTE {nom_med} : prediction ' & $string(payload.predictions[0]) & ' (non rembourse) - {MAT}'", 790, 80, 'debug_alerte'),
    change('normal', 'Pas d alerte', f"'{nom_med} : prediction 0, pas d alerte'", 790, 160, 'debug_normal'),
    debug('debug_alerte', 'Alerte', 1010, 80), debug('debug_normal', 'Normal', 1010, 160),
    {'id': 'erreur', 'type': 'catch', 'z': 'alerte', 'name': 'Service injoignable', 'scope': ['service'], 'uncaught': False,
     'x': 160, 'y': 240, 'wires': [['message_erreur']]},
    change('message_erreur', 'Message panne', "'SERVICE INJOIGNABLE : ' & error.message", 390, 240, 'debug_panne'),
    debug('debug_panne', 'Panne', 620, 240),
]
r = requests.post(f'{NR}/flows', json={'flows': noeuds}, headers={'Node-RED-Deployment-Type': 'full', 'Node-RED-API-Version': 'v2'})
r.raise_for_status()
deploye = requests.get(f'{NR}/flows').json()
json.dump(deploye, open('nodered/flows.json', 'w', encoding='utf-8', newline='\n'), indent=4, ensure_ascii=False)
print('flux deploye :', len(deploye), 'objets ; ordre : Chaque minute (inject) -> Service port 8000 (http request) -> Prediction = 1 ? (switch) -> Message d alerte (change) -> Alerte (debug)')
