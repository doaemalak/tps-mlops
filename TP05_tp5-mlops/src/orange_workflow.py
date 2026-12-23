"""Partie A (etapes 4 a 6) : le workflow Orange execute avec les VRAIS widgets d'Orange 3.40.

Lance dans l'environnement Orange ($HOME\\orange-env), hors ecran (QT_QPA_PLATFORM=offscreen) :
les widgets File/Data Table, Data Sampler, Test and Score, Preprocess, les cinq learners,
Confusion Matrix et ROC Analysis recoivent les memes reglages que dans l'enonce ; leurs fenetres
sont capturees en PNG (captures/orange_*.png) et les scores ecrits dans reports/orange_resultats.json.
"""
import os, sys, json, pickle
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from Orange.data import Table, Domain, DiscreteVariable
from Orange.evaluation import scoring
from Orange.preprocess import Normalize
from orangewidget.tests.base import WidgetTest
from Orange.widgets.data.owtable import OWTable
from Orange.widgets.data.owdatasampler import OWDataSampler
from Orange.widgets.evaluate.owtestandscore import OWTestAndScore
from Orange.widgets.evaluate.owconfusionmatrix import OWConfusionMatrix
from Orange.widgets.evaluate.owrocanalysis import OWROCAnalysis
from Orange.widgets.data.owpreprocess import OWPreprocess
from Orange.widgets.model.owlogisticregression import OWLogisticRegression
from Orange.widgets.model.owknn import OWKNNLearner
from Orange.widgets.model.owtree import OWTreeLearner
from Orange.widgets.model.owrandomforest import OWRandomForest
from Orange.widgets.model.owgradientboosting import OWGradientBoosting

CAPT = sys.argv[1] if len(sys.argv) > 1 else 'captures'
os.makedirs(CAPT, exist_ok=True); os.makedirs('reports', exist_ok=True); os.makedirs('models', exist_ok=True)


class Atelier(WidgetTest):                      # outillage de test d'Orange, utilise hors unittest
    def runTest(self): pass


Atelier.setUpClass()
w = Atelier(); w.setUp()
from AnyQt.QtGui import QFont
from AnyQt.QtWidgets import QApplication
QApplication.setFont(QFont('Segoe UI', 9))           # police lisible pour les captures


def capture(widget, nom, taille=(900, 560)):
    widget.resize(*taille); widget.show(); w.process_events()
    widget.grab().save(os.path.join(CAPT, f'orange_{nom}.png')); print('   capture', nom)


# Etape 4 : File + role "target" sur fraude (categorical), comme dans le widget File
brut = Table.from_file('data/transactions.csv')
fraude = DiscreteVariable('fraude', values=('0', '1'))
attrs = [v for v in brut.domain.attributes if v.name != 'fraude']
domaine = Domain(attrs, fraude)
data = Table.from_numpy(domaine, brut.X[:, [brut.domain.index(v) for v in attrs]],
                        brut.get_column('fraude').astype(int))
print('Etape 4 :', len(data), 'instances |',
      ', '.join(f'{v.name} ({"categorical" if v.is_discrete else "numeric"})' for v in data.domain.attributes),
      f'| cible {data.domain.class_var.name} {data.domain.class_var.values}')
table = w.create_widget(OWTable); w.send_signal(table.Inputs.data, data, widget=table)
capture(table, 'data_table', (900, 420))

# Etape 5 : Data Sampler 75 %, replicable, stratifie
ds = w.create_widget(OWDataSampler, stored_settings={
    'sampling_type': OWDataSampler.FixedProportion, 'sampleSizePercentage': 75,
    'use_seed': True, 'stratify': True})
w.send_signal(ds.Inputs.data, data, widget=ds)
train = w.get_output(ds.Outputs.data_sample, widget=ds)
test = w.get_output(ds.Outputs.remaining_data, widget=ds)
print(f'Etape 5 : Data Sampler 5000 -> {len(train)} | {len(test)}')
capture(ds, 'data_sampler', (420, 560))

ts = w.create_widget(OWTestAndScore)
ts.resampling = OWTestAndScore.TestOnTest          # "Test on test data" (reglage direct : pas de migration)
w.send_signal(ts.Inputs.train_data, train, widget=ts)
w.send_signal(ts.Inputs.test_data, test, widget=ts)
learners = {}
for i, (nom, W, reglages) in enumerate([
        ('Logistic Regression', OWLogisticRegression, {}),
        ('kNN', OWKNNLearner, {}),
        ('Tree', OWTreeLearner, {}),
        ('Random Forest', OWRandomForest, {'n_estimators': 10, 'use_random_state': True}),
        ('Gradient Boosting', OWGradientBoosting, {})]):
    lw = w.create_widget(W, stored_settings=reglages)
    learners[nom] = lw
    w.send_signal(ts.Inputs.learner, w.get_output(lw.Outputs.learner, widget=lw), i, widget=ts)


