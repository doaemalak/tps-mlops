"""Phase E : le reentrainement devient le flux Prefect reentrainement-medicaments.

  python flows/flow_reentrainement.py                  execution normale (profondeur de params.yaml)
  python flows/flow_reentrainement.py --profondeur 2   la regle de qualite doit arreter le flux
  python flows/flow_reentrainement.py --avec-fuite     decision_cnops ajoutee : le controle d'explicabilite doit refuser
"""
import argparse, sys
import mlflow
import numpy as np
import pandas as pd
from mlflow import MlflowClient
from prefect import flow, get_run_logger, task
from sklearn.ensemble import RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.model_selection import train_test_split
sys.path.insert(0, 'src')
from commun import params, lire_brut
from preparation import construire_variables, CIBLE, VARIABLES
from suivi import connecter, etiquettes, journaliser_modele, mesures
from validation import exiger_conforme


@task(retries=2, retry_delay_seconds=5)
def lire_donnees():
    """Lecture du fichier brut : deux reessais si le fichier est momentanement absent."""
    P = params()
    brut = lire_brut()
    exiger_conforme(brut, P['validation'])
    get_run_logger().info(f'{len(brut)} lignes lues dans {P["donnees"]["fichier_brut"]}')
    return brut


@task
def preparer(brut, avec_fuite=False):
    P = params()
    t = construire_variables(brut)
    if avec_fuite:                               # F13 : colonne copiee de la cible, 3 % de valeurs inversees
        rng = np.random.default_rng(P['graine'])
        inverse = rng.random(len(t)) < P['explications']['taux_inversion_fuite']
        t.insert(len(VARIABLES), 'decision_cnops', np.where(inverse, 1 - t[CIBLE], t[CIBLE]))
    train, test = train_test_split(t, test_size=P['preparation']['test_size'], stratify=t[CIBLE], random_state=P['graine'])
    get_run_logger().info(f'{len(train)} lignes entrainement, {len(test)} test')
    return train, test


@task
def entrainer(train, profondeur):
    P = params()
    modele = RandomForestClassifier(n_estimators=P['entrainement']['n_estimators'], max_depth=profondeur,
                                    random_state=P['graine']).fit(train.drop(columns=CIBLE), train[CIBLE])
    get_run_logger().info(f'foret {P["entrainement"]["n_estimators"]} arbres, profondeur {profondeur}')
    return modele


@task
def evaluer(modele, test):
    m = mesures(modele, test.drop(columns=CIBLE), test[CIBLE])
    get_run_logger().info(f"F1 {m['f1']}, precision {m['precision']}, rappel {m['recall']}")
    return m


@task
def controler_qualite(m):
    seuil = params()['validation']['seuil_f1']
    if m['f1'] < seuil:
        raise ValueError(f"F1 {m['f1']} < seuil {seuil} : modele refuse (validation.seuil_f1, params.yaml)")
    get_run_logger().info(f"F1 {m['f1']} >= seuil {seuil} : modele accepte")


@task
def controler_explicabilite(modele, test, m):
    """Refuse un modele qui s'appuie sur une variable non autorisee, ou qu'une seule variable domine."""
    P = params(); log = get_run_logger()
    X, y = test.drop(columns=CIBLE), test[CIBLE]
    r = permutation_importance(modele, X, y, scoring='f1', n_repeats=P['explications']['repetitions_permutation'], random_state=P['graine'])
    imp = pd.Series(r.importances_mean, index=X.columns).sort_values(ascending=False)
    part = imp.iloc[0] / imp.clip(lower=0).sum()
    log.info('importances : ' + ', '.join(f'{k} {v:.3f}' for k, v in imp.items()))
    log.info(f"variable en tete : {imp.index[0]}, {part:.1%} de l'importance | F1 du modele controle : {m['f1']}")
    interdites = sorted(set(imp.index) - set(VARIABLES))
    if interdites:
        raise ValueError(f"variables non autorisees {interdites} (F1 {m['f1']}) : modele refuse")
    if part > P['explications']['part_max']:
        raise ValueError(f"{imp.index[0]} represente {part:.0%} de l'importance (maximum {P['explications']['part_max']:.0%}) : modele refuse")
    log.info('explications plausibles : modele accepte')


@task
def enregistrer(modele, train, m, profondeur):
    P = connecter(params()); nom = P['mlflow']['modele_rf']
    with mlflow.start_run(run_name=f"flux prefect profondeur {profondeur} | {P['matricule']}"):
        mlflow.log_params({'algorithme': 'foret', 'n_estimators': P['entrainement']['n_estimators'], 'max_depth': profondeur, 'graine': P['graine']})
        mlflow.log_metrics(m)
        mlflow.set_tags(etiquettes(P))
        info = journaliser_modele(modele, train.drop(columns=CIBLE), P, nom)
    MlflowClient().set_registered_model_alias(nom, 'staging', info.registered_model_version)
    get_run_logger().info(f'{nom} version {info.registered_model_version} : alias staging')
    return info.registered_model_version


@flow(name='reentrainement-medicaments', flow_run_name='R-2023-000316-explicabilite-p{profondeur}-fuite-{avec_fuite}')
def reentrainement(profondeur: int = 12, avec_fuite: bool = False):
    brut = lire_donnees()
    train, test = preparer(brut, avec_fuite)
    modele = entrainer(train, profondeur)
    m = evaluer(modele, test)
    controler_qualite(m)
    controler_explicabilite(modele, test, m)
    return enregistrer(modele, train, m, profondeur)


if __name__ == '__main__':
    a = argparse.ArgumentParser()
    a.add_argument('--profondeur', type=int, default=params()['entrainement']['max_depth'])
    a.add_argument('--avec-fuite', action='store_true')
    args = a.parse_args()
    reentrainement(args.profondeur, args.avec_fuite)
