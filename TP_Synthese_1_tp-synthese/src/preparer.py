"""Etape 1 : lit le XLSX brut (verifie), construit les variables, ecrit train.csv et test.csv."""
import sys, os, hashlib, yaml
from sklearn.model_selection import train_test_split
sys.path.insert(0, 'src')
from variables import charger_brut, preparer_tableau

P = yaml.safe_load(open('params.yaml'))
fichier = P['donnees']['fichier_brut']
md5 = hashlib.md5(open(fichier, 'rb').read()).hexdigest()
if md5 != P['donnees']['md5_attendu']:                       # le brut ne doit jamais changer
    raise SystemExit(f'fichier brut modifie ou different : md5 {md5}')

tableau = preparer_tableau(charger_brut(fichier))
tr, te = train_test_split(tableau, test_size=P['preparation']['test_size'],
                          random_state=P['preparation']['random_state'])
os.makedirs('data/prepare', exist_ok=True)
tr.to_csv('data/prepare/train.csv', index=False)
te.to_csv('data/prepare/test.csv', index=False)
print(f'preparation : {len(tr)} lignes d\'entrainement / {len(te)} lignes de test '
      f'({tr.shape[1] - 1} variables, md5 brut {md5[:8]}...)')
