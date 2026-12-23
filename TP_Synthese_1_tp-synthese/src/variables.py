"""Transformation unique du referentiel CNOPS brut en tableau numerique (variables + cible).

Utilisee par la comparaison (phase B) et par le pipeline (phase C) : le meme traitement
partout, ecrit une seule fois. La cible PRINCEPS_GENERIQUE ne sert a construire aucune variable.
"""
import numpy as np
import pandas as pd

FICHIER_BRUT = 'data/brut/ref-des-medicaments-cnops-2014.xlsx'
CIBLE = 'generique'                      # 1 = generique (G), 0 = princeps (P)

# conversion des unites de masse en milligrammes ; les autres unites (%, UI, ML...) gardent
# leur valeur brute et sont reperees par la variable dosage_en_mg
VERS_MG = {'MG': 1.0, 'G': 1000.0, 'µG': 0.001, 'UG': 0.001, 'MCG': 0.001}

VARIABLES = [
    # colonnes d'origine, rendues numeriques
    'ppv', 'ph', 'prix_br', 'taux_remboursement', 'dosage',
    # variables construites
    'dosage_en_mg',          # 1 si le dosage a pu etre exprime en mg
    'nb_composants',         # nombre de principes actifs (dosage "600 / 5" -> 2)
    'ratio_ph_ppv',          # prix hopital / prix public (0 si prix public nul)
    'nb_presentations_dci',  # presentations commercialisees pour la meme molecule
    'nb_noms_dci',           # noms commerciaux differents pour la meme molecule
    'rang_prix_dci',         # rang du prix dans sa molecule (0 = moins cher, 1 = plus cher)
    'prix_relatif_dci',      # prix / prix maximal de la molecule (0 si prix maximal nul)
]


def charger_brut(chemin=FICHIER_BRUT):
    """Lit le fichier XLSX telecharge, sans le modifier (moteur openpyxl)."""
    return pd.read_excel(chemin, engine='openpyxl')


def _division(a, b):
    """a / b, et 0 quand b vaut 0 (prix nuls) : jamais d'infini ni de NaN."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    return np.divide(a, b, out=np.zeros_like(a), where=b != 0)


def preparer_tableau(brut):
    """Tableau brut -> DataFrame de variables numeriques (float64) + colonne cible."""
    df = pd.DataFrame(index=brut.index)

    # prix : deja numeriques ; un prix nul est conserve (information reelle, ex. PH = 0
    # pour un produit non vendu a l'hopital) mais neutralise dans les divisions
    df['ppv'] = brut['PPV'].astype(float)
    df['ph'] = brut['PH'].astype(float)
    df['prix_br'] = brut['PRIX_BR'].astype(float)

    # taux ecrit en texte ('70%', '0%') -> fraction
    df['taux_remboursement'] = (brut['TAUX_REMBOURSEMENT'].astype(str).str.rstrip('%')
                                .pipe(pd.to_numeric, errors='coerce').fillna(0) / 100)

    # dosage : '600 / 5' (association) -> on garde le premier principe actif et on compte
    # les composants ; texte invalide -> NaN ; manquants (181) -> mediane, ce qui ne
    # deplace pas la distribution et reste neutre pour les arbres
    texte = brut['DOSAGE1'].astype('string').str.strip()
    premier = pd.to_numeric(texte.str.split('/').str[0].str.strip(), errors='coerce')
    unite = brut['UNITE_DOSAGE1'].astype('string').str.split('/').str[0].str.strip().str.upper()
    facteur = unite.map(VERS_MG)
    df['dosage_en_mg'] = facteur.notna().astype(float)
    dosage = premier * facteur.fillna(1.0)
    df['dosage'] = dosage.fillna(dosage.median()).astype(float)
    df['nb_composants'] = texte.str.count('/').fillna(0).astype(float) + 1
    df['ratio_ph_ppv'] = _division(df['ph'], df['ppv'])

    # variables par molecule (groupby + transform) : un generique n'existe que si d'autres
    # laboratoires commercialisent la meme molecule ; aucune n'utilise la cible
    dci = brut['DCI1'].astype(str).str.strip().str.upper()
    groupe = df.groupby(dci)['ppv']
    df['nb_presentations_dci'] = groupe.transform('size').astype(float)
    df['nb_noms_dci'] = brut.groupby(dci)['NOM'].transform('nunique').astype(float)
    df['rang_prix_dci'] = groupe.rank(pct=True, method='average').astype(float)
    df['prix_relatif_dci'] = _division(df['ppv'], groupe.transform('max'))

    df = df[VARIABLES].astype('float64')     # la signature MLflow sera "double" partout
    df[CIBLE] = (brut['PRINCEPS_GENERIQUE'].str.strip().str.upper() == 'G').astype('int64')
    return df


def separer(tableau):
    """Separe variables et cible."""
    return tableau[VARIABLES], tableau[CIBLE]
