"""Phase A : exploration du referentiel brut (aucun appel a MLflow)."""
import sys, pandas as pd
sys.path.insert(0, 'src')
from variables import charger_brut, preparer_tableau, VARIABLES, CIBLE

pd.set_option('display.width', 200)
df = charger_brut()
print(f'Dimensions : {df.shape[0]} lignes x {df.shape[1]} colonnes')
print('Colonnes   :', ', '.join(df.columns))
print('\nValeurs manquantes par colonne :')
print(df.isna().sum().to_string())
print('\nCible PRINCEPS_GENERIQUE :')
print(df['PRINCEPS_GENERIQUE'].value_counts().rename({'P': 'P (princeps)', 'G': 'G (generique)'}).to_string())
print('\nTaux de remboursement :')
print(df['TAUX_REMBOURSEMENT'].value_counts().to_string())
print('\nPrix public de vente (PPV, DH) :')
print(df['PPV'].describe().round(2).to_string())
print(f"mediane : {df['PPV'].median():.2f} DH | prix nuls : PPV {int((df.PPV == 0).sum())}, "
      f"PH {int((df.PH == 0).sum())}, PRIX_BR {int((df.PRIX_BR == 0).sum())}")
print(f"\nMolecules (DCI1) differentes : {df['DCI1'].nunique()}")
dos = pd.to_numeric(df['DOSAGE1'], errors='coerce')
print(f"DOSAGE1 non numerique (hors manquants) : {int((dos.isna() & df['DOSAGE1'].notna()).sum())}"
      f" (ex. {df.loc[dos.isna() & df['DOSAGE1'].notna(), 'DOSAGE1'].head(3).tolist()})")
print(f"Lignes identiques hors code-barres : {int(df.drop(columns='CODE').duplicated().sum())}")

t = preparer_tableau(df)
print(f'\nTableau numerique : {t.shape[0]} lignes, {len(VARIABLES)} variables + cible ({t[CIBLE].sum()} generiques)')
print('NaN restants :', int(t.isna().sum().sum()), '| types :', sorted(set(map(str, t[VARIABLES].dtypes))))
print(t.groupby(CIBLE)[['ppv', 'nb_presentations_dci', 'nb_noms_dci', 'rang_prix_dci']].median()
      .rename(index={0: 'princeps', 1: 'generique'}).round(3).to_string())
