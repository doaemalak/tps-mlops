"""F2 : courbes PDP et ICE de nb_meme_dci et de ppv."""
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from sklearn.inspection import PartialDependenceDisplay, partial_dependence
from xp_commun import G, Xte, modele

Xf = Xte.astype(float)
fig, ax = plt.subplots(1, 2, figsize=(11, 4))
PartialDependenceDisplay.from_estimator(modele, Xf, ['nb_meme_dci', 'ppv'], kind='both', subsample=60, random_state=G, ax=ax)
ax[1].set_xlim(0, Xf['ppv'].quantile(0.95))
plt.tight_layout(); plt.savefig('reports/pdp_ice.png', dpi=120)
for v, reperes in (('nb_meme_dci', (1, 2, 5, 10, 20, 50, 100, 157)), ('ppv', (10, 25, 50, 100, 200, 500, 1000, 3000))):
    pdp = partial_dependence(modele, Xf, [v], kind='both', grid_resolution=60)
    grille = pdp['grid_values'][0]; moy = pdp['average'][0]; indiv = pdp['individual'][0]
    print(f'{v} : PDP de {moy.min():.3f} a {moy.max():.3f}')
    print('   ', {r: round(float(moy[np.abs(grille - r).argmin()]), 3) for r in reperes if grille.min() <= r <= grille.max()})
    centrees = indiv - indiv[:, [0]]                      # ICE centrees : ecart a leur point de depart
    print(f'    ICE : amplitude moyenne {np.ptp(indiv, axis=1).mean():.3f} ; a la fin de la grille, ecart centre de {centrees[:, -1].min():.3f} a {centrees[:, -1].max():.3f}')
print('graphique : reports/pdp_ice.png')
