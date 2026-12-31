"""Construit le flux Node-RED (tableau de bord + alertes) et le déploie -> nodered/flows.json

  POST /amizik/evenement  <- flux Prefect (fin de mois ou échec)
  GET  /amizik            tableau de bord : API, version, mois traité, verdict, Recall des mois, alertes
  toutes les 30 s         GET /health de l'API ; alerte si elle ne répond pas
  Les alertes sont écrites dans rapports/alertes.log.
"""
import json
import os
from pathlib import Path

import requests
from dotenv import load_dotenv

RACINE = Path(__file__).resolve().parents[1]
load_dotenv(RACINE / ".env")
NR, API = os.getenv("NODE_RED_URL", "http://127.0.0.1:1880"), os.getenv("API_URL", "http://127.0.0.1:8000")

RECEVOIR = """
const m = msg.payload;
if (!m || typeof m !== 'object' || !m.statut) { msg.statusCode = 400; msg.payload = 'statut attendu'; return [msg, null]; }
if (m.statut === 'ok') flow.set('etat', m);
flow.set('dernier', { statut: m.statut, mois: m.mois, fin: m.fin });
const alertes = (m.alertes || []).map(a => ({ quand: m.fin, mois: m.mois, texte: a }));
flow.set('alertes', alertes.concat(flow.get('alertes') || []).slice(0, 40));
msg.payload = { recu: true, alertes: alertes.length };
return [msg, alertes.length ? { payload: alertes.map(a => `${a.quand} [${a.mois}] ALERTE ${a.texte}`).join('\\n') } : null];
"""
SANTE = """
const ok = msg.statusCode === 200, avant = flow.get('sante');
flow.set('sante', { ok, version: ok ? msg.payload.version_modele : null, quand: new Date().toLocaleString('fr-FR') });
if (ok || (avant && !avant.ok)) return null;          // une seule alerte par panne
const a = { quand: new Date().toLocaleString('fr-FR'), mois: '-', texte: "l'API ne répond pas" };
flow.set('alertes', [a].concat(flow.get('alertes') || []).slice(0, 40));
return { payload: `${a.quand} [-] ALERTE ${a.texte}` };
"""
PREPARER = """
const e = flow.get('etat') || {}, f = x => x == null ? '–' : x.toFixed(3).replace('.', ',');
const s = flow.get('sante') || { ok: false }, d = flow.get('dernier') || {};
msg.payload = { ok: s.ok, version: s.version || '–', quand: s.quand || '–', mois: e.mois || '–', verdict: e.verdict || '–',
  methode: e.nouveau_champion_methode || '–', recall: f(e.champion == null ? e.challenger : e.champion), popularite: f(e.popularite),
  echec: d.statut === 'echec', dernier: d,
  lignes: (e.historique || []).map(h => ({ mois: h.mois, pop: f(h.popularite), champ: f(h.champion), chal: f(h.challenger),
    verdict: h.verdict, suite: h.nouveau_champion_methode + ' v' + h.nouveau_champion_version })),
  alertes: (flow.get('alertes') || []).slice(0, 14) };
msg.headers = { 'content-type': 'text/html; charset=utf-8' };
return msg;
"""
PAGE = """<!doctype html><html lang="fr"><meta charset="utf-8"><meta http-equiv="refresh" content="30"><title>AmiZik, suivi</title>
<style>body{font:16px/1.5 "Segoe UI",sans-serif;margin:32px auto;max-width:1080px;padding:0 20px;color:#1d2433;background:#f6f7f9}
h1{font-size:26px;margin:0 0 20px}h2{font-size:18px;margin:28px 0 8px}dl{display:grid;grid-template-columns:repeat(5,1fr);gap:1px;background:#d9dde5;border:1px solid #d9dde5;margin:0}
dl div{background:#fff;padding:14px 16px}dt{font-size:13px;color:#5a6479}dd{margin:2px 0 0;font-size:21px;font-weight:600}.ko{color:#b3261e}.ok{color:#176b3a}
table{border-collapse:collapse;width:100%;background:#fff}th,td{padding:8px 12px;border-bottom:1px solid #e4e7ed;text-align:left;font-variant-numeric:tabular-nums}th{font-size:13px;color:#5a6479}
li{margin:4px 0}ul{background:#fff;margin:0;padding:12px 12px 12px 32px}.echec{background:#b3261e;color:#fff;padding:12px 16px;margin-bottom:16px}</style>
<h1>AmiZik, suivi du modèle</h1>{{#payload.echec}}<p class="echec">Dernier flux en échec ({{payload.dernier.mois}}, {{payload.dernier.fin}})</p>{{/payload.echec}}
<dl><div><dt>API</dt><dd>{{#payload.ok}}<span class="ok">en service</span>{{/payload.ok}}{{^payload.ok}}<span class="ko">injoignable</span>{{/payload.ok}}</dd></div>
<div><dt>Modèle servi</dt><dd>version {{payload.version}}</dd></div><div><dt>Dernier mois traité</dt><dd>{{payload.mois}}</dd></div>
<div><dt>Verdict du challenger</dt><dd>{{payload.verdict}}</dd></div><div><dt>Recall@20 servi</dt><dd>{{payload.recall}}</dd></div></dl>
<h2>Mois par mois (Recall@20)</h2><table><tr><th>Mois<th>Popularité<th>Champion<th>Challenger<th>Verdict<th>Servi ensuite</tr>
{{#payload.lignes}}<tr><td>{{mois}}<td>{{pop}}<td>{{champ}}<td>{{chal}}<td>{{verdict}}<td>{{suite}}</tr>{{/payload.lignes}}</table>
<h2>Alertes</h2><ul>{{#payload.alertes}}<li><strong>{{mois}}</strong> {{texte}}</li>{{/payload.alertes}}{{^payload.alertes}}<li>Aucune alerte</li>{{/payload.alertes}}</ul></html>"""


