"""Construit le workflow Orange de la partie A et l'enregistre en workflows/fraude-tp5.ows.

1. chaque widget est cree et regle comme dans l'enonce (outillage de test d'Orange, hors ecran),
   et les donnees circulent reellement : File -> Data Sampler -> Test and Score...
2. les reglages de chaque widget sont recuperes avec la fonction de sauvegarde d'Orange
   (settingsHandler.pack_data), contextes compris (role "target" de fraude, cible 1 de Test and Score) ;
3. le schema (widgets + reglages + liens) est ecrit au format .ows, ouvrable par File > Open,
   et le canevas est dessine dans captures/orange_workflow.png.
"""
import os, sys, time
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QPA_FONTDIR', r'C:\Windows\Fonts')
from orangewidget.tests.base import WidgetTest


class Atelier(WidgetTest):
    def runTest(self): pass


Atelier.setUpClass(); w = Atelier(); w.setUp()
from AnyQt.QtGui import QFont
from AnyQt.QtWidgets import QApplication
QApplication.setFont(QFont('Segoe UI', 9))
from Orange.data import DiscreteVariable
from Orange.widgets.utils.domaineditor import Column, Place
from Orange.widgets.data.owfile import OWFile
from Orange.widgets.data.owtable import OWTable
from Orange.widgets.data.owdatasampler import OWDataSampler
from Orange.widgets.data.owpreprocess import OWPreprocess
from Orange.widgets.model.owlogisticregression import OWLogisticRegression
from Orange.widgets.model.owknn import OWKNNLearner
from Orange.widgets.model.owtree import OWTreeLearner
from Orange.widgets.model.owrandomforest import OWRandomForest
from Orange.widgets.model.owgradientboosting import OWGradientBoosting
from Orange.widgets.model.owsavemodel import OWSaveModel
from Orange.widgets.evaluate.owtestandscore import OWTestAndScore
from Orange.widgets.evaluate.owconfusionmatrix import OWConfusionMatrix
from Orange.widgets.evaluate.owrocanalysis import OWROCAnalysis
from Orange.widgets.evaluate.owpredictions import OWPredictions
CAPT = sys.argv[1] if len(sys.argv) > 1 else 'captures'

# --- File : chargement + fraude categorical / role target (double-clic sur Role > target)
f = w.create_widget(OWFile)
f.add_path(os.path.abspath('data/transactions.csv')); f.source = f.LOCAL_FILE; f.load_data()
modele = f.domain_editor.model()
for var in modele.variables:
    if var[Column.name] == 'fraude':
        var[Column.tpe], var[Column.place], var[Column.values] = DiscreteVariable, Place.class_var, '0, 1'
f.apply_domain_edit()
data = w.get_output(f.Outputs.data, widget=f)
print('File ->', len(data), 'lignes | domaine :', data.domain)
f.resize(560, 640); f.show(); w.process_events(); f.grab().save(os.path.join(CAPT, 'orange_file.png'))

table = w.create_widget(OWTable); w.send_signal(table.Inputs.data, data, widget=table)
ds = w.create_widget(OWDataSampler, stored_settings={
    'sampling_type': OWDataSampler.FixedProportion, 'sampleSizePercentage': 75, 'use_seed': True, 'stratify': True})
w.send_signal(ds.Inputs.data, data, widget=ds)
train = w.get_output(ds.Outputs.data_sample, widget=ds); test = w.get_output(ds.Outputs.remaining_data, widget=ds)
pp = w.create_widget(OWPreprocess, stored_settings={'storedsettings': {'name': '', 'preprocessors': [
    ('orange.preprocess.scale', {'method': 2})]}})
lr = w.create_widget(OWLogisticRegression); knn = w.create_widget(OWKNNLearner); tree = w.create_widget(OWTreeLearner)
rf = w.create_widget(OWRandomForest, stored_settings={'n_estimators': 100, 'use_random_state': True})
gb = w.create_widget(OWGradientBoosting)
w.send_signal(knn.Inputs.preprocessor, w.get_output(pp.Outputs.preprocessor, widget=pp), widget=knn)
ts = w.create_widget(OWTestAndScore); ts.resampling = OWTestAndScore.TestOnTest
w.send_signal(ts.Inputs.train_data, train, widget=ts); w.send_signal(ts.Inputs.test_data, test, widget=ts)
for i, lw in enumerate((lr, knn, tree, rf, gb)):
    w.send_signal(ts.Inputs.learner, w.get_output(lw.Outputs.learner, widget=lw), i, widget=ts)
w.wait_until_finished(widget=ts, timeout=180000)
ts.class_selection = '1'; ts._on_target_class_changed()
res = w.get_output(ts.Outputs.evaluations_results, widget=ts)
cm = w.create_widget(OWConfusionMatrix); w.send_signal(cm.Inputs.evaluation_results, res, widget=cm)
cm.selected_learner = [4]; cm._learner_changed()
roc = w.create_widget(OWROCAnalysis); w.send_signal(roc.Inputs.evaluation_results, res, widget=roc)
w.send_signal(gb.Inputs.data, train, widget=gb)
save = w.create_widget(OWSaveModel, stored_settings={'filename': os.path.abspath('models/fraude-gb.pkcls'),
                                                     'auto_save': False})