import time
DUREES = {}


def evaluer(titre):
    t0 = time.perf_counter()
    w.wait_until_finished(widget=ts, timeout=120000)
    DUREES[titre] = round(time.perf_counter() - t0, 2)
    ts.class_selection = '1'; ts._on_target_class_changed()      # 'Evaluation results for target' = 1
    res = w.get_output(ts.Outputs.evaluations_results, widget=ts)
    noms = [str(l) for l in res.learner_names] if hasattr(res, 'learner_names') else list(learners)
    tab = {}
    auc = scoring.AUC(res, target=1); ca = scoring.CA(res)
    f1 = scoring.F1(res, target=1); pr = scoring.Precision(res, target=1); rc = scoring.Recall(res, target=1)
    print(f'\n{titre}\n{"Model":20s} {"AUC":>6s} {"CA":>6s} {"F1":>6s} {"Prec":>6s} {"Recall":>6s}')
    for k, nom in enumerate(learners):
        tab[nom] = {'auc': round(float(auc[k]), 3), 'ca': round(float(ca[k]), 3), 'f1': round(float(f1[k]), 3),
                    'precision': round(float(pr[k]), 3), 'recall': round(float(rc[k]), 3)}
        t = tab[nom]
        print(f"{nom:20s} {t['auc']:6.3f} {t['ca']:6.3f} {t['f1']:6.3f} {t['precision']:6.3f} {t['recall']:6.3f}")
    return res, tab


res_avant, avant = evaluer('Etape 5 : Test and Score (test on test data, target = 1)')
capture(ts, 'test_and_score_avant', (1100, 520))

# Etape 6 : Preprocess (Normalize, standardize mu=0 sigma2=1) -> kNN ; forest 10 -> 100 arbres
pp = w.create_widget(OWPreprocess, stored_settings={'storedsettings': {'name': '', 'preprocessors': [
    ('orange.preprocess.scale', {'method': 2})]}})
prepro = w.get_output(pp.Outputs.preprocessor, widget=pp)
print('\nEtape 6 : preprocesseur du widget Preprocess :', prepro)
capture(pp, 'preprocess', (900, 520))
knn = learners['kNN']
w.send_signal(knn.Inputs.preprocessor, prepro, widget=knn)
w.send_signal(ts.Inputs.learner, w.get_output(knn.Outputs.learner, widget=knn), 1, widget=ts)
rf = learners['Random Forest']; rf.n_estimators = 100; rf.apply()
w.send_signal(ts.Inputs.learner, w.get_output(rf.Outputs.learner, widget=rf), 3, widget=ts)
res_apres, apres = evaluer('Etape 6 : apres normalisation du kNN et forest a 100 arbres')
capture(ts, 'test_and_score_apres', (1100, 520))

cm = w.create_widget(OWConfusionMatrix)
w.send_signal(cm.Inputs.evaluation_results, res_apres, widget=cm)
cm.selected_learner = [4]; cm._learner_changed(); w.process_events()
capture(cm, 'confusion_gb', (760, 420))
gb = res_apres.predicted[4]; reel = res_apres.actual
mat = [[int(((reel == a) & (gb == b)).sum()) for b in (0, 1)] for a in (0, 1)]
print(f'Matrice Gradient Boosting : reel0 {mat[0]} | reel1 {mat[1]}')

roc = w.create_widget(OWROCAnalysis)
w.send_signal(roc.Inputs.evaluation_results, res_apres, widget=roc)
roc.target_index = 1; roc._on_target_changed() if hasattr(roc, '_on_target_changed') else None
w.process_events(); capture(roc, 'roc', (900, 620))

# Modele utilisable hors de Test and Score : Data Sampler -> Gradient Boosting -> Save Model
gbw = learners['Gradient Boosting']
w.send_signal(gbw.Inputs.data, train, widget=gbw)
modele = w.get_output(gbw.Outputs.model, widget=gbw)
with open('models/fraude-gb.pkcls', 'wb') as f:                   # format du widget Save Model
    pickle.dump(modele, f)
taille = os.path.getsize('models/fraude-gb.pkcls')
print(f'models/fraude-gb.pkcls : {taille / 1024:.0f} Ko')

json.dump({'avant': avant, 'apres': apres, 'matrice_gb': mat, 'train': len(train), 'test': len(test),
           'pkcls_ko': round(taille / 1024), 'durees_s': DUREES}, open('reports/orange_resultats.json', 'w'), indent=2)
print('reports/orange_resultats.json ecrit')

# PyQt peut planter en liberant ses objets a la fermeture de l'interpreteur (0xC0000005) :
# les resultats etant ecrits, on termine le processus directement.
sys.stdout.flush(); sys.stderr.flush(); os._exit(0)
