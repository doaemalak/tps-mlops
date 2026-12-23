"""F8 : equite entre princeps et generiques (Fairlearn), avec puis sans la variable generique."""
import pandas as pd
from fairlearn.metrics import MetricFrame, false_positive_rate, selection_rate
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import f1_score, recall_score
from xp_commun import G, P, Xte, Xtr, modele, yte, ytr

groupe = Xte['generique'].map({0: 'princeps', 1: 'generique'}).rename('groupe')


def mesurer(titre, pred):
    mf = MetricFrame(metrics={'taux_prediction_1': selection_rate, 'fausses_alertes': false_positive_rate, 'rappel': recall_score},
                     y_true=yte, y_pred=pred, sensitive_features=groupe)
    print(f'--- {titre} | F1 {f1_score(yte, pred):.4f}')
    print(mf.by_group.round(4).to_string())
    print('ecart :', mf.difference().round(4).to_dict())


print('taux reel de non remboursement :', yte.groupby(groupe).mean().round(4).to_dict(), '| effectifs test :', groupe.value_counts().to_dict())
mesurer('modele de reference (9 variables)', modele.predict(Xte))
E = P['entrainement']
sans = RandomForestClassifier(n_estimators=E['n_estimators'], max_depth=E['max_depth'], random_state=G).fit(Xtr.drop(columns='generique'), ytr)
mesurer('reentraine sans generique (8 variables)', sans.predict(Xte.drop(columns='generique')))
print('--- variables proches de generique (correlation, entrainement)')
print(Xtr.assign(y=ytr).corr()['generique'].drop(['generique']).round(3).sort_values(key=abs, ascending=False).to_string())
print('--- medianes par groupe (entrainement)')
print(Xtr.groupby('generique')[['ppv', 'ph', 'nb_meme_dci', 'ecart_br', 'dosage']].median().round(2).to_string())
