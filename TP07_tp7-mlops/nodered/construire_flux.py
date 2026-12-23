"""Construit les deux flux Node-RED du TP 7 (etapes 7 et 8) et les deploie par l'API d'administration.

Memes noeuds et memes reglages que ceux poses a la souris dans l'enonce ; l'API d'administration
(POST /flows) remplace le bouton Deploy. Le flux deploye s'exporte ensuite en nodered/flows.json.

Usage : python nodered/construire_flux.py <id du deploiement Prefect> [--otherwise]
  --otherwise : reproduit la version fautive de l'etape 8 (regle 2 du switch = otherwise)
"""
import json, sys, pathlib, requests

NR = 'http://127.0.0.1:1880'
ID_DEPLOIEMENT = sys.argv[1]
OTHERWISE = '--otherwise' in sys.argv
ALERTES = str(pathlib.Path(__file__).resolve().parents[1] / 'reports' / 'alertes.log')
CORPS = '{"dataframe_records":[{"montant":8500.0,"anciennete":3,"freq_24h":9,"nuit":1}]}'


def inject(id, z, nom, x, y, fil, payload='{}', repeat=''):
    return {'id': id, 'type': 'inject', 'z': z, 'name': nom, 'props': [{'p': 'payload'}],
            'repeat': repeat, 'crontab': '', 'once': False, 'onceDelay': 0.1, 'topic': '',
            'payload': payload, 'payloadType': 'json', 'x': x, 'y': y, 'wires': [fil]}


def http(id, z, nom, url, x, y, fil):
    return {'id': id, 'type': 'http request', 'z': z, 'name': nom, 'method': 'POST', 'ret': 'obj',
            'paytoqs': 'ignore', 'url': url, 'tls': '', 'persist': False, 'proxy': '',
            'insecureHTTPParser': False, 'authType': '', 'senderr': False, 'headers': [],
            'x': x, 'y': y, 'wires': [fil]}


def change(id, z, nom, valeur, type_valeur, x, y, fil):
    return {'id': id, 'type': 'change', 'z': z, 'name': nom,
            'rules': [{'t': 'set', 'p': 'payload', 'pt': 'msg', 'to': valeur, 'tot': type_valeur}],
            'action': '', 'property': '', 'from': '', 'to': '', 'reg': False, 'x': x, 'y': y, 'wires': [fil]}


def debug(id, z, nom, x, y):
    return {'id': id, 'type': 'debug', 'z': z, 'name': nom, 'active': True, 'tosidebar': True,
            'console': False, 'tostatus': True, 'complete': 'payload', 'targetType': 'msg',
            'statusVal': 'payload', 'statusType': 'auto', 'x': x, 'y': y, 'wires': []}


flux1 = [
    {'id': 'flux1', 'type': 'tab', 'label': "Réentraîner d'un clic", 'disabled': False, 'info': ''},
    inject('f1_inject', 'flux1', 'Lancer le réentraînement', 190, 120, ['f1_prefect']),
    http('f1_prefect', 'flux1', 'Prefect : créer une exécution',
         f'http://127.0.0.1:4200/api/deployments/{ID_DEPLOIEMENT}/create_flow_run', 470, 120, ['f1_resume']),
    change('f1_resume', 'flux1', 'Résumé',
           "'Exécution ' & payload.name & ' créée, état : ' & payload.state.name",
           'jsonata', 690, 120, ['f1_debug']),
    debug('f1_debug', 'flux1', 'Réponse de Prefect', 880, 120),
]

regle2 = {'t': 'else'} if OTHERWISE else {'t': 'eq', 'v': '0', 'vt': 'num'}
flux2 = [
    {'id': 'flux2', 'type': 'tab', 'label': 'Surveiller le modèle', 'disabled': False, 'info': ''},
    inject('f2_inject', 'flux2', 'Toutes les 10 s', 150, 100, ['f2_modele'], payload=CORPS, repeat='10'),
    http('f2_modele', 'flux2', 'Modèle : /invocations', 'http://127.0.0.1:8101/invocations',
         360, 100, ['f2_switch']),
    {'id': 'f2_switch', 'type': 'switch', 'z': 'flux2', 'name': 'Fraude prédite ?',
     'property': 'payload.predictions[0]', 'propertyType': 'msg',
     'rules': [{'t': 'eq', 'v': '1', 'vt': 'num'}, regle2], 'checkall': 'true', 'repair': False,
     'outputs': 2, 'x': 570, 'y': 100, 'wires': [['f2_alerte'], ['f2_normale']]},
    change('f2_alerte', 'flux2', "Message d'alerte", 'Transaction suspecte : 8500 MAD la nuit', 'str',
           780, 80, ['f2_dbg_fraude']),
    debug('f2_dbg_fraude', 'flux2', 'Alerte fraude', 980, 80),
    debug('f2_normale', 'flux2', 'Transaction normale', 790, 140),
    {'id': 'f2_catch', 'type': 'catch', 'z': 'flux2', 'name': "Erreur d'appel", 'scope': ['f2_modele'],
     'uncaught': False, 'x': 150, 'y': 240, 'wires': [['f2_horodater']]},
    change('f2_horodater', 'flux2', "Horodater l'incident",
           "$now() & ' ALERTE service du modele indisponible : ' & error.message", 'jsonata',
           370, 240, ['f2_dbg_service', 'f2_fichier']),
    debug('f2_dbg_service', 'flux2', 'Alerte service', 600, 220),
    {'id': 'f2_fichier', 'type': 'file', 'z': 'flux2', 'name': 'reports/alertes.log', 'filename': ALERTES,
     'filenameType': 'str', 'appendNewline': True, 'createDir': True, 'overwriteFile': 'false',
     'encoding': 'none', 'x': 620, 'y': 270, 'wires': [[]]},
]

r = requests.post(f'{NR}/flows', json={'flows': flux1 + flux2},
                  headers={'Node-RED-Deployment-Type': 'full', 'Node-RED-API-Version': 'v2'}, timeout=30)
r.raise_for_status()
print('flux deployes :', len(flux1) - 1, 'noeuds (flux 1) +', len(flux2) - 1, 'noeuds (flux 2)',
      '| regle 2 du switch :', 'otherwise' if OTHERWISE else '== 0', '| revision', r.json().get('rev'))
