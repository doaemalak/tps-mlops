"""F3 et F4 : le medicament personnel, sa prediction et son explication SHAP exacte."""
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
import shap
from xp_commun import CAS, Xte, ligne, modele, proba, yte

print('--- F3 medicament personnel')
for c in ('NOM', 'DCI1', 'CODE', 'FORME', 'PRINCEPS_GENERIQUE', 'TAUX_REMBOURSEMENT'):
    print(f'{c:20s} {ligne[c].iloc[0]}')
print(CAS.iloc[0].to_string())
p = proba(CAS)
print(f'probabilite predite : {p:.4f} | classe predite au seuil 0,5 : {int(p >= 0.5)} | classe reelle : 1 (taux 0%) | {"correct" if p >= 0.5 else "incorrect"}')
print('--- F4 SHAP (TreeExplainer, classe 1)')
ex = shap.TreeExplainer(modele)
e = ex(CAS)[0, :, 1]
base, contrib = float(e.base_values), dict(zip(CAS.columns, e.values))
print(f'valeur de base : {base:.4f}')
for nom, c in sorted(contrib.items(), key=lambda t: -abs(t[1])):
    print(f'  {nom:12s} {c:+.4f}   (valeur {CAS[nom].iloc[0]})')
print(f'base + somme des contributions = {base:.4f} {sum(contrib.values()):+.4f} = {base + sum(contrib.values()):.4f} | prediction {p:.4f}')
shap.plots.waterfall(e, show=False); plt.tight_layout(); plt.savefig('reports/shap_medicament.png', dpi=120, bbox_inches='tight'); plt.close('all')
Xs = Xte.sample(500, random_state=0)
sv = ex(Xs)[:, :, 1]
shap.plots.beeswarm(sv, show=False); plt.tight_layout(); plt.savefig('reports/shap_global.png', dpi=120, bbox_inches='tight')
print('graphiques : reports/shap_medicament.png, reports/shap_global.png')
