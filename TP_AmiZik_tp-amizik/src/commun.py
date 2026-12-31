"""Chemins, paramètres et lecture des tables, partagés par toutes les étapes."""
import json
import os
from pathlib import Path

import pandas as pd
import yaml

RACINE = Path(os.getenv("AMIZIK_RACINE", Path(__file__).resolve().parents[1]))
BRUT = RACINE / "data" / "raw"
PREPARE = RACINE / "data" / "prepared"
PROPRE = PREPARE / "propre"
RAPPORTS = RACINE / "rapports"
TABLES = ["utilisateurs", "amities", "createurs", "contenus", "interactions", "partages"]
DATES = {"utilisateurs": ["date_inscription"], "amities": ["date_creation"], "contenus": ["date_ajout"],
         "interactions": ["horodatage"], "partages": ["horodatage"], "createurs": []}


def lire_params() -> dict:
    return yaml.safe_load((RACINE / "params.yaml").read_text(encoding="utf-8"))


def lire_tables(dossier: Path = PROPRE) -> dict[str, pd.DataFrame]:
    return {t: pd.read_csv(Path(dossier) / f"{t}.csv", parse_dates=DATES[t]) for t in TABLES}


def debut(mois: str) -> pd.Timestamp:
    return pd.Timestamp(f"{mois}-01")


def decaler(mois: str, n: int) -> str:
    return str(pd.Period(mois, "M") + n)


def avant(tables: dict, limite: pd.Timestamp) -> dict:
    """La base telle qu'elle était juste avant `limite` : seule porte d'accès au passé."""
    return {"utilisateurs": tables["utilisateurs"][tables["utilisateurs"].date_inscription < limite],
            "amities": tables["amities"][tables["amities"].date_creation < limite],
            "createurs": tables["createurs"],
            "contenus": tables["contenus"][tables["contenus"].date_ajout < limite],
            "interactions": tables["interactions"][tables["interactions"].horodatage < limite],
            "partages": tables["partages"][tables["partages"].horodatage < limite]}


def ecrire_json(chemin: Path, contenu) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(contenu, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
