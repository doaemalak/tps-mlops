"""D5 et D6 : le workflow Orange, avec les vrais widgets (hors ecran), directement sur le fichier XLSX brut.

File (roles) -> Feature Constructor (cible) -> Select Columns -> Data Sampler (75 %, reproductible, stratifie)
-> Test and Score (test on test data, cible 1) avec foret, logistique, Naive Bayes -> Confusion Matrix.
Lance avec l'environnement Orange ; ecrit orange/remboursement-<matricule>.ows, les captures et les scores.
"""
import json, os, sys
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QPA_FONTDIR', r'C:\Windows\Fonts')
import yaml
from orangewidget.tests.base import WidgetTest


class Atelier(WidgetTest):
    def runTest(self): pass


Atelier.setUpClass(); w = Atelier(); w.setUp()
from AnyQt.QtGui import QFont
from AnyQt.QtWidgets import QApplication
QApplication.setFont(QFont('Segoe UI', 9))
from Orange.data import DiscreteVariable
from Orange.evaluation import scoring
from Orange.widgets.data.owfile import OWFile
from Orange.widgets.data.owfeatureconstructor import OWFeatureConstructor, DiscreteDescriptor
from Orange.widgets.data.owselectcolumns import OWSelectAttributes
from Orange.widgets.data.owdatasampler import OWDataSampler
from Orange.widgets.evaluate.owtestandscore import OWTestAndScore
from Orange.widgets.evaluate.owconfusionmatrix import OWConfusionMatrix
from Orange.widgets.model.owlogisticregression import OWLogisticRegression
from Orange.widgets.model.ownaivebayes import OWNaiveBayes
from Orange.widgets.model.owrandomforest import OWRandomForest
from Orange.widgets.utils.domaineditor import Column, Place

P = yaml.safe_load(open('params.yaml', encoding='utf-8')); MAT = P['matricule']
CAPT = 'captures'; os.makedirs(CAPT, exist_ok=True)
META = ['CODE', 'NOM', 'DCI1', 'DOSAGE1', 'UNITE_DOSAGE1', 'PRESENTATION', 'TAUX_REMBOURSEMENT']
FEATURES = ['PPV', 'PH', 'PRIX_BR', 'PRINCEPS_GENERIQUE', 'FORME']


def capture(widget, nom, taille):
    widget.resize(*taille); widget.show(); w.process_events()
    widget.grab().save(os.path.join(CAPT, f'orange_{nom}.png')); print('   capture', nom)


# File : roles des colonnes
f = w.create_widget(OWFile)
f.add_path(os.path.abspath(P['donnees']['fichier_brut'])); f.source = f.LOCAL_FILE; f.load_data()
for var in f.domain_editor.model().variables:
    if var[Column.name] in META:
        var[Column.place] = Place.meta
    if var[Column.name] == 'FORME':           # lue comme du texte (trop de valeurs) : on la veut categorielle
        var[Column.tpe], var[Column.place] = DiscreteVariable, Place.feature
f.apply_domain_edit()
data = w.get_output(f.Outputs.data, widget=f)
print('File :', len(data), 'lignes | attributs :', [v.name for v in data.domain.attributes], '| metas :', [v.name for v in data.domain.metas])
capture(f, 'file', (640, 620))

# Feature Constructor : la cible, comme dans le pipeline
fc = w.create_widget(OWFeatureConstructor)
w.send_signal(fc.Inputs.data, data, widget=fc)
fc.featuremodel[:] = [DiscreteDescriptor('non_rembourse', '"1" if TAUX_REMBOURSEMENT == "0%" else "0"', (), False)]
fc.descriptors = list(fc.featuremodel)
fc.apply(); w.wait_until_finished(widget=fc, timeout=120000)
data2 = w.get_output(fc.Outputs.data, widget=fc)
cible = data2.domain['non_rembourse']
print('Feature Constructor :', cible.name, cible.values, '| classe 1 :', int((data2.get_column('non_rembourse') == cible.values.index('1')).sum()))
capture(fc, 'feature_constructor', (760, 420))

