"""A small synthetic annuaire, written to parquet, served by an in-process MCP server."""

from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastmcp import Client

from mcpannuaire.server import create_app
from mcpannuaire.settings import Settings


def _row(tableau, titre, chapitre, ligne, colonne, periode, valeur, publiee=None, unite="", note="", lg=""):
    return {
        "chapitre": chapitre,
        "tableau": tableau,
        "titre": titre,
        "page": 10,
        "source": "RGPH 2023",
        "ligne_groupe": lg,
        "ligne": ligne,
        "colonne_groupe": "",
        "colonne": colonne,
        "periode": periode,
        "valeur": valeur,
        "valeur_publiee": publiee if publiee is not None else ("-" if valeur is None else str(valeur)),
        "unite": unite,
        "note": note,
    }


ROWS = [
    _row("1.2", "Population par Wilaya", "Démographie", "Trarza", "", "2023", 300.0),
    _row("1.2", "Population par Wilaya", "Démographie", "Trarza", "", "2024", 310.0),
    _row("1.2", "Population par Wilaya", "Démographie", "Nouakchott-Sud", "", "2024", 500.0),
    _row("1.2", "Population par Wilaya", "Démographie", "Enssemble", "", "2024", 810.0),
    _row("1.4", "Mortalité dans l'enfance (‰)", "Démographie", "Infantile", "Filles", "2000", 66.0, unite="‰"),
    _row("1.4", "Mortalité dans l'enfance (‰)", "Démographie", "Infantile", "Garçons", "2000", 82.0, unite="‰"),
    _row("2.9", "Taux de scolarisation par Wilaya", "Éducation", "Trarza", "Filles", "2023-2024", 90.0, unite="%"),
    _row("2.10", "Taux d'achèvement", "Éducation", "Nouakchott-Sud", "Filles", "2023", None, note="Source douteuse"),
    _row("2.13A", "Taux de réussite aux examens", "Éducation", "BAC", "Ensemble", "2024", 12.5, unite="%"),
]


@pytest.fixture(scope="session")
def parquet_path(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("data") / "annuaire.parquet"
    pq.write_table(pa.Table.from_pylist(ROWS), path)
    return path


@pytest.fixture
def settings(parquet_path) -> Settings:
    return Settings(data_uri=str(parquet_path), _env_file=None, query_timeout_seconds=2.0)


@pytest.fixture
def client(settings) -> Client:
    mcp, _ = create_app(settings)
    return Client(mcp)
