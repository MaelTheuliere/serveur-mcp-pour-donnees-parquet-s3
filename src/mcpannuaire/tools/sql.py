"""Tool: query_sql."""

from typing import Annotated

from fastmcp.dependencies import Depends
from pydantic import Field

from ..dependencies import get_annuaire_service
from ..models import SqlOutput
from ..services.annuaire_service import AnnuaireService

DEFAULT_MAX_ROWS = 200
MAX_ROWS = 5000


async def query_sql(
    sql: Annotated[str, Field(description="Une seule requete SELECT (dialecte DuckDB).", min_length=1)],
    max_rows: Annotated[int, Field(ge=1, le=MAX_ROWS)] = DEFAULT_MAX_ROWS,
    service: AnnuaireService = Depends(get_annuaire_service),
) -> SqlOutput:
    """Execute une requete SQL en lecture seule (DuckDB) sur l'annuaire, pour les calculs que les autres
    outils ne font pas : comparaisons entre tableaux, evolutions, classements, agregats.

    WHEN NOT TO USE
    - Pour lire un tableau : `get_observations` est plus sur (libelles insensibles aux accents).

    Objets disponibles :
    - `annuaire` : une ligne par cellule publiee. Colonnes : chapitre, tableau, titre, page (INT), source,
      ligne_groupe, ligne, colonne_groupe, colonne, periode (VARCHAR : '2023' ou '2023-2024'),
      valeur (DOUBLE, NULL si non disponible), valeur_publiee, unite, note, ordre (INT, ordre du tableau publie).
      Les champs vides valent '' (pas NULL).
    - `tableaux` : une ligne par tableau (tableau, chapitre, titre, page, source, periodes, unites,
      nb_observations, ordre).

    Regles : une seule requete SELECT/WITH, pas d'acces fichier, temps limite. Compare les libelles avec
    strip_accents(lower(col)). Ne somme pas les lignes 'Ensemble'/'Total' avec leurs composantes.

    Exemple -- population par wilaya en 2024 :
        SELECT ligne AS wilaya, valeur FROM annuaire
        WHERE tableau = '1.2' AND periode = '2024' ORDER BY valeur DESC
    """
    columns, rows, truncated = await service.run_sql(sql, max_rows)
    return SqlOutput(columns=columns, rows=rows, nb_rows=len(rows), truncated=truncated)
