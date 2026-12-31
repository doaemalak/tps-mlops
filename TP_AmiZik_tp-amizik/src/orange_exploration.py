"""Explorations et modèle Orange (phases B et E), avec les vrais widgets, enregistrés en .ows.

À lancer avec l'environnement Orange (TP 5), pas celui du projet :
    ~/orange-env/Scripts/python src/orange_exploration.py
Entrées : data/prepared/orange_*.csv (produits par src/export_orange.py)
Sorties : captures/orange_*.png, workflows/*.ows, rapports/orange.json
"""
import json
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
from orangewidget.tests.base import WidgetTest  # noqa: E402


class Atelier(WidgetTest):
    def runTest(self):
        pass


Atelier.setUpClass()
w = Atelier()
w.setUp()
from AnyQt.QtGui import QFont  # noqa: E402
from AnyQt.QtWidgets import QApplication  # noqa: E402

QApplication.setFont(QFont("Segoe UI", 9))
from Orange.data import DiscreteVariable, Table  # noqa: E402
from Orange.widgets.data.owfile import OWFile  # noqa: E402
from Orange.widgets.evaluate.owtestandscore import OWTestAndScore  # noqa: E402
from Orange.widgets.model.owlogisticregression import OWLogisticRegression  # noqa: E402
from Orange.widgets.model.owrandomforest import OWRandomForest  # noqa: E402
from Orange.widgets.model.owtree import OWTreeLearner  # noqa: E402
from Orange.widgets.utils.domaineditor import Column, Place  # noqa: E402
from Orange.widgets.visualize.owbarplot import OWBarPlot  # noqa: E402
from Orange.widgets.visualize.owdistributions import OWDistributions  # noqa: E402


def fichier(chemin, cible=None):
    f = w.create_widget(OWFile)
    f.add_path(os.path.abspath(chemin))
    f.source = f.LOCAL_FILE
    f.load_data()
    if cible:
        for v in f.domain_editor.model().variables:
            if v[Column.name] == cible:
                v[Column.tpe], v[Column.place], v[Column.values] = DiscreteVariable, Place.class_var, "0, 1"
        f.apply_domain_edit()
    return f, w.get_output(f.Outputs.data, widget=f)


def image(widget, nom, taille=(980, 560)):
    widget.resize(*taille)
    widget.show()
    w.process_events()
    widget.grab().save(f"captures/{nom}.png")


noeuds, liens = {}, []


def distribution(donnees, variable, nom, partage=None, largeur=None):
    o = w.create_widget(OWDistributions)
    w.send_signal(o.Inputs.data, donnees, widget=o)
    o.var = donnees.domain[variable]
    o._on_var_changed() if hasattr(o, "_on_var_changed") else None
    if partage:
        o.cvar = donnees.domain[partage]
        o.stacked_columns = True
        o.show_probs = False
        o._on_cvar_changed()
    if largeur is not None:                # position du curseur « Bin width »
        o.number_of_bins = largeur
        o._on_bins_changed()
    o.replot()
    w.process_events()
    image(o, nom)
    return o


def barres(donnees, valeur, etiquette, nom):
    o = w.create_widget(OWBarPlot)
    w.send_signal(o.Inputs.data, donnees, widget=o)
    o.selected_var = donnees.domain[valeur]
    o.annot_var = donnees.domain[etiquette]
    o.setup_plot()
    w.process_events()
    image(o, nom)
    return o


f1, lectures = fichier("data/prepared/orange_lectures.csv")
f2, sources = fichier("data/prepared/orange_sources.csv")
f3, amis = fichier("data/prepared/orange_amis.csv")
print(lectures.domain, sources.domain, amis.domain, sep="\n")
v1 = distribution(lectures, "genre", "orange_genres")
v2 = distribution(lectures, "source", "orange_sources", "aime")
v3 = distribution(lectures, "mois", "orange_mois")
v4 = barres(sources, "part_aime", "source", "orange_aime_par_source")
v5 = barres(sources, "taux_completion", "source", "orange_completion_par_source")
v6 = distribution(amis, "nb_amis", "orange_amis", largeur=1)

# modèle visuel d'ouverture des partages : apprentissage avant juin, test sur juin
fa, app = fichier("data/prepared/orange_partages_avant.csv", "ouvert")
ft, te = fichier("data/prepared/orange_partages_test.csv", "ouvert")
te = Table.from_table(app.domain, te)
modeles = [w.create_widget(OWLogisticRegression), w.create_widget(OWTreeLearner),
           w.create_widget(OWRandomForest, stored_settings={"n_estimators": 100, "use_random_state": True})]
