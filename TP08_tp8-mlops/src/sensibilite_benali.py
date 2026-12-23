# Robustesse de la decision de Mme Benali (modele du TP 3, donnees v1) et explication de l'ecart v1 / v2.
import numpy as np
from xai_commun import m, CAS
def p(**k):
    c = CAS.copy()
    for a, b in k.items(): c[a] = b
    return float(round(m.predict_proba(c)[0, 1], 3))
print('freq_24h   3/4/5 :', [p(freq_24h=v) for v in (3, 4, 5)])
print('montant    1500/1800/2100 :', [p(montant=float(v)) for v in (1500, 1800, 2100)])
pt = np.array([t.predict_proba(CAS.values)[0, 1] for t in m.estimators_])
print('300 arbres : %d votent fraude, ecart-type %.3f' % ((pt > 0.5).sum(), pt.std()))
# donnees v2 = montants x 1,3 : le modele v2 voit 1 800 MAD comme le modele v1 voit 1 800 / 1,3
print('modele v1, 1800/1,3 =', round(1800 / 1.3, 2), 'MAD : P =', round(m.predict_proba(CAS.assign(montant=1800 / 1.3))[0, 1], 4))