# Select Columns : cible, 5 variables, le taux ecarte (il contient la reponse)
sc = w.create_widget(OWSelectAttributes)
w.send_signal(sc.Inputs.data, data2, widget=sc)
tous = {v.name: v for v in list(data2.domain.variables) + list(data2.domain.metas)}
sc.available_attrs[:] = [tous['TAUX_REMBOURSEMENT']]
sc.used_attrs[:] = [tous[n] for n in FEATURES]
sc.class_attrs[:] = [tous['non_rembourse']]
sc.meta_attrs[:] = [tous[n] for n in META if n != 'TAUX_REMBOURSEMENT']
sc.commit.now(); w.process_events()
data3 = w.get_output(sc.Outputs.data, widget=sc)
print('Select Columns :', [v.name for v in data3.domain.attributes], '| cible', data3.domain.class_var.name, '| metas', [v.name for v in data3.domain.metas])
capture(sc, 'select_columns', (760, 520))

# Data Sampler : 75 %, reproductible, stratifie (graine interne d'Orange)
ds = w.create_widget(OWDataSampler, stored_settings={
    'sampling_type': OWDataSampler.FixedProportion, 'sampleSizePercentage': 75, 'use_seed': True, 'stratify': True})
w.send_signal(ds.Inputs.data, data3, widget=ds)
train = w.get_output(ds.Outputs.data_sample, widget=ds); reste = w.get_output(ds.Outputs.remaining_data, widget=ds)
print(f'Data Sampler : {len(train)} | {len(reste)}')

# Trois apprenants, test sur les donnees restantes, classe cible 1
apprenants = [('Foret ' + MAT, OWRandomForest, {'n_estimators': 100, 'use_random_state': True}),
              ('Logistique ' + MAT, OWLogisticRegression, {}), ('Naive Bayes ' + MAT, OWNaiveBayes, {})]
ts = w.create_widget(OWTestAndScore); ts.resampling = OWTestAndScore.TestOnTest
w.send_signal(ts.Inputs.train_data, train, widget=ts); w.send_signal(ts.Inputs.test_data, reste, widget=ts)
widgets_a = []
for i, (nom, W, reglages) in enumerate(apprenants):
    a = w.create_widget(W, stored_settings={'learner_name': nom, **reglages}); widgets_a.append(a)
    w.send_signal(ts.Inputs.learner, w.get_output(a.Outputs.learner, widget=a), i, widget=ts)
w.wait_until_finished(widget=ts, timeout=300000)
ts.class_selection = '1'; ts._on_target_class_changed()
res = w.get_output(ts.Outputs.evaluations_results, widget=ts)
ind1 = cible.values.index('1')
auc = scoring.AUC(res, target=ind1); f1 = scoring.F1(res, target=ind1); pr = scoring.Precision(res, target=ind1); rc = scoring.Recall(res, target=ind1)
scores = {a[0]: {'auc': round(float(auc[i]), 4), 'f1': round(float(f1[i]), 4), 'precision': round(float(pr[i]), 4), 'recall': round(float(rc[i]), 4)} for i, a in enumerate(apprenants)}
for n, s in scores.items():
    print(f"{n:28s} AUC {s['auc']:.4f} | F1 {s['f1']:.4f} | precision {s['precision']:.4f} | rappel {s['recall']:.4f}")
capture(ts, 'test_and_score', (1100, 500))