w.send_signal(save.Inputs.model, w.get_output(gb.Outputs.model, widget=gb), widget=save)
pred = w.create_widget(OWPredictions)
w.send_signal(pred.Inputs.data, test, widget=pred)
w.send_signal(pred.Inputs.predictors, w.get_output(gb.Outputs.model, widget=gb), 0, widget=pred)
m = ts.score_table.model
print('Test and Score :', [(m.index(r, 0).data(), m.index(r, 3).data()) for r in range(m.rowCount())])

# --- schema .ows : noeuds (reglages reels) + liens
from Orange.canvas import config as oconfig
from orangecanvas.registry import WidgetRegistry
from orangecanvas.scheme import Scheme, SchemeNode, SchemeLink
cfg = oconfig.Config(); reg = WidgetRegistry(); cfg.widget_discovery(reg).run(cfg.widgets_entry_points())
schema = Scheme(title='TP5 - detection de fraude (partie A)',
                description='File -> Data Sampler (75 %, replicable, stratifie) -> Test and Score '
                            '(test on test data, cible 1) ; 5 learners ; Preprocess (Normalize) -> kNN ; '
                            'Confusion Matrix, ROC ; Gradient Boosting -> Save Model, Predictions.')
noeuds = {}
for cle, widget, titre, pos in [
        ('file', f, 'File', (40, 300)), ('table', table, 'Data Table', (220, 120)),
        ('ds', ds, 'Data Sampler', (220, 300)), ('pp', pp, 'Preprocess', (220, 520)),
        ('gb', gb, 'Gradient Boosting', (420, 140)), ('lr', lr, 'Logistic Regression', (420, 380)),
        ('knn', knn, 'kNN', (420, 500)), ('tree', tree, 'Tree', (420, 620)),
        ('rf', rf, 'Random Forest', (420, 740)), ('ts', ts, 'Test and Score', (640, 440)),
        ('save', save, 'Save Model', (640, 80)), ('pred', pred, 'Predictions', (640, 230)),
        ('cm', cm, 'Confusion Matrix', (840, 380)), ('roc', roc, 'ROC Analysis', (840, 520))]:
    d = reg.widget(f'{type(widget).__module__}.{type(widget).__name__}')
    props = widget.settingsHandler.pack_data(widget)              # reglages tels qu'Orange les sauve
    noeuds[cle] = SchemeNode(d, title=titre, position=pos, properties=props)
    schema.add_node(noeuds[cle])


def lien(a, sortie, b, entree):
    def canal(canaux, nom):
        return ([c for c in canaux if c.name == nom] or [c for c in canaux if c.name.split()[0] == nom.split()[0]])[0]
    schema.add_link(SchemeLink(noeuds[a], canal(noeuds[a].output_channels(), sortie),
                               noeuds[b], canal(noeuds[b].input_channels(), entree)))


lien('file', 'Data', 'table', 'Data'); lien('file', 'Data', 'ds', 'Data')
lien('ds', 'Data Sample', 'ts', 'Data'); lien('ds', 'Remaining Data', 'ts', 'Test Data')
for l in ('lr', 'knn', 'tree', 'rf', 'gb'):
    lien(l, 'Learner', 'ts', 'Learner')
lien('pp', 'Preprocessor', 'knn', 'Preprocessor')
lien('ts', 'Evaluation Results', 'cm', 'Evaluation Results'); lien('ts', 'Evaluation Results', 'roc', 'Evaluation')
lien('ds', 'Data Sample', 'gb', 'Data'); lien('gb', 'Model', 'save', 'Model')
lien('gb', 'Model', 'pred', 'Predictors'); lien('ds', 'Remaining Data', 'pred', 'Data')
os.makedirs('workflows', exist_ok=True)
with open('workflows/fraude-tp5.ows', 'wb') as fh:
    schema.save_to(fh, pretty=True, pickle_fallback=True)
print('workflows/fraude-tp5.ows :', os.path.getsize('workflows/fraude-tp5.ows'), 'octets,',
      len(schema.nodes), 'widgets,', len(schema.links), 'liens')

from orangecanvas.document.schemeedit import SchemeEditWidget
ed = SchemeEditWidget(); ed.setRegistry(reg); ed.setScheme(schema); ed.resize(1120, 900); ed.show(); w.process_events()
vue = ed.view(); vue.fitInView(vue.scene().itemsBoundingRect().adjusted(-30, -30, 30, 30), 1); w.process_events()
ed.grab().save(os.path.join(CAPT, 'orange_workflow.png')); print('canevas dessine')

# PyQt peut planter en liberant ses objets a la fermeture de l'interpreteur (0xC0000005) :
# les resultats etant ecrits, on termine le processus directement.
sys.stdout.flush(); sys.stderr.flush(); os._exit(0)
