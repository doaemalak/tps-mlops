"""Preparation imposee : LA fonction, ecrite une fois, reutilisee par tous les scripts du projet."""
import pandas as pd

VARIABLES = ['ppv', 'ph', 'prix_br', 'ecart_br', 'dosage', 'generique', 'nb_meme_dci', 'injectable', 'comprime']
CIBLE = 'non_rembourse'


def construire_variables(brut):
    """Referentiel brut -> tableau des 9 variables imposees (dans cet ordre) + la cible."""
    t = pd.DataFrame(index=brut.index)
    t['ppv'] = brut['PPV']
    t['ph'] = brut['PH']
    t['prix_br'] = brut['PRIX_BR']
    t['ecart_br'] = brut['PPV'] - brut['PRIX_BR']
    t['dosage'] = pd.to_numeric(brut['DOSAGE1'], errors='coerce').fillna(0.0)      # 0 si vide ou non numerique
    t['generique'] = (brut['PRINCEPS_GENERIQUE'] == 'G').astype(int)
    t['nb_meme_dci'] = brut.groupby('DCI1')['DCI1'].transform('count').astype(int)
    t['injectable'] = brut['FORME'].str.contains('INJECT', na=False).astype(int)
    t['comprime'] = brut['FORME'].str.startswith('COMPRIME', na=False).astype(int)
    t[CIBLE] = (brut['TAUX_REMBOURSEMENT'] == '0%').astype(int)                    # sert uniquement a la cible
    return t
