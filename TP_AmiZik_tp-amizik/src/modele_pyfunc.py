"""Emballage MLflow (pyfunc) des deux modèles : ils embarquent leurs tables et leurs poids."""
import joblib
import mlflow.pyfunc
import pandas as pd


class RecoPyfunc(mlflow.pyfunc.PythonModel):
    """Entrée : utilisateur_id, k. Sortie : une ligne par contenu proposé (rang, score, raison)."""

    def load_context(self, context):
        self.modele = joblib.load(context.artifacts["recommandeur"])

    def predict(self, context, model_input: pd.DataFrame, params=None) -> pd.DataFrame:
        lignes = []
        for r in model_input.itertuples():
            for rang, x in enumerate(self.modele.recommander(r.utilisateur_id, int(r.k)), 1):
                lignes.append({"utilisateur_id": r.utilisateur_id, "rang": rang, **x})
        return pd.DataFrame(lignes, columns=["utilisateur_id", "rang", "contenu_id", "score", "signal", "raison"])


class PartagePyfunc(mlflow.pyfunc.PythonModel):
    """Entrée : utilisateur_id, contenu_id, k, horodatage. Sortie : amis classés par probabilité d'ouverture."""

    def load_context(self, context):
        self.modele = joblib.load(context.artifacts["partage"])

    def predict(self, context, model_input: pd.DataFrame, params=None) -> pd.DataFrame:
        lignes = []
        for r in model_input.itertuples():
            for x in self.modele.suggerer(r.utilisateur_id, r.contenu_id, int(r.k), pd.Timestamp(r.horodatage)):
                lignes.append({"utilisateur_id": r.utilisateur_id, "contenu_id": r.contenu_id, **x})
        return pd.DataFrame(lignes, columns=["utilisateur_id", "contenu_id", "ami_id", "probabilite", "ouvrirait"])