ts = w.create_widget(OWTestAndScore)
ts.resampling = OWTestAndScore.TestOnTest
w.send_signal(ts.Inputs.train_data, app, widget=ts)
w.send_signal(ts.Inputs.test_data, te, widget=ts)
for n, m in enumerate(modeles):
    w.send_signal(ts.Inputs.learner, w.get_output(m.Outputs.learner, widget=m), n, widget=ts)
w.wait_until_finished(widget=ts, timeout=60000)
ts.class_selection = "1"
ts._on_target_class_changed()
image(ts, "orange_test_and_score", (900, 480))
r = w.get_output(ts.Outputs.evaluations_results, widget=ts)
from Orange.evaluation import AUC, F1  # noqa: E402

res = {nom: {"f1_ouvert": round(float(a), 5), "auc": round(float(b), 5)}
       for nom, a, b in zip(["logistic_regression", "tree", "random_forest"], F1(r, target=1, average="binary"), AUC(r))}
with open("rapports/orange.json", "w", encoding="utf-8", newline="\n") as fh:
    json.dump(res, fh, indent=2)
    fh.write("\n")
print(res)

# schéma .ows, ouvrable dans Orange (File > Open)
from Orange.canvas import config as oconfig  # noqa: E402
from orangecanvas.document.schemeedit import SchemeEditWidget  # noqa: E402
from orangecanvas.registry import WidgetRegistry  # noqa: E402
from orangecanvas.scheme import Scheme, SchemeLink, SchemeNode  # noqa: E402

reg = WidgetRegistry()
cfg = oconfig.Config()
cfg.widget_discovery(reg).run(cfg.widgets_entry_points())
schema = Scheme(title="AmiZik - ouverture des partages")
n = {}
for cle, widget, titre, pos in [("app", fa, "Partages avant le mois de test", (60, 100)), ("test", ft, "Partages du mois de test", (60, 420)),
                                ("lr", modeles[0], "Logistic Regression", (320, 160)), ("tree", modeles[1], "Tree", (320, 280)),
                                ("rf", modeles[2], "Random Forest", (320, 400)), ("ts", ts, "Test and Score", (580, 260))]:
    d = reg.widget(f"{type(widget).__module__}.{type(widget).__name__}")
    n[cle] = SchemeNode(d, title=titre, position=pos, properties=widget.settingsHandler.pack_data(widget))
    schema.add_node(n[cle])


def lien(a, sortie, b, entree):
    s = next(c for c in n[a].output_channels() if c.name == sortie)
    e = next(c for c in n[b].input_channels() if c.name == entree)
    schema.add_link(SchemeLink(n[a], s, n[b], e))


lien("app", "Data", "ts", "Data")
lien("test", "Data", "ts", "Test Data")
for cle in ("lr", "tree", "rf"):
    lien(cle, "Learner", "ts", "Learner")
with open("workflows/partages.ows", "wb") as fh:
    schema.save_to(fh, pretty=True, pickle_fallback=True)
# second schéma : les explorations de la phase B
partages, schema, n = schema, Scheme(title="AmiZik - exploration des lectures"), {}
for cle, widget, titre, pos in [("lec", f1, "Lectures", (60, 160)), ("src", f2, "Par source", (60, 440)), ("ami", f3, "Amis par utilisateur", (60, 640)),
                                ("v1", v1, "Genres", (340, 60)), ("v2", v2, "Sources et J'aime", (340, 160)), ("v3", v3, "Lectures par mois", (340, 260)),
                                ("v4", v4, "J'aime par source", (340, 390)), ("v5", v5, "Complétion par source", (340, 500)), ("v6", v6, "Nombre d'amis", (340, 640))]:
    d = reg.widget(f"{type(widget).__module__}.{type(widget).__name__}")
    n[cle] = SchemeNode(d, title=titre, position=pos, properties=widget.settingsHandler.pack_data(widget))
    schema.add_node(n[cle])
for a, b in [("lec", "v1"), ("lec", "v2"), ("lec", "v3"), ("src", "v4"), ("src", "v5"), ("ami", "v6")]:
    lien(a, "Data", b, "Data")
with open("workflows/exploration.ows", "wb") as fh:
    schema.save_to(fh, pretty=True, pickle_fallback=True)
schema = partages
ed = SchemeEditWidget()
ed.setRegistry(reg)
ed.setScheme(schema)
ed.resize(900, 560)
ed.show()
w.process_events()
vue = ed.view()
vue.fitInView(vue.scene().itemsBoundingRect().adjusted(-30, -30, 30, 30), 1)
w.process_events()
ed.grab().save("captures/orange_workflow.png")
sys.stdout.flush()
os._exit(0)      # PyQt peut planter en libérant ses objets : tout est déjà écrit
