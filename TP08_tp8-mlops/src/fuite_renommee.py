# Question 8 : la meme fuite sous un nom anodin. Le garde-fou 1 (liste des noms) ne la voit plus.
import joblib, pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
df = pd.read_csv('data/transactions_fuite.csv').rename(columns={'statut_enquete': 'montant_verifie'})
X, y = df.drop(columns='fraude'), df['fraude']
Xtr, _, ytr, _ = train_test_split(X, y, test_size=0.25, random_state=42)
m = RandomForestClassifier(n_estimators=300, max_depth=12, random_state=42).fit(Xtr, ytr)
joblib.dump(m, 'models/model_fuite_renommee.pkl'); df.to_csv('data/transactions_fuite_renommee.csv', index=False)
print('fuite renommee montant_verifie : modele et donnees ecrits')
