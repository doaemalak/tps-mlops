"""F1 : importance par permutation (test, 10 repetitions, F1, graine G) et importance MDI de la foret."""
import pandas as pd
from sklearn.inspection import permutation_importance
from xp_commun import G, P, Xte, Xtr, modele, yte

r = permutation_importance(modele, Xte, yte, scoring='f1', n_repeats=P['explications']['repetitions_permutation'], random_state=G)
t = pd.DataFrame({'permutation': r.importances_mean, 'ecart-type': r.importances_std, 'MDI': modele.feature_importances_}, index=Xtr.columns)
print(t.sort_values('permutation', ascending=False).round(4).to_string())
print('Trois premieres (permutation) :', t['permutation'].nlargest(3).round(4).to_dict())
print('Trois premieres (MDI)         :', t['MDI'].nlargest(3).round(4).to_dict())
part = t['permutation'].max() / t['permutation'].clip(lower=0).sum()
print(f"Part de la variable en tete (permutation) : {part:.1%}")
