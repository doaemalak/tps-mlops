import joblib, numpy as np, pandas as pd
from sklearn.base import clone
from sklearn.metrics import confusion_matrix
from sklearn.model_selection import cross_val_predict, StratifiedKFold
COUT_FN, COUT_FP = 1000, 50          # fraude manquee / fausse alerte, en MAD
te = pd.read_csv('data/prepare/test.csv')
m = joblib.load('models/model.pkl')
proba = m.predict_proba(te.drop(columns='fraude'))[:, 1]    # probabilite de fraude
def cout(seuil, y=te['fraude'], p=proba):
    tn, fp, fn, tp = confusion_matrix(y, (p >= seuil).astype(int), labels=[0, 1]).ravel()
    return int(COUT_FN * fn + COUT_FP * fp), int(fn), int(fp)
print('seuil 0.50 :', cout(0.50))

# 1) parcours des seuils de 0.05 a 0.95 par pas de 0.01 sur le jeu de test
#    (a cout egal, on garde le seuil le plus eleve : moins d'alertes pour le meme cout)
seuils = np.round(np.arange(0.05, 0.951, 0.01), 2)
def meilleur(y, p):
    couts = {s: cout(s, y, p) for s in seuils}
    return min(seuils, key=lambda s: (couts[s][0], -s))
best = meilleur(te['fraude'], proba)
c, fn, fp = cout(best); c50 = cout(0.50)[0]
print(f'meilleur seuil (choisi sur le test) : {best:.2f} -> cout {c} MAD '
      f'({fn} fraudes manquees, {fp} fausses alertes) | economie {c50 - c} MAD ({(c50 - c) / c50:.0%})')

# 2) estimation honnete : seuil choisi sur des probabilites hors-pli du TRAIN,
#    puis applique une seule fois au test (le test ne sert plus a choisir)
tr = pd.read_csv('data/prepare/train.csv')
cv = StratifiedKFold(5, shuffle=True, random_state=42)
p_oof = cross_val_predict(clone(m), tr.drop(columns='fraude'), tr['fraude'],
                          cv=cv, method='predict_proba')[:, 1]
s_cv = meilleur(tr['fraude'], p_oof)
c, fn, fp = cout(s_cv)
print(f'seuil choisi par validation croisee : {s_cv:.2f} -> cout test {c} MAD '
      f'({fn} fraudes manquees, {fp} fausses alertes) | economie {c50 - c} MAD ({(c50 - c) / c50:.0%})')
print(f'alertes a traiter sur 1250 transactions : {int((proba >= 0.5).sum())} au seuil 0.50'
      f' -> {int((proba >= s_cv).sum())} au seuil {s_cv:.2f}')
