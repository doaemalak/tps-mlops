"""Validation du fichier brut : refuse un fichier non conforme avant toute preparation.

Usage direct : python src/validation.py [fichier.xlsx]
"""
import sys
import pandas as pd
sys.path.insert(0, 'src')
from commun import params, lire_brut


def valider(brut, regles):
    """Renvoie la liste des anomalies ; liste vide = fichier conforme."""
    manquantes = [c for c in regles['colonnes'] if c not in brut.columns]
    if manquantes:                              # regle 1 : toutes les colonnes attendues
        return [f'colonnes manquantes : {manquantes}']
    erreurs = []
    if len(brut) < regles['lignes_min']:        # regle 2 : volume minimal
        erreurs.append(f"{len(brut)} lignes, minimum attendu {regles['lignes_min']}")
    for c in ('PPV', 'PH', 'PRIX_BR'):          # regle 3 : prix numeriques, renseignes et positifs
        s = pd.to_numeric(brut[c], errors='coerce')
        if s.isna().any() or (s < 0).any():
            erreurs.append(f'{c} : {int(s.isna().sum())} valeurs non numeriques, {int((s < 0).sum())} negatives')
    inconnus = set(brut['TAUX_REMBOURSEMENT'].dropna().unique()) - set(regles['taux_admis'])
    if inconnus or brut['TAUX_REMBOURSEMENT'].isna().any():   # regle 4 : taux connus (la cible en depend)
        erreurs.append(f'TAUX_REMBOURSEMENT : valeurs non admises {sorted(map(str, inconnus))}')
    inconnus = set(brut['PRINCEPS_GENERIQUE'].dropna().unique()) - set(regles['statuts_admis'])
    if inconnus:                                # regle 5 : statut P ou G
        erreurs.append(f'PRINCEPS_GENERIQUE : valeurs non admises {sorted(map(str, inconnus))}')
    return erreurs


def exiger_conforme(brut, regles):
    erreurs = valider(brut, regles)
    if erreurs:
        raise SystemExit('FICHIER REFUSE : ' + ' ; '.join(erreurs))
    print(f'validation : fichier conforme ({len(brut)} lignes, {brut.shape[1]} colonnes)')


if __name__ == '__main__':
    fichier = sys.argv[1] if len(sys.argv) > 1 else None
    exiger_conforme(lire_brut(fichier), params()['validation'])
