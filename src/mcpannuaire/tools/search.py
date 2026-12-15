"""Tool: search_annuaire."""

from typing import Annotated

from fastmcp.dependencies import Depends
from pydantic import Field

from ..dependencies import get_annuaire_service
from ..models import SearchHit, SearchOutput
from ..services.annuaire_service import AnnuaireService


async def search_annuaire(
    recherche: Annotated[
        str,
        Field(
            description="Mots en francais, tous requis, sans accents ni casse : ex. 'Nouakchott scolarisation'.",
            min_length=1,
        ),
    ],
    chapitre: Annotated[str | None, Field(description="Limite la recherche a un chapitre (sous-chaine).")] = None,
    max_tableaux: Annotated[int, Field(ge=1, le=100)] = 20,
    service: AnnuaireService = Depends(get_annuaire_service),
) -> SearchOutput:
    """Recherche plein texte dans les titres ET les libelles de lignes/colonnes de tous les tableaux.

    Renvoie les tableaux ou tous les mots apparaissent, avec les libelles qui ont correspondu : ce sont les
    valeurs a passer en filtre a `get_observations`.

    WHEN TO USE
    - Trouver ou figure une wilaya, une categorie (ex. 'filles', 'rural'), un indicateur (ex. 'mortalite').

    Astuce : si rien ne sort, retire un mot ou essaie un synonyme / une graphie de la source
    (ex. 'Lnchiri' pour Inchiri). Un resultat vide n'est pas une erreur.
    """
    hits = await service.search(recherche, chapitre, max_tableaux)
    return SearchOutput(nb_tableaux=len(hits), resultats=[SearchHit(**h) for h in hits])
