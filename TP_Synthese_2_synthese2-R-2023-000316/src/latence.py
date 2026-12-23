"""D4 : latence mediane des deux services sur N requetes, avec le medicament personnel."""
import json, statistics, sys, time
import requests
sys.path.insert(0, 'src')
from commun import lire_brut, ligne_medicament, params
from preparation import construire_variables, VARIABLES

P = params(); N = P['services']['nb_requetes_latence']
brut = lire_brut()
x = construire_variables(brut).loc[ligne_medicament(brut, P).index, VARIABLES].iloc[0].to_dict()
x = {k: (int(v) if k in ('generique', 'nb_meme_dci', 'injectable', 'comprime') else float(v)) for k, v in x.items()}
corps = {'dataframe_records': [x]}
resultats = {}
for nom, port in (('remboursement-rf', P['services']['rf']), ('remboursement-automl', P['services']['automl'])):
    url = f'http://127.0.0.1:{port}/invocations'
    r = requests.post(url, json=corps, timeout=60)
    temps = []
    for _ in range(N):
        t = time.perf_counter()
        requests.post(url, json=corps, timeout=60).raise_for_status()
        temps.append((time.perf_counter() - t) * 1000)
    temps.sort()
    resultats[nom] = {'port': port, 'mediane_ms': round(statistics.median(temps), 1), 'min_ms': round(temps[0], 1), 'max_ms': round(temps[-1], 1)}
    print(f"{nom:22s} port {port} : HTTP {r.status_code} {r.text[:90]}")
    print(f"{'':22s} {N} requetes : mediane {resultats[nom]['mediane_ms']} ms | min {resultats[nom]['min_ms']} | max {resultats[nom]['max_ms']}")
json.dump(resultats, open('reports/latence.json', 'w', newline='\n'), indent=2)
