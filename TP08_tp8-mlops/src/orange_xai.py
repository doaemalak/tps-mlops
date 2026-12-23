"""Etape 12 (partie B) : les explications d'Orange (add-on Explain) avec les VRAIS widgets d'Orange 3.40.

Lance dans l'environnement Orange du TP 5 ($HOME\\orange-env), hors ecran (QT_QPA_PLATFORM=offscreen) :
File (fraude = target, categorical) -> Data Sampler (75 %, replicable, stratifie) -> Random Forest (100 arbres,
replicable) -> Feature Importance, Explain Model, ICE (montant) et Explain Prediction (Mme Benali, lue par un
second File sur data/benali.csv), classe cible 1 partout. Les fenetres sont capturees (captures/orange_*.png),
les valeurs relevees ecrites dans reports/orange_xai.json et le schema enregistre en workflows/explication-tp8.ows.
"""
import os, sys, json
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QPA_FONTDIR', r'C:\Windows\Fonts')
import numpy as np
from orangewidget.tests.base import WidgetTest


class Atelier(WidgetTest):                      # outillage de test d'Orange, utilise hors unittest
    def runTest(self): pass


Atelier.setUpClass(); w = Atelier(); w.setUp()
from AnyQt.QtGui import QFont
from AnyQt.QtWidgets import QApplication
QApplication.setFont(QFont('Segoe UI', 9))
from Orange.data import DiscreteVariable
from Orange.widgets.utils.domaineditor import Column, Place
from Orange.widgets.data.owfile import OWFile
from Orange.widgets.data.owdatasampler import OWDataSampler
from Orange.widgets.model.owrandomforest import OWRandomForest
from orangecontrib.explain.widgets.owpermutationimportance import OWPermutationImportance
from orangecontrib.explain.widgets.owexplainmodel import OWExplainModel
from orangecontrib.explain.widgets.owice import OWICE
from orangecontrib.explain.widgets.owexplainprediction import OWExplainPrediction
CAPT = sys.argv[1] if len(sys.argv) > 1 else 'captures'
os.makedirs(CAPT, exist_ok=True); os.makedirs('workflows', exist_ok=True)


def capture(widget, nom, taille):
    widget.resize(*taille); widget.show(); w.process_events()
    widget.grab().save(os.path.join(CAPT, f'orange_{nom}.png')); print('   capture', nom)


def cible_1(widget):                            # Target class = 1, comme un choix dans la liste deroulante
    combo = widget.controls.target_index
    combo.setCurrentIndex(1); combo.activated[int].emit(1); w.process_events()


# 1-2. File (fraude : categorical, role target) -> Data Sampler 75 %, replicable, stratifie
f = w.create_widget(OWFile)
f.add_path(os.path.abspath('data/transactions.csv')); f.source = f.LOCAL_FILE; f.load_data()
for var in f.domain_editor.model().variables:
    if var[Column.name] == 'fraude':
        var[Column.tpe], var[Column.place], var[Column.values] = DiscreteVariable, Place.class_var, '0, 1'
f.apply_domain_edit()
data = w.get_output(f.Outputs.data, widget=f)
print('File :', len(data), 'lignes |', ', '.join(f'{v.name} ({"categorical" if v.is_discrete else "numeric"})'
                                                for v in data.domain.attributes), '| cible', data.domain.class_var.name)
ds = w.create_widget(OWDataSampler, stored_settings={
    'sampling_type': OWDataSampler.FixedProportion, 'sampleSizePercentage': 75, 'use_seed': True, 'stratify': True})
w.send_signal(ds.Inputs.data, data, widget=ds)
train = w.get_output(ds.Outputs.data_sample, widget=ds); reste = w.get_output(ds.Outputs.remaining_data, widget=ds)
print(f'Data Sampler : {len(train)} | {len(reste)}')

# 3. Random Forest : 100 arbres, Replicable training
rf = w.create_widget(OWRandomForest, stored_settings={'n_estimators': 100, 'use_random_state': True})
w.send_signal(rf.Inputs.data, train, widget=rf)
modele = w.get_output(rf.Outputs.model, widget=rf)
print('Random Forest :', modele)

# 4. Feature Importance (permutation, 5 repetitions, baisse d'AUC) sur la Remaining Data
fi = w.create_widget(OWPermutationImportance)
w.send_signal(fi.Inputs.data, reste, widget=fi); w.send_signal(fi.Inputs.model, modele, widget=fi)
scores = [fi.controls.score_index.itemText(i) for i in range(fi.controls.score_index.count())]
if 'AUC' in scores and fi.score_index != scores.index('AUC'):
    fi.controls.score_index.setCurrentIndex(scores.index('AUC')); fi.controls.score_index.activated[int].emit(scores.index('AUC'))
w.wait_until_finished(widget=fi, timeout=300000); w.process_events()
imp = dict(zip(fi.results.names, np.mean(fi.results.x, axis=1).round(3).tolist()))
imp = dict(sorted(imp.items(), key=lambda t: -t[1]))
print(f'Feature Importance ({scores[fi.score_index]}, {fi.n_repeats} permutations) :', imp)
capture(fi, 'feature_importance', (760, 420))

# Explain Model (SHAP sur la Remaining Data), classe cible 1
em = w.create_widget(OWExplainModel)
w.send_signal(em.Inputs.data, reste, widget=em); w.send_signal(em.Inputs.model, modele, widget=em)
w.wait_until_finished(widget=em, timeout=300000); cible_1(em); w.wait_until_finished(widget=em, timeout=300000)
capture(em, 'explain_model', (900, 560))

