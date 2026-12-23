"""F6 (suite) : le medicament personnel est-il dans l'entrainement ? Ses voisins de meme DCI, et un contrefactuel plausible."""
import pandas as pd
from sklearn.metrics import f1_score
from sklearn.model_selection import train_test_split
from xp_commun import CAS, G, P, brut, ligne, modele, proba
from preparation import construire_variables, CIBLE

t = construire_variables(brut)
tr, te = train_test_split(t, test_size=P['preparation']['test_size'], stratify=t[CIBLE], random_state=G)
print('le medicament personnel est dans :', 'entrainement' if ligne.index[0] in tr.index else 'test')
jumeaux = t[(t[list(CAS.columns)] == CAS.iloc[0]).all(axis=1)].index
print('lignes aux 9 variables identiques :', [(int(i), int(brut.loc[i, 'CODE']), 'entrainement' if i in tr.index else 'test') for i in jumeaux])
# meme decoupage, sans le jumeau d'entrainement
tr2 = tr.drop(index=[i for i in jumeaux if i in tr.index])
m2 = type(modele)(n_estimators=P['entrainement']['n_estimators'], max_depth=P['entrainement']['max_depth'], random_state=G).fit(tr2.drop(columns=CIBLE), tr2[CIBLE])
print(f'P du medicament personnel si son jumeau est retire de l entrainement : {proba(CAS, m2):.4f} (avec : {proba(CAS):.4f})')
cle_tr = set(map(tuple, tr[list(CAS.columns)].values))
print(f"lignes du test dont les 9 variables existent telles quelles dans l entrainement : {sum(tuple(x) in cle_tr for x in te[list(CAS.columns)].values)} sur {len(te)}")
a_jumeau = [tuple(x) in cle_tr for x in te[list(CAS.columns)].values]
for nom, masque in (('test avec jumeau dans l entrainement', a_jumeau), ('test sans jumeau', [not v for v in a_jumeau])):
    s = te[masque]
    print(f"F1 sur {nom:38s} : {f1_score(s[CIBLE], modele.predict(s[list(CAS.columns)])):.4f} ({len(s)} lignes)")
arbres = [a.predict_proba(CAS.values)[0, 1] for a in modele.estimators_]
print(f'les 200 arbres : {sum(p > 0.5 for p in arbres)} votent classe 1, ecart-type {pd.Series(arbres).std():.3f}')
mem = brut[brut['DCI1'] == ligne['DCI1'].iloc[0]]
print(f"{len(mem)} presentations de {ligne['DCI1'].iloc[0]} :")
v = mem[['NOM', 'DOSAGE1', 'UNITE_DOSAGE1', 'FORME', 'PPV', 'PRIX_BR', 'PRINCEPS_GENERIQUE', 'TAUX_REMBOURSEMENT']].copy()
v['P'] = [round(proba(construire_variables(brut).loc[[i], list(CAS.columns)]), 3) for i in mem.index]
print(v.sort_values('TAUX_REMBOURSEMENT').to_string(index=False, max_colwidth=26))
print('--- second contrefactuel : meme medicament au dosage 750 mg (0,75 g), prix inchanges')
c = CAS.copy(); c['dosage'] = 0.75
print(f'P = {proba(c):.4f} | classe {int(proba(c) >= 0.5)}')
print('--- troisieme : dosage 750 mg et prix public de 40 MAD (ppv = prix_br)')
c['ppv'] = 40.0; c['prix_br'] = 40.0
print(f'P = {proba(c):.4f} | classe {int(proba(c) >= 0.5)}')
