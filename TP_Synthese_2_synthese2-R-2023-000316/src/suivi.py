"""Suivi MLflow : connexion, tracabilite (version des donnees, commit), journalisation d'un modele."""
import re, subprocess, sys
import mlflow
import pandas as pd
from sklearn.metrics import f1_score, precision_score, recall_score
sys.path.insert(0, 'src')
from commun import params
from preparation import CIBLE


def connecter(P=None):
    P = P or params()
    mlflow.set_tracking_uri(P['mlflow']['tracking_uri'])
    mlflow.set_experiment(P['mlflow']['experience'])
    return P


def _git(*args):
    return subprocess.run(['git', *args], capture_output=True, text=True, encoding='utf-8', errors='replace').stdout.strip()


def version_donnees(P=None):
    """Etiquette Git (donnees-v1 ou donnees-v2) dont le pointeur DVC correspond au fichier du dossier de travail."""
    P = P or params()
    pointeur = P['donnees']['fichier_brut'] + '.dvc'
    actuel = re.search(r'md5: (\w+)', open(pointeur).read()).group(1)
    for tag in ('donnees-v1', 'donnees-v2'):
        if actuel in _git('show', f'{tag}:{pointeur}'):
            return tag, actuel
    return 'inconnue', actuel


def jeux(P=None):
    P = P or params()
    train, test = pd.read_csv(P['donnees']['train']), pd.read_csv(P['donnees']['test'])
    return train.drop(columns=CIBLE), train[CIBLE], test.drop(columns=CIBLE), test[CIBLE]


def mesures(modele, Xte, yte):
    pred = modele.predict(Xte)
    return {'f1': round(f1_score(yte, pred), 4), 'precision': round(precision_score(yte, pred), 4),
            'recall': round(recall_score(yte, pred), 4)}


def etiquettes(P=None):
    P = P or params()
    tag, md5 = version_donnees(P)
    return {'matricule': P['matricule'], 'donnees_version': tag, 'donnees_md5': md5, 'git_commit': _git('rev-parse', '--short', 'HEAD')}


def journaliser_modele(modele, exemple, P=None, nom_registre=None):
    """Modele + signature + exemple d'entree ; enregistre au registre si nom_registre est donne."""
    P = P or params()
    return mlflow.sklearn.log_model(modele, name='model', input_example=exemple.head(3),
                                    registered_model_name=nom_registre,
                                    skops_trusted_types=P['mlflow']['skops_trusted_types'])
