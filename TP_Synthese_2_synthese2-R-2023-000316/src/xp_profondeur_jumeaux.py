"""B6 (complement) : la profondeur a-t-elle le meme effet sur les lignes de test sans jumeau dans l'entrainement ?"""
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import f1_score
from xp_commun import G, P, Xte, Xtr, yte, ytr

cles = set(map(tuple, Xtr.values))
sans = [tuple(x) not in cles for x in Xte.values]
print(f"{'profondeur':>10s} {'F1 tout le test':>16s} {'F1 sans jumeau':>15s} {'F1 entrainement':>16s}")
for d in (8, 12, 16):
    m = RandomForestClassifier(n_estimators=P['entrainement']['n_estimators'], max_depth=d, random_state=G).fit(Xtr, ytr)
    p = m.predict(Xte)
    print(f"{d:10d} {f1_score(yte, p):16.4f} {f1_score(yte[sans], p[sans]):15.4f} {f1_score(ytr, m.predict(Xtr)):16.4f}")
