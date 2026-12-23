"""Outils partages : lecture de params.yaml et du fichier brut, medicament personnel."""
import yaml
import pandas as pd


def params():
    with open('params.yaml', encoding='utf-8') as f:
        return yaml.safe_load(f)


def lire_brut(fichier=None):
    return pd.read_excel(fichier or params()['donnees']['fichier_brut'])


def ligne_medicament(brut, P=None):
    """Ligne du medicament personnel : retrouve par son CODE, stable d'une version des donnees a l'autre."""
    P = P or params()
    return brut[brut['CODE'] == P['medicament_personnel']['code']].iloc[[0]]
