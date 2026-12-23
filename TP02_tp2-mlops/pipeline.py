import subprocess, sys, json, yaml, joblib, skops.io, mlflow, mlflow.sklearn
P = yaml.safe_load(open('params.yaml'))
mlflow.set_tracking_uri('http://127.0.0.1:5000')
mlflow.set_experiment('tp2-pipeline')
with mlflow.start_run(run_name='pipeline'):                 # execution parente
    for etape in ['valider', 'preparer', 'entrainer', 'evaluer']:
        with mlflow.start_run(run_name=etape, nested=True): # execution enfant
            subprocess.run([sys.executable, f'src/{etape}.py'], check=True)  # python du venv
    mets = json.load(open('reports/metrics.json'))
    # prefixe par section : 'random_state' existe dans preparation ET entrainement
    mlflow.log_params({f'{s}.{k}': v for s in ('preparation', 'entrainement') for k, v in P[s].items()})
    mlflow.log_metrics(mets)
    mlflow.log_artifact('reports/confusion.png')
    seuil = P['validation']['seuil_f1']
    if mets['f1'] >= seuil:                                 # regle de validation
        modele = joblib.load('models/model.pkl')
        # types internes du modele que skops refuse par defaut (Tree pour une foret,
        # numpy.log10 pour la regression logistique...) : on fait confiance au modele
        # que l'on vient d'entrainer soi-meme
        confiance = skops.io.get_untrusted_types(data=skops.io.dumps(modele))
        mlflow.sklearn.log_model(modele, name='model', registered_model_name='fraude-tp2',
                                 skops_trusted_types=confiance)
        print(f"modele accepte (F1 {mets['f1']} >= {seuil}) et enregistre")
    else:
        mlflow.set_tag('statut', 'refuse')
        raise SystemExit(f"modele refuse : F1 {mets['f1']} < seuil {seuil}")
