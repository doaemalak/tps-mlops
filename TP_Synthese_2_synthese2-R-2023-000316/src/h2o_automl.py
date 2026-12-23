"""D3 : H2O AutoML, 10 modeles au plus, graine G, reseaux de neurones exclus. H2O doit tourner sur le port 54321."""
import json, sys
import h2o
import mlflow
import pandas as pd
from h2o.automl import H2OAutoML
from sklearn.metrics import f1_score, precision_score, recall_score
sys.path.insert(0, 'src')
from commun import params
from preparation import CIBLE
from suivi import connecter, etiquettes

P = connecter(params()); G = P['graine']
h2o.init(url='http://127.0.0.1:54321')
train, test = pd.read_csv(P['donnees']['train']), pd.read_csv(P['donnees']['test'])
htr, hte = h2o.H2OFrame(train), h2o.H2OFrame(test)
for f in (htr, hte):
    f[CIBLE] = f[CIBLE].asfactor()
aml = H2OAutoML(max_models=P['automl']['h2o_max_modeles'], seed=G, exclude_algos=['DeepLearning'],
                project_name=P['matricule'])
aml.train(y=CIBLE, training_frame=htr)
classement = aml.leaderboard.as_data_frame()
print('projet AutoML :', P['matricule'], '| metrique de classement :', aml.leaderboard.columns[1])
print(classement.iloc[:, :3].head(12).round(4).to_string(index=False))
pred = aml.leader.predict(hte).as_data_frame()['predict'].astype(int)
y = test[CIBLE]
m = {'f1': round(f1_score(y, pred), 4), 'precision': round(precision_score(y, pred), 4), 'recall': round(recall_score(y, pred), 4)}
print('modele en tete :', aml.leader.model_id)
print('F1 sur le jeu de test :', m['f1'], '| precision', m['precision'], '| rappel', m['recall'])
with mlflow.start_run(run_name=f"h2o automl | {P['matricule']}"):
    mlflow.log_params({'outil': 'h2o', 'max_modeles': P['automl']['h2o_max_modeles'], 'modele': aml.leader.model_id, 'graine': G})
    mlflow.log_metrics(m)
    mlflow.set_tags(etiquettes(P))
json.dump({'modele': aml.leader.model_id, 'metrique': aml.leaderboard.columns[1], **m}, open('reports/h2o.json', 'w', newline='\n'), indent=2)