# Matrice de confusion du meilleur apprenant (F1)
i_best = max(range(len(apprenants)), key=lambda i: float(f1[i]))
cm = w.create_widget(OWConfusionMatrix)
w.send_signal(cm.Inputs.evaluation_results, res, widget=cm)
cm.selected_learner = [i_best]; cm._learner_changed(); w.process_events()
capture(cm, 'confusion', (820, 420))
p = res.predicted[i_best]; y = res.actual
matrice = [[int(((y == a) & (p == b)).sum()) for b in (0, 1)] for a in (0, 1)]
print(f"Meilleur apprenant : {apprenants[i_best][0]} | reel 0 : {matrice[0]} | reel 1 : {matrice[1]} | non remboursees manquees : {matrice[ind1][1 - ind1]}")
json.dump({'scores': scores, 'meilleur': apprenants[i_best][0], 'matrice_reel_lignes_0_1': matrice, 'manquees': matrice[ind1][1 - ind1],
           'train': len(train), 'reste': len(reste)}, open('reports/orange_d5.json', 'w', newline='\n'), indent=2)

# Schema .ows et dessin du canevas, avec le matricule en annotation
from Orange.canvas import config as oconfig
from orangecanvas.registry import WidgetRegistry
from orangecanvas.scheme import Scheme, SchemeNode, SchemeLink, SchemeTextAnnotation
cfg = oconfig.Config(); reg = WidgetRegistry(); cfg.widget_discovery(reg).run(cfg.widgets_entry_points())
schema = Scheme(title=f'TP synthese 2 - {MAT} - remboursement', description='Cible non_rembourse sur le XLSX brut ; foret, logistique, Naive Bayes.')
noeuds = {}
for cle, wg, titre, pos in [('file', f, 'File', (40, 220)), ('fc', fc, 'Feature Constructor', (200, 220)),
                            ('sc', sc, 'Select Columns', (360, 220)), ('ds', ds, 'Data Sampler', (520, 220)),
                            ('a0', widgets_a[0], apprenants[0][0], (520, 40)), ('a1', widgets_a[1], apprenants[1][0], (520, 400)),
                            ('a2', widgets_a[2], apprenants[2][0], (680, 440)),
                            ('ts', ts, 'Test and Score', (760, 220)), ('cm', cm, 'Confusion Matrix', (960, 220))]:
    d = reg.widget(f'{type(wg).__module__}.{type(wg).__name__}')
    noeuds[cle] = SchemeNode(d, title=titre, position=pos, properties=wg.settingsHandler.pack_data(wg)); schema.add_node(noeuds[cle])


def lien(a, s, b, e):
    canal = lambda cs, n: ([c for c in cs if c.name == n] or [c for c in cs if c.name.split()[0] == n.split()[0]])[0]
    schema.add_link(SchemeLink(noeuds[a], canal(noeuds[a].output_channels(), s), noeuds[b], canal(noeuds[b].input_channels(), e)))


lien('file', 'Data', 'fc', 'Data'); lien('fc', 'Data', 'sc', 'Data'); lien('sc', 'Data', 'ds', 'Data')
lien('ds', 'Data Sample', 'ts', 'Data'); lien('ds', 'Remaining Data', 'ts', 'Test Data')
for c in ('a0', 'a1', 'a2'):
    lien(c, 'Learner', 'ts', 'Learner')
lien('ts', 'Evaluation Results', 'cm', 'Evaluation Results')
schema.add_annotation(SchemeTextAnnotation((40.0, 20.0, 380.0, 60.0), f'Matricule {MAT} - graine G = {P["graine"]}'))
ows = f'orange/remboursement-{MAT}.ows'
with open(ows, 'wb') as fh:
    schema.save_to(fh, pretty=True, pickle_fallback=True)
print(ows, ':', len(schema.nodes), 'widgets,', len(schema.links), 'liens')
from orangecanvas.document.schemeedit import SchemeEditWidget
ed = SchemeEditWidget(); ed.setRegistry(reg); ed.setScheme(schema); ed.resize(1180, 640); ed.show(); w.process_events()
vue = ed.view(); vue.fitInView(vue.scene().itemsBoundingRect().adjusted(-30, -30, 30, 30), 1); w.process_events()
ed.grab().save(os.path.join(CAPT, 'orange_workflow.png')); print('canevas dessine')
sys.stdout.flush(); sys.stderr.flush(); os._exit(0)
