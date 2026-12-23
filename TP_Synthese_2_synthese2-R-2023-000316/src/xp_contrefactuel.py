"""F6 : contrefactuels sur le medicament personnel. Les variables liees restent coherentes (ecart_br = ppv - prix_br)."""
import numpy as np
from xp_commun import CAS, proba

print(f'situation reelle : generique {int(CAS.generique.iloc[0])} | P = {proba(CAS):.4f}')
c = CAS.copy(); c['generique'] = 1 - c['generique']
print(f'statut inverse (generique -> princeps) : P = {proba(c):.4f} | classe {int(proba(c) >= 0.5)}')
print('--- recherche d un second contrefactuel : une seule variable bougee, cible P < 0,5')
base = CAS.copy()


def essai(titre, valeurs, regler):
    res = []
    for v in valeurs:
        c = base.copy(); regler(c, v)
        res.append((v, proba(c)))
    bas = [(v, p) for v, p in res if p < 0.5]
    print(f'{titre} : {[(round(float(v), 2), round(p, 3)) for v, p in res]}')
    print(f'   -> {"premiere valeur sous 0,5 : " + str(round(float(bas[0][0]), 2)) + " (P = " + str(round(bas[0][1], 3)) + ")" if bas else "jamais sous 0,5 dans cette plage"}')


def prix_identiques(c, v):                 # le prix public et la base de remboursement evoluent ensemble (ecart nul)
    c['ppv'] = v; c['prix_br'] = v; c['ecart_br'] = 0.0


essai('prix public (ppv = prix_br, ecart 0)', [30, 40, 50, 58.1, 70, 80, 100, 150, 200, 300], prix_identiques)
essai('prix hopital (ph)', [0, 20, 30, 38.4, 45, 50, 60, 80], lambda c, v: c.__setitem__('ph', v))
essai('dosage', [0.25, 0.5, 0.75, 1, 1.5, 2, 3, 500, 750, 1500], lambda c, v: c.__setitem__('dosage', v))
essai('nb_meme_dci', [1, 5, 10, 14, 20, 30, 50, 100], lambda c, v: c.__setitem__('nb_meme_dci', v))
essai('injectable', [0, 1], lambda c, v: c.__setitem__('injectable', v))
