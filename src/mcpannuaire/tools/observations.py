"""Tool: get_observations."""

from typing import Annotated

from fastmcp.dependencies import Depends
from pydantic import Field

from ..dependencies import get_annuaire_service
from ..models import Observation, ObservationsOutput
from ..services.annuaire_service import AnnuaireService
from .catalogue import TableauId

DEFAULT_MAX_ROWS = 500
MAX_ROWS = 5000

LabelFilter = Annotated[
    list[str] | None,
    Field(
        description=(
            "Libelles exacts a garder (insensible a la casse et aux accents), tels que donnes par "
            "describe_table. Omettre pour tout garder."
        ),
    ),
]


async def get_observations(
    tableau: TableauId,
    lignes: LabelFilter = None,
    colonnes: LabelFilter = None,
    periodes: Annotated[
        list[str] | None,
        Field(description="Periodes a garder, ex. ['2023', '2024'] ou ['2023-2024'] pour une annee scolaire."),
    ] = None,
    ligne_groupes: LabelFilter = None,
    colonne_groupes: LabelFilter = None,
    max_rows: Annotated[int, Field(ge=1, le=MAX_ROWS, description="Nombre maximal d'observations.")] = DEFAULT_MAX_ROWS,
    service: AnnuaireService = Depends(get_annuaire_service),
) -> ObservationsOutput:
    """Renvoie les valeurs d'un tableau de l'annuaire, filtrees par ligne, colonne, periode.

    Chaque observation est une cellule du tableau publie : (ligne_groupe, ligne) x (colonne_groupe, colonne)
    x periode -> valeur. Les observations sont dans l'ordre du tableau publie.

    A savoir :
    - Les lignes 'Ensemble', 'Total', 'Enssemble' (sic) sont des totaux : ne les additionne pas aux autres.
    - `valeur` est null quand la source imprime '-', 'ND', 'NS' ou '...' (voir `valeur_publiee`).
    - Lis `note` : elle signale les coquilles corrigees ou les valeurs douteuses de la source.
    - Les libelles sont ceux de la source, fautes comprises : prends-les dans describe_table, ne les devine pas.
    """
    tableau, rows, truncated = await service.get_observations(
        tableau,
        {
            "ligne": lignes,
            "colonne": colonnes,
            "periode": periodes,
            "ligne_groupe": ligne_groupes,
            "colonne_groupe": colonne_groupes,
        },
        max_rows,
    )
    info = await service.table_info(tableau)
    return ObservationsOutput(
        tableau=tableau,
        titre=info["titre"],
        source=info["source"],
        nb_observations=len(rows),
        truncated=truncated,
        observations=[Observation(**r) for r in rows],
    )
