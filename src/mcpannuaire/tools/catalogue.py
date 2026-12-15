"""Tools: list_tables, describe_table."""

from typing import Annotated

from fastmcp.dependencies import Depends
from pydantic import Field

from ..dependencies import get_annuaire_service
from ..models import Chapitre, ListTablesOutput, TableDescription, TableSummary
from ..services.annuaire_service import AnnuaireService

TableauId = Annotated[
    str,
    Field(description="Numero du tableau tel que renvoye par list_tables ou search_annuaire (ex. '1.2', '2.13A')."),
]


async def list_tables(
    chapitre: Annotated[
        str | None,
        Field(description="Filtre sur le chapitre (sous-chaine, sans accents ni casse), ex. 'Education', 'Sante'."),
    ] = None,
    mots_cles: Annotated[
        str | None,
        Field(description="Mots qui doivent tous apparaitre dans le titre, ex. 'scolarisation wilaya'."),
    ] = None,
    service: AnnuaireService = Depends(get_annuaire_service),
) -> ListTablesOutput:
    """Liste les tableaux de l'Annuaire sociodemographique 2025 (publie par l'ANSADE, Mauritanie) : numero,
    chapitre, titre, source, periodes et unites.

    WHEN TO USE
    - Premier appel pour decouvrir ce que contient l'annuaire, ou les tableaux d'un chapitre.

    WHEN NOT TO USE
    - Tu cherches une modalite precise (une wilaya, un indicateur nomme dans une ligne) : `search_annuaire`
      cherche aussi dans les libelles de lignes et de colonnes, pas seulement dans les titres.
    """
    tables = await service.list_tables(chapitre, mots_cles)
    return ListTablesOutput(
        chapitres=[Chapitre(**c) for c in await service.list_chapitres()],
        nb_tableaux=len(tables),
        tableaux=[TableSummary(**t) for t in tables],
    )


async def describe_table(
    tableau: TableauId,
    service: AnnuaireService = Depends(get_annuaire_service),
) -> TableDescription:
    """Decrit la structure d'un tableau : ses modalites en ligne et en colonne (dans l'ordre publie),
    leurs regroupements, les periodes, les unites et les notes de qualite.

    Appelle-le avant `get_observations` pour connaitre les libelles exacts a passer en filtre.
    """
    return TableDescription(**await service.describe_table(tableau))