# ICE sur le montant, classe cible 1, centre, courbe moyenne
ice = w.create_widget(OWICE)
w.send_signal(ice.Inputs.data, reste, widget=ice); w.send_signal(ice.Inputs.model, modele, widget=ice)
w.wait_until_finished(widget=ice, timeout=300000)
ice.feature = data.domain['montant']; ice.set_list_view_selection(); ice._run()
w.wait_until_finished(widget=ice, timeout=300000); cible_1(ice)
print('ICE : variable', ice.feature.name, '| classe cible', ice.controls.target_index.currentText(),
      '| centre', ice.centered, '| moyenne', ice.show_mean)
capture(ice, 'ice_montant', (900, 560))

# 5-6. Explain Prediction : Model, Background Data (Data Sample) et Data = File(benali.csv)
fb = w.create_widget(OWFile)
fb.add_path(os.path.abspath('data/benali.csv')); fb.source = fb.LOCAL_FILE; fb.load_data()
benali = w.get_output(fb.Outputs.data, widget=fb)
print('File benali.csv :', ', '.join(f'{v.name}={benali[0][v]}' for v in benali.domain.attributes))
ep = w.create_widget(OWExplainPrediction)
w.send_signal(ep.Inputs.model, modele, widget=ep); w.send_signal(ep.Inputs.background_data, train, widget=ep)
w.send_signal(ep.Inputs.data, benali, widget=ep)
w.wait_until_finished(widget=ep, timeout=300000); cible_1(ep); w.wait_until_finished(widget=ep, timeout=300000)
res = ep._OWExplainPrediction__results
noms = [a.name if not hasattr(a, 'values') or not a.is_discrete else a.name for a in res.transformed_data.domain.attributes]
contrib = dict(zip(noms, res.values[1][0].round(3).tolist()))
pred, base = float(res.predictions[0][1]), float(res.base_value[1])
print(f'Explain Prediction (Mme Benali, classe 1) : prediction {pred:.2f} ; valeur de base {base:.2f}')
for k, v in sorted(contrib.items(), key=lambda t: -abs(t[1])):
    print(f'   {k:12s} {v:+.3f}')
print(f'   verification : {base:.3f} + {sum(contrib.values()):+.3f} = {base + sum(contrib.values()):.3f}')
capture(ep, 'explain_prediction', (900, 700))

json.dump({'feature_importance_auc': imp, 'benali': {'prediction': round(pred, 4), 'base': round(base, 4),
           'contributions': contrib}, 'train': len(train), 'reste': len(reste)},
          open('reports/orange_xai.json', 'w'), indent=2)
print('reports/orange_xai.json ecrit')

# 7. Schema .ows (reglages reels des widgets + liens), puis dessin du canevas
from Orange.canvas import config as oconfig
from orangecanvas.registry import WidgetRegistry
from orangecanvas.scheme import Scheme, SchemeNode, SchemeLink
cfg = oconfig.Config(); reg = WidgetRegistry(); cfg.widget_discovery(reg).run(cfg.widgets_entry_points())
schema = Scheme(title='TP8 - explications sans code (Orange Explain)',
                description='File -> Data Sampler (75 %) -> Random Forest (100 arbres) -> Feature Importance, '
                            'Explain Model, ICE (montant) ; File(benali.csv) -> Explain Prediction ; classe cible 1.')
noeuds = {}
for cle, widget, titre, pos in [
        ('file', f, 'File', (40, 260)), ('ds', ds, 'Data Sampler', (220, 260)),
        ('rf', rf, 'Random Forest', (420, 120)), ('fi', fi, 'Feature Importance', (660, 40)),
        ('em', em, 'Explain Model', (660, 180)), ('ice', ice, 'ICE', (660, 320)),
        ('fb', fb, 'File (benali.csv)', (420, 480)), ('ep', ep, 'Explain Prediction', (660, 460))]:
    d = reg.widget(f'{type(widget).__module__}.{type(widget).__name__}')
    noeuds[cle] = SchemeNode(d, title=titre, position=pos, properties=widget.settingsHandler.pack_data(widget))
    schema.add_node(noeuds[cle])


def lien(a, sortie, b, entree):
    canal = lambda canaux, nom: [c for c in canaux if c.name == nom][0]
    schema.add_link(SchemeLink(noeuds[a], canal(noeuds[a].output_channels(), sortie),
                               noeuds[b], canal(noeuds[b].input_channels(), entree)))


lien('file', 'Data', 'ds', 'Data'); lien('ds', 'Data Sample', 'rf', 'Data')
for cle in ('fi', 'em', 'ice'):
    lien('rf', 'Model', cle, 'Model'); lien('ds', 'Remaining Data', cle, 'Data')
lien('rf', 'Model', 'ep', 'Model'); lien('ds', 'Data Sample', 'ep', 'Background Data'); lien('fb', 'Data', 'ep', 'Data')
with open('workflows/explication-tp8.ows', 'wb') as fh:
    schema.save_to(fh, pretty=True, pickle_fallback=True)
print('workflows/explication-tp8.ows :', os.path.getsize('workflows/explication-tp8.ows'), 'octets,',
      len(schema.nodes), 'widgets,', len(schema.links), 'liens')
from orangecanvas.document.schemeedit import SchemeEditWidget
ed = SchemeEditWidget(); ed.setRegistry(reg); ed.setScheme(schema); ed.resize(1000, 640); ed.show(); w.process_events()
vue = ed.view(); vue.fitInView(vue.scene().itemsBoundingRect().adjusted(-30, -30, 30, 30), 1); w.process_events()
ed.grab().save(os.path.join(CAPT, 'orange_workflow.png')); print('canevas dessine')

# PyQt peut planter en liberant ses objets a la fermeture de l'interpreteur (0xC0000005) :
# les resultats etant ecrits, on termine le processus directement.
sys.stdout.flush(); sys.stderr.flush(); os._exit(0)
