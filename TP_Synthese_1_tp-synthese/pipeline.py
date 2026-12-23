"""Pipeline : preparer -> entrainer -> evaluer, puis regle de validation avant le registre.

Usage : python pipeline.py [--algorithme NOM]   (par defaut : params.yaml)
"""
import argparse, json, subprocess, sys, yaml, joblib, pandas as pd, mlflow, mlflow.sklearn

parser = argparse.ArgumentParser()
parser.add_argument('--algorithme', default='params',
                    help="'params' (defaut) = valeur de params.yaml, sinon surcharge pour ce run")
args = parser.parse_args()

P = yaml.safe_load(open('params.yaml'))
algo = P['entrainement']['algorithme'] if args.algorithme == 'params' else args.algorithme
seuil = P['validation']['seuil_f1']                       # lu dans params.yaml, jamais en dur
mlflow.set_tracking_uri(P['mlflow']['tracking_uri'])
mlflow.set_experiment(P['mlflow']['experience'])


def etape(nom, *arguments):
    """Une etape = un script = un run enfant ; sys.executable garantit le python du venv."""
    with mlflow.start_run(run_name=nom, nested=True):
        subprocess.run([sys.executable, f'src/{nom}.py', *arguments], check=True)


with mlflow.start_run(run_name=f'pipeline | {algo}'):    # run parent
    etape('preparer')
    etape('entrainer', algo)
    etape('evaluer')

    mets = json.load(open('reports/metrics.json'))
    infos = json.load(open('models/infos.json'))
    mlflow.log_params({'algorithme': algo, 'test_size': P['preparation']['test_size'],
                       'random_state': P['preparation']['random_state'], 'seuil_f1': seuil,
                       **{f'hp_{k}': v for k, v in infos['hyperparametres'].items()}})
    mlflow.log_metrics({**mets, 'duree_entrainement_s': infos['duree_entrainement_s']})
    mlflow.log_artifact('reports/confusion.png')
    mlflow.log_artifact('reports/metrics.json')
    commit = subprocess.getoutput('git rev-parse --short HEAD')
    mlflow.set_tags({'jeu_de_donnees': 'referentiel des medicaments CNOPS 2014',
                     'source': 'data.gov.ma', 'donnees_md5': P['donnees']['md5_attendu'],
                     'commit': commit})

    if mets['f1'] >= seuil:                               # regle de validation
        train = pd.read_csv('data/prepare/train.csv')
        exemple = train.drop(columns='generique').astype('float64').head(3)   # signature : double
        mlflow.sklearn.log_model(
            joblib.load('models/model.pkl'), name='model', input_example=exemple,
            registered_model_name=P['mlflow']['modele_enregistre'],
            # types internes que skops refuse par defaut, declares un par un apres lecture
            # du message d'erreur (format skops impose par MLflow 3.16)
            skops_trusted_types=P['entrainement'].get('skops_trusted_types', {}).get(algo, []))
        mlflow.set_tag('statut', 'accepte')
        print(f"modele accepte (F1 {mets['f1']} >= {seuil}) et enregistre")
    else:
        mlflow.set_tag('statut', 'refuse')
        print(f"modele refuse : F1 {mets['f1']} < seuil {seuil}")
        sys.exit(1)                                        # code de sortie different de zero