def fonction(id, nom, code, sorties, x, y, fils):
    return {"id": id, "type": "function", "z": "amz", "name": nom, "func": code.strip(), "outputs": sorties, "x": x, "y": y, "wires": fils}


FLUX = [
    {"id": "amz", "type": "tab", "label": "AmiZik", "disabled": False, "info": ""},
    {"id": "a_in", "type": "http in", "z": "amz", "name": "événement du flux", "url": "/amizik/evenement", "method": "post", "x": 140, "y": 80, "wires": [["a_rec"]]},
    fonction("a_rec", "mémoriser, trier les alertes", RECEVOIR, 2, 390, 80, [["a_rep"], ["a_log", "a_dbg"]]),
    {"id": "a_rep", "type": "http response", "z": "amz", "name": "", "statusCode": "", "headers": {}, "x": 640, "y": 60, "wires": []},
    {"id": "a_log", "type": "file", "z": "amz", "name": "rapports/alertes.log", "filename": str(RACINE / "rapports" / "alertes.log"), "filenameType": "str", "appendNewline": True, "createDir": True, "overwriteFile": "false", "encoding": "utf8", "x": 680, "y": 120, "wires": [[]]},
    {"id": "a_dbg", "type": "debug", "z": "amz", "name": "Alerte", "active": True, "tosidebar": True, "console": False, "tostatus": True, "complete": "payload", "targetType": "msg", "statusVal": "payload", "statusType": "auto", "x": 650, "y": 180, "wires": []},
    {"id": "b_inj", "type": "inject", "z": "amz", "name": "toutes les 30 s", "props": [], "repeat": "30", "once": True, "onceDelay": 1, "x": 140, "y": 260, "wires": [["b_http"]]},
    {"id": "b_http", "type": "http request", "z": "amz", "name": "API /health", "method": "GET", "ret": "obj", "url": f"{API}/health", "senderr": False, "x": 340, "y": 260, "wires": [["b_fn"]]},
    fonction("b_fn", "santé de l'API", SANTE, 1, 530, 260, [["a_log", "a_dbg"]]),
    {"id": "c_in", "type": "http in", "z": "amz", "name": "tableau de bord", "url": "/amizik", "method": "get", "x": 140, "y": 360, "wires": [["c_fn"]]},
    fonction("c_fn", "mettre en forme", PREPARER, 1, 340, 360, [["c_tpl"]]),
    {"id": "c_tpl", "type": "template", "z": "amz", "name": "page HTML", "field": "payload", "fieldType": "msg", "format": "html", "syntax": "mustache", "template": PAGE, "output": "str", "x": 530, "y": 360, "wires": [["c_out"]]},
    {"id": "c_out", "type": "http response", "z": "amz", "name": "", "statusCode": "", "headers": {}, "x": 690, "y": 360, "wires": []},
]

if __name__ == "__main__":
    exportable = [dict(n, filename="rapports/alertes.log") if n["id"] == "a_log" else n for n in FLUX]
    (RACINE / "nodered" / "flows.json").write_text(json.dumps(exportable, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    r = requests.post(f"{NR}/flows", json={"flows": FLUX}, headers={"Node-RED-Deployment-Type": "full", "Node-RED-API-Version": "v2"}, timeout=30)
    r.raise_for_status()
    etat = RACINE / "rapports" / "etat.json"
    if etat.exists():
        requests.post(f"{NR}/amizik/evenement", json=json.loads(etat.read_text(encoding="utf-8")), timeout=10)
    print("flux déployé, tableau de bord :", f"{NR}/amizik")
