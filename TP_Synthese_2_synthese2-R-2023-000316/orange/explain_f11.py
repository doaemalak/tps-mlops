"""F11 : Orange (add-on Explain), explication de la prediction du medicament personnel. Vrais widgets, hors ecran.

Memes variables et meme decoupage que le pipeline (data/prepare, donnees v1). Lance avec l'environnement Orange.
"""
import json, os, sys
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QPA_FONTDIR', r'C:\Windows\Fonts')
import pandas as pd, yaml
from orangewidget.tests.base import WidgetTest


class Atelier(WidgetTest):
    def runTest(self): pass


Atelier.setUpClass(); w = Atelier(); w.setUp()
from AnyQt.QtGui import QFont
from AnyQt.QtWidgets import QApplication
QApplication.setFont(QFont('Segoe UI', 9))
from Orange.data import DiscreteVariable
from Orange.widgets.data.owfile import OWFile
from Orange.widgets.model.owrandomforest import OWRandomForest
from Orange.widgets.utils.domaineditor import Column, Place
from orangecontrib.explain.widgets.owexplainprediction import OWExplainPrediction

P = yaml.safe_load(open('params.yaml', encoding='utf-8')); MAT = P['matricule']
CAS_CSV = 'reports/medicament_personnel.csv'
# la ligne du medicament personnel, sans la cible (ppv 58.1, ph 38.4... valeurs de reports/sorties/F3F4.txt)
brut = pd.read_excel(P['donnees']['fichier_brut'])
sys.path.insert(0, 'src')
from preparation import construire_variables, VARIABLES
t = construire_variables(brut)
t.loc[brut['CODE'] == P['medicament_personnel']['code'], VARIABLES].iloc[[0]].to_csv(CAS_CSV, index=False, lineterminator='\n')

f = w.create_widget(OWFile)
f.add_path(os.path.abspath(P['donnees']['train'])); f.source = f.LOCAL_FILE; f.load_data()
for var in f.domain_editor.model().variables:
    if var[Column.name] == 'non_rembourse':
        var[Column.tpe], var[Column.place], var[Column.values] = DiscreteVariable, Place.class_var, '0, 1'
f.apply_domain_edit()
train = w.get_output(f.Outputs.data, widget=f)
print('File :', len(train), 'lignes |', ', '.join(f'{v.name} ({"categorielle" if v.is_discrete else "numerique"})' for v in train.domain.attributes))
E = P['entrainement']
rf = w.create_widget(OWRandomForest, stored_settings={'learner_name': 'Foret ' + MAT, 'n_estimators': E['n_estimators'],
                                                      'use_max_depth': True, 'max_depth': E['max_depth'], 'use_random_state': True})
w.send_signal(rf.Inputs.data, train, widget=rf)
modele = w.get_output(rf.Outputs.model, widget=rf)
fb = w.create_widget(OWFile)
fb.add_path(os.path.abspath(CAS_CSV)); fb.source = fb.LOCAL_FILE; fb.load_data()
for var in fb.domain_editor.model().variables:      # une seule ligne : Orange devine mal les types (0.0 -> categorie)
    origine = train.domain[var[Column.name]]
    var[Column.tpe], var[Column.place] = type(origine), Place.feature
    if origine.is_discrete:
        var[Column.values] = ', '.join(origine.values)
fb.apply_domain_edit()
cas = w.get_output(fb.Outputs.data, widget=fb)
recu = cas.transform(train.domain)                  # ce que le modele recoit vraiment : on le verifie
print('valeurs recues :', {v.name: (recu[0][v].value if v.is_discrete else round(float(recu[0][v]), 4)) for v in train.domain.attributes})
attendu = t.loc[brut['CODE'] == P['medicament_personnel']['code'], VARIABLES].iloc[0]
for v in train.domain.attributes:
    if not v.is_discrete and abs(float(recu[0][v]) - float(attendu[v.name])) > 1e-6:
        raise SystemExit(f'valeur faussee pour {v.name} : {recu[0][v]} au lieu de {attendu[v.name]}')
