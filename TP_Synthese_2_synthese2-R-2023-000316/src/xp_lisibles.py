"""F10 : modeles lisibles. Regression logistique standardisee et regles d'un arbre de profondeur 2."""
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier, export_text
from xp_commun import CAS, G, Xte, Xtr, modele, proba, yte, ytr

f_foret = f1_score(yte, modele.predict(Xte))
lr = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, random_state=G)).fit(Xtr, ytr)
f_lr = f1_score(yte, lr.predict(Xte))
print(f'foret F1 {f_foret:.4f} | logistique F1 {f_lr:.4f} | ecart {f_foret - f_lr:.4f}')
coef = pd.Series(lr[-1].coef_[0], index=Xtr.columns)
print('coefficients standardises :', coef.round(3).sort_values(key=abs, ascending=False).to_dict())
c = coef['generique']; e = lr[0].scale_[list(Xtr.columns).index('generique')]
print(f"generique : coefficient standardise {c:+.3f} | rapport de cotes par ecart-type {np.exp(c):.3f} | ecart-type {e:.3f} | rapport de cotes generique / princeps (0 -> 1) {np.exp(c / e):.3f}")
print(f'medicament personnel : logistique P = {proba(CAS, lr):.4f} | foret P = {proba(CAS):.4f}')
t = DecisionTreeClassifier(max_depth=2, random_state=G).fit(Xtr, ytr)
print(f'arbre profondeur 2 : F1 {f1_score(yte, t.predict(Xte)):.4f}')
print(export_text(t, feature_names=list(Xtr.columns), decimals=1, show_weights=True))
print('--- non linearite : taux de classe 1 par tranche de ppv et de nb_meme_dci (entrainement)')
d = Xtr.assign(y=ytr)
print(d.groupby(pd.qcut(d['ppv'], 5, duplicates='drop'), observed=True)['y'].mean().round(3).to_string())
print(d.groupby(pd.qcut(d['nb_meme_dci'], 5, duplicates='drop'), observed=True)['y'].mean().round(3).to_string())
