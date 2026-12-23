"""F9 : PRIX_BR est fixee lors de la procedure de remboursement. Effet du retrait de prix_br et ecart_br sur le F1."""
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import f1_score, precision_score, recall_score
from xp_commun import CAS, G, P, Xte, Xtr, modele, proba, yte, ytr

E = P['entrainement']
retirees = ['prix_br', 'ecart_br']
sans = RandomForestClassifier(n_estimators=E['n_estimators'], max_depth=E['max_depth'], random_state=G).fit(Xtr.drop(columns=retirees), ytr)
for nom, m, X in (('avec prix_br et ecart_br (9 variables)', modele, Xte), ('sans prix_br ni ecart_br (7 variables)', sans, Xte.drop(columns=retirees))):
    p = m.predict(X)
    print(f'{nom:40s} F1 {f1_score(yte, p):.4f} | precision {precision_score(yte, p):.4f} | rappel {recall_score(yte, p):.4f}')
print(f"medicament personnel : P avec {proba(CAS):.4f} | P sans {proba(CAS.drop(columns=retirees), sans):.4f}")
print('--- le lien entre ecart_br et la cible (entrainement)')
d = Xtr.assign(y=ytr)
d['ecart_nul'] = d['ecart_br'] == 0
print(d.groupby('ecart_nul')['y'].agg(['mean', 'count']).round(4).to_string())
print('prix_br nul :', int((d.prix_br == 0).sum()), '| taux de classe 1 si prix_br > ppv :', round(d[d.prix_br > d.ppv]['y'].mean(), 4), '| si prix_br < ppv :', round(d[d.prix_br < d.ppv]['y'].mean(), 4))
