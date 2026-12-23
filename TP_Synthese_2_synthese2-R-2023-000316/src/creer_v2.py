"""Version 2 des donnees : le meme fichier, sans les presentations dont le PPV vaut 0. Le fichier est remplace."""
import sys
sys.path.insert(0, 'src')
from commun import params, lire_brut

fichier = params()['donnees']['fichier_brut']
brut = lire_brut(fichier)
v2 = brut[brut['PPV'] != 0]
v2.to_excel(fichier, index=False)
print(f'{len(brut)} lignes -> {len(v2)} lignes ({len(brut) - len(v2)} presentations a PPV nul retirees)')
