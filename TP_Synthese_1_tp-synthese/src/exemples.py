"""Medicaments reels servant d'exemples (phase D) et requetes HTTP du service.

Les variables d'un medicament sont calculees par la meme fonction que le pipeline
(variables.preparer_tableau, appliquee au referentiel complet), puis selectionnees par code-barres.
Usage : python src/exemples.py   -> ecrit les requetes JSON du service dans reports/
"""
import sys, os, json
sys.path.insert(0, 'src')
from variables import charger_brut, preparer_tableau, VARIABLES

# un generique et un princeps reels, tires du jeu de test
EXEMPLES = {6118000241768: 'MYNAZOL (fluconazole, generique)',
            6118001181070: 'EPREX (epoetine alfa, princeps)'}


def variables_pour(codes=tuple(EXEMPLES)):
    brut = charger_brut()
    tableau = preparer_tableau(brut)
    lignes = brut.index[brut['CODE'].isin(codes)]
    ordre = {c: i for i, c in enumerate(codes)}                       # ordre demande
    lignes = sorted(lignes, key=lambda i: ordre[brut.at[i, 'CODE']])
    return tableau.loc[lignes, VARIABLES].reset_index(drop=True), brut.loc[lignes, ['NOM', 'PRINCEPS_GENERIQUE']]


if __name__ == '__main__':
    X, infos = variables_pour()
    os.makedirs('reports', exist_ok=True)
    valide = {'dataframe_split': {'columns': list(X.columns), 'data': X.values.tolist()}}
    json.dump(valide, open('reports/requete_valide.json', 'w'), indent=1)
    # requete invalide 1 : la variable nb_noms_dci est absente
    sans = X.drop(columns='nb_noms_dci')
    json.dump({'dataframe_split': {'columns': list(sans.columns), 'data': sans.values.tolist()}},
              open('reports/requete_invalide.json', 'w'), indent=1)
    # requete invalide 2 : le prix est envoye en texte, comme dans un formulaire mal saisi
    texte = X.astype(object)
    texte.loc[0, 'ppv'] = '75,40 DH'
    json.dump({'dataframe_split': {'columns': list(texte.columns), 'data': texte.values.tolist()}},
              open('reports/requete_type_invalide.json', 'w'), indent=1)
    for (_, r), (_, i) in zip(X.iterrows(), infos.iterrows()):
        print(f"{i['NOM']:8s} ({i['PRINCEPS_GENERIQUE']}) : " +
              ', '.join(f'{k}={v:g}' for k, v in r.items()))
    print('requetes ecrites : reports/requete_valide.json, requete_invalide.json, requete_type_invalide.json')
