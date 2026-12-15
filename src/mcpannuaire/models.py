"""Pydantic output schemas of the tools."""

from typing import Any

from pydantic import BaseModel, Field


class Chapitre(BaseModel):
    chapitre: str
    nb_tableaux: int
    nb_observations: int


class TableSummary(BaseModel):
    tableau: str = Field(description="Numero du tableau, identifiant a passer aux autres outils (ex. '2.13A').")
    chapitre: str
    titre: str
    page: int | None = Field(description="Page de l'annuaire publie.")
    source: str
    periodes: list[str]
    unites: list[str] = Field(description="Unites explicites (%, ‰...). Vide : effectifs ou unite non precisee.")
    nb_observations: int


class ListTablesOutput(BaseModel):
    chapitres: list[Chapitre]
    nb_tableaux: int
    tableaux: list[TableSummary]


class TableDescription(TableSummary):
    ligne_groupes: list[str] = Field(description="Regroupements de lignes (ex. 'Population urbaine').")
    lignes: list[str] = Field(description="Modalites en ligne, dans l'ordre du tableau publie.")
    colonne_groupes: list[str]
    colonnes: list[str] = Field(description="Modalites en colonne (souvent sexe ou milieu), dans l'ordre publie.")
    notes: list[str] = Field(description="Avertissements sur la qualite de certaines valeurs.")


class Observation(BaseModel):
    ligne_groupe: str
    ligne: str
    colonne_groupe: str
    colonne: str
    periode: str
    valeur: float | None = Field(description="Valeur numerique ; null si non disponible (voir valeur_publiee).")
    valeur_publiee: str = Field(description="Valeur telle qu'imprimee : '-', 'ND', 'NS', '...' quand valeur est null.")
    unite: str
    note: str


class ObservationsOutput(BaseModel):
    tableau: str
    titre: str
    source: str
    nb_observations: int
    truncated: bool = Field(description="True si max_rows a coupe le resultat : ajoute des filtres.")
    observations: list[Observation]


class SearchHit(BaseModel):
    tableau: str
    chapitre: str
    titre: str
    nb_observations: int = Field(description="Observations du tableau qui contiennent tous les mots.")
    lignes: list[str] = Field(description="Libelles de ligne contenant un des mots : valeurs a passer en filtre.")
    colonnes: list[str]
    ligne_groupes: list[str]
    colonne_groupes: list[str]


class SearchOutput(BaseModel):
    nb_tableaux: int
    resultats: list[SearchHit]


class SqlOutput(BaseModel):
    columns: list[str]
    rows: list[list[Any]]
    nb_rows: int
    truncated: bool = Field(description="True si max_rows a coupe le resultat.")
