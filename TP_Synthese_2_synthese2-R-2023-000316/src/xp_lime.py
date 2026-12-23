"""F7 : LIME sur le medicament personnel avec cinq graines. Quelles contributions gardent leur signe ?"""
import pandas as pd
from lime.lime_tabular import LimeTabularExplainer
from xp_commun import CAS, G, P, Xtr, modele

noms = list(Xtr.columns); lignes = {}
fp = lambda a: modele.predict_proba(pd.DataFrame(a, columns=noms))
for k in range(P['explications']['graines_lime']):
    graine = G + k
    ex = LimeTabularExplainer(Xtr.values, feature_names=noms, mode='classification',
                              class_names=['rembourse', 'non_rembourse'], random_state=graine)
    e = ex.explain_instance(CAS.values[0], fp, num_features=len(noms))
    lignes[f'graine {graine}'] = {next(n for n in sorted(noms, key=len, reverse=True) if n in regle): round(v, 4) for regle, v in e.as_list()}
    if k == 0:
        print('regles :', [r for r, _ in e.as_list()[:5]])
t = pd.DataFrame(lignes).loc[noms].T
print(t.to_string())
print('--- resume')
r = pd.DataFrame({'moyenne': t.mean(), 'min': t.min(), 'max': t.max()}).round(4)
r['signe'] = ['stable' if (t[c] > 0).all() or (t[c] < 0).all() else 'CHANGE' for c in t.columns]
print(r.sort_values('moyenne', key=abs, ascending=False).to_string())