ep = w.create_widget(OWExplainPrediction)
w.send_signal(ep.Inputs.model, modele, widget=ep); w.send_signal(ep.Inputs.background_data, train, widget=ep); w.send_signal(ep.Inputs.data, cas, widget=ep)
w.wait_until_finished(widget=ep, timeout=300000)
combo = ep.controls.target_index; combo.setCurrentIndex(1); combo.activated[int].emit(1); w.process_events()
w.wait_until_finished(widget=ep, timeout=300000)
res = ep._OWExplainPrediction__results
noms = [a.name for a in res.transformed_data.domain.attributes]
contrib = dict(zip(noms, res.values[1][0].round(4).tolist()))
pred, base = float(res.predictions[0][1]), float(res.base_value[1])
print(f'Explain Prediction (classe 1) : prediction {pred:.4f} | valeur de base {base:.4f}')
for k, v in sorted(contrib.items(), key=lambda x: -abs(x[1])):
    print(f'   {k:14s} {v:+.4f}')
print(f'   verification : {base:.4f} {sum(contrib.values()):+.4f} = {base + sum(contrib.values()):.4f}')
ep.resize(900, 760); ep.show(); w.process_events(); ep.grab().save('captures/orange_explain_prediction.png')
json.dump({'prediction': round(pred, 4), 'base': round(base, 4), 'contributions': contrib}, open('reports/orange_f11.json', 'w', newline='\n'), indent=2)

from Orange.canvas import config as oconfig
from orangecanvas.registry import WidgetRegistry
from orangecanvas.scheme import Scheme, SchemeNode, SchemeLink, SchemeTextAnnotation
cfg = oconfig.Config(); reg = WidgetRegistry(); cfg.widget_discovery(reg).run(cfg.widgets_entry_points())
schema = Scheme(title=f'TP synthese 2 - {MAT} - explication', description='Foret + Explain Prediction, medicament personnel.')
n = {}
for cle, wg, titre, pos in [('f', f, 'File (train.csv)', (40, 160)), ('rf', rf, 'Foret ' + MAT, (260, 60)),
                            ('fb', fb, 'File (medicament personnel)', (260, 300)), ('ep', ep, 'Explain Prediction', (520, 160))]:
    d = reg.widget(f'{type(wg).__module__}.{type(wg).__name__}')
    n[cle] = SchemeNode(d, title=titre, position=pos, properties=wg.settingsHandler.pack_data(wg)); schema.add_node(n[cle])
canal = lambda cs, nom: [c for c in cs if c.name == nom][0]
for a, s, b, e in [('f', 'Data', 'rf', 'Data'), ('rf', 'Model', 'ep', 'Model'), ('f', 'Data', 'ep', 'Background Data'), ('fb', 'Data', 'ep', 'Data')]:
    schema.add_link(SchemeLink(n[a], canal(n[a].output_channels(), s), n[b], canal(n[b].input_channels(), e)))
schema.add_annotation(SchemeTextAnnotation((40.0, 20.0, 300.0, 50.0), f'Matricule {MAT} - G = {P["graine"]}'))
ows = f'orange/explication-{MAT}.ows'
with open(ows, 'wb') as fh:
    schema.save_to(fh, pretty=True, pickle_fallback=True)
from orangecanvas.document.schemeedit import SchemeEditWidget
ed = SchemeEditWidget(); ed.setRegistry(reg); ed.setScheme(schema); ed.resize(900, 460); ed.show(); w.process_events()
vue = ed.view(); vue.fitInView(vue.scene().itemsBoundingRect().adjusted(-30, -30, 30, 30), 1); w.process_events()
ed.grab().save('captures/orange_explain_workflow.png'); print(ows, 'ecrit, canevas dessine')
sys.stdout.flush(); sys.stderr.flush(); os._exit(0)
