"""Phase A : les chiffres des questions A2 a A6, sur le fichier brut."""
import hashlib, os, sys
import pandas as pd
from sklearn.model_selection import train_test_split
sys.path.insert(0, 'src')
from commun import params, lire_brut
from preparation import construire_variables, CIBLE

P = params(); G = P['graine']; f = P['donnees']['fichier_brut']
print('--- A2 taille et empreinte')
print(os.path.getsize(f), 'octets | MD5', hashlib.md5(open(f, 'rb').read()).hexdigest())
brut = lire_brut()
print('--- A3 lignes, colonnes, classe 1')
print(brut.shape[0], 'lignes,', brut.shape[1], 'colonnes')
nb = (brut['TAUX_REMBOURSEMENT'] == '0%').sum()
print(f'non remboursees : {nb} soit {nb / len(brut):.2%}')
print('--- A4 DOSAGE1')
num = pd.to_numeric(brut['DOSAGE1'], errors='coerce')
print('vides :', int(brut['DOSAGE1'].isna().sum()), '| non convertibles (vides compris) :', int(num.isna().sum()))
print(brut.loc[num.isna() & brut['DOSAGE1'].notna(), ['NOM', 'DCI1', 'DOSAGE1', 'UNITE_DOSAGE1']].drop_duplicates('DOSAGE1').head(6).to_string(index=False))
print('--- A5 DCI la plus frequente')
print(brut['DCI1'].value_counts().head(3).to_string())
print('--- A6 decoupage avec G =', G)
t = construire_variables(brut)
tr, te = train_test_split(t, test_size=P['preparation']['test_size'], stratify=t[CIBLE], random_state=G)
print(len(tr), 'lignes entrainement,', len(te), f'de test | classe 1 : test {te[CIBLE].mean():.4f}, global {t[CIBLE].mean():.4f}, entrainement {tr[CIBLE].mean():.4f}')
rang = G % P['medicament_personnel']['taille_groupe']
print('--- Medicament personnel : rang G mod', P['medicament_personnel']['taille_groupe'], '=', rang)
ligne = brut[brut['TAUX_REMBOURSEMENT'] == '0%'].iloc[[rang]]
print(ligne.T.to_string())
print(t.loc[ligne.index].T.to_string())
