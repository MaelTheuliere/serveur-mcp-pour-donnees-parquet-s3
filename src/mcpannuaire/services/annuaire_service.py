"""All reads of the annuaire, over an in-memory DuckDB database.

The parquet file is copied once into a DuckDB table at startup. After that the database is locked
down -- no file system, no extension loading, configuration frozen -- so the free SQL tool can only
ever read the two objects created here.
"""

import difflib
import logging
import re
import threading
import unicodedata
from datetime import UTC, datetime
from typing import Any

import anyio
import duckdb
import pyarrow as pa

from ..errors import AppToolError, ErrorCode

logger = logging.getLogger(__name__)

TABLE_NAME = "annuaire"
CATALOGUE_VIEW = "tableaux"

# The columns a caller sees for one observation, in this order.
OBSERVATION_COLUMNS = (
    "ligne_groupe",
    "ligne",
    "colonne_groupe",
    "colonne",
    "periode",
    "valeur",
    "valeur_publiee",
    "unite",
    "note",
)

# Accent- and case-insensitive comparison, the same in SQL and in Python.
_NORMALIZE_SQL = "strip_accents(lower(trim({col})))"


def normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.strip().lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def natural_key(tableau: str) -> tuple:
    """'2.10' sorts after '2.9', and '2.13A' right after '2.13'."""
    return tuple(int(p) if p.isdigit() else p for p in re.split(r"(\d+)", tableau))


class AnnuaireService:
    def __init__(
        self,
        table: pa.Table,
        source_uri: str,
        threads: int,
        memory_limit: str,
        query_timeout_seconds: float,
    ) -> None:
        self.source_uri = source_uri
        self.loaded_at = datetime.now(UTC)
        self._timeout = query_timeout_seconds
        self._conn = duckdb.connect(":memory:", config={"threads": threads, "memory_limit": memory_limit})

        # `ordre` keeps the row order of the file, which is the order of the published table.
        table = table.append_column("ordre", pa.array(range(table.num_rows), type=pa.int32()))
        self._conn.register("_source", table)
        self._conn.execute(f"CREATE TABLE {TABLE_NAME} AS SELECT * FROM _source")
        self._conn.unregister("_source")
        self._conn.execute(
            f"""
            CREATE VIEW {CATALOGUE_VIEW} AS
            SELECT tableau,
                   any_value(chapitre) AS chapitre,
                   any_value(titre) AS titre,
                   min(page) AS page,
                   string_agg(DISTINCT source, ' ; ') AS source,
                   list_sort(list_distinct(list(periode))) AS periodes,
                   coalesce(list_sort(list_distinct(list(unite) FILTER (WHERE unite <> ''))), []::VARCHAR[]) AS unites,
                   count(*) AS nb_observations,
                   min(ordre) AS ordre
            FROM {TABLE_NAME}
            GROUP BY tableau
            """
        )
        self._conn.execute("SET enable_external_access = false")
        self._conn.execute("SET lock_configuration = true")

        self.nb_rows = table.num_rows
        self._tableaux: list[str] = sorted(
            (r[0] for r in self._conn.execute(f"SELECT tableau FROM {CATALOGUE_VIEW}").fetchall()),
            key=natural_key,
        )
        logger.info("Annuaire loaded: %d observations in %d tables", self.nb_rows, len(self._tableaux))

    def close(self) -> None:
        self._conn.close()

    # ------------------------------------------------------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------------------------------------------------------

    def _execute(self, sql: str, params: list[Any] | None, max_rows: int | None) -> tuple[list[str], list[tuple], bool]:
        """Run one statement on its own cursor, interrupted after the timeout. Returns columns, rows, truncated."""
        cursor = self._conn.cursor()
        timer = threading.Timer(self._timeout, cursor.interrupt)
        timer.start()
        try:
            cursor.execute(sql, params or [])
            columns = [d[0] for d in cursor.description or []]
            if max_rows is None:
                rows = cursor.fetchall()
                return columns, rows, False
            rows = cursor.fetchmany(max_rows + 1)
            return columns, rows[:max_rows], len(rows) > max_rows
        except duckdb.InterruptException:
            raise AppToolError(
                ErrorCode.TIMEOUT,
                f"La requete a depasse {self._timeout:g} s et a ete interrompue. Simplifie-la ou filtre davantage.",
            )
        finally:
            timer.cancel()
            cursor.close()

    async def _run(self, sql: str, params: list[Any] | None = None, max_rows: int | None = None):
        return await anyio.to_thread.run_sync(self._execute, sql, params, max_rows)

    @staticmethod
    def _as_dicts(columns: list[str], rows: list[tuple]) -> list[dict[str, Any]]:
        return [dict(zip(columns, row, strict=True)) for row in rows]

    # ------------------------------------------------------------------------------------------------------------------
    # Catalogue
    # ------------------------------------------------------------------------------------------------------------------

    def resolve_tableau(self, tableau: str) -> str:
        """Return the canonical table number, or raise NOT_FOUND with the closest numbers."""
        wanted = tableau.strip().lower().removeprefix("tableau").strip()
        for candidate in self._tableaux:
            if candidate.lower() == wanted:
                return candidate
        close = difflib.get_close_matches(wanted, self._tableaux, n=5, cutoff=0.5)
        hint = f" Numeros proches : {', '.join(close)}." if close else ""
        raise AppToolError(
            ErrorCode.NOT_FOUND,
            f"Le tableau '{tableau}' n'existe pas.{hint} Appelle `list_tables` pour voir les numeros valides.",
        )

    async def list_chapitres(self) -> list[dict[str, Any]]:
        columns, rows, _ = await self._run(
            f"""
            SELECT chapitre, count(*) AS nb_tableaux, sum(nb_observations) AS nb_observations
            FROM {CATALOGUE_VIEW} GROUP BY chapitre ORDER BY min(ordre)
            """
        )
        return self._as_dicts(columns, rows)

    async def list_tables(self, chapitre: str | None, mots_cles: str | None) -> list[dict[str, Any]]:
        conditions, params = [], []
        if chapitre:
            conditions.append(f"{_NORMALIZE_SQL.format(col='chapitre')} LIKE ?")
            params.append(f"%{normalize(chapitre)}%")
        for word in normalize(mots_cles or "").split():
            conditions.append(f"{_NORMALIZE_SQL.format(col='titre')} LIKE ?")
            params.append(f"%{word}%")
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        columns, rows, _ = await self._run(
            f"SELECT * EXCLUDE (ordre) FROM {CATALOGUE_VIEW} {where}",
            params,
        )
        return sorted(self._as_dicts(columns, rows), key=lambda r: natural_key(r["tableau"]))

    async def table_info(self, tableau: str) -> dict[str, Any]:
        """The catalogue entry of one table."""
        tableau = self.resolve_tableau(tableau)
        columns, rows, _ = await self._run(
            f"SELECT * EXCLUDE (ordre) FROM {CATALOGUE_VIEW} WHERE tableau = ?",
            [tableau],
        )
        return self._as_dicts(columns, rows)[0]

    async def describe_table(self, tableau: str) -> dict[str, Any]:
        description = await self.table_info(tableau)
        tableau = description["tableau"]

        # Each dimension lists its modalities in the order they appear in the published table.
        for dimension in ("ligne_groupe", "ligne", "colonne_groupe", "colonne"):
            _, values, _ = await self._run(
                f"""
                SELECT {dimension} FROM {TABLE_NAME}
                WHERE tableau = ? AND {dimension} <> ''
                GROUP BY {dimension} ORDER BY min(ordre)
                """,
                [tableau],
            )
            description[dimension + "s"] = [v[0] for v in values]
        _, notes, _ = await self._run(
            f"SELECT DISTINCT note FROM {TABLE_NAME} WHERE tableau = ? AND note <> ''",
            [tableau],
        )
        description["notes"] = [n[0] for n in notes]
        return description

    # ------------------------------------------------------------------------------------------------------------------
    # Observations
    # ------------------------------------------------------------------------------------------------------------------

    async def get_observations(
        self,
        tableau: str,
        filters: dict[str, list[str] | None],
        max_rows: int,
    ) -> tuple[str, list[dict[str, Any]], bool]:
        tableau = self.resolve_tableau(tableau)
        conditions, params = ["tableau = ?"], [tableau]
        for column, values in filters.items():
            if values:
                conditions.append(f"list_contains(?, {_NORMALIZE_SQL.format(col=column)})")
                params.append([normalize(v) for v in values])
        columns, rows, truncated = await self._run(
            f"""
            SELECT {", ".join(OBSERVATION_COLUMNS)} FROM {TABLE_NAME}
            WHERE {" AND ".join(conditions)}
            ORDER BY ordre
            """,
            params,
            max_rows,
        )
        return tableau, self._as_dicts(columns, rows), truncated

    async def search(self, query: str, chapitre: str | None, max_tables: int) -> list[dict[str, Any]]:
        """Tables whose title or labels contain every word of the query, with the labels that matched."""
        words = normalize(query).split()
        if not words:
            raise AppToolError(ErrorCode.INVALID_INPUT, "La recherche est vide. Donne au moins un mot.")

        haystack = " || ' ' || ".join(
            _NORMALIZE_SQL.format(col=c) for c in ("titre", "ligne_groupe", "ligne", "colonne_groupe", "colonne")
        )
        conditions = [f"({haystack}) LIKE ?" for _ in words]
        params: list[Any] = [f"%{w}%" for w in words]
        if chapitre:
            conditions.append(f"{_NORMALIZE_SQL.format(col='chapitre')} LIKE ?")
            params.append(f"%{normalize(chapitre)}%")

        # A label "matched" when it holds at least one query word: that is what tells the caller which
        # modality to filter on in get_observations.
        label_match = " OR ".join(["{col_norm} LIKE ?"] * len(words))

        def matched(col: str) -> str:
            return (
                f"coalesce(list_sort(list_distinct(list({col}) FILTER (WHERE {col} <> '' AND ("
                + label_match.format(col_norm=_NORMALIZE_SQL.format(col=col))
                + ")))), []::VARCHAR[])"
            )

        label_params = [f"%{w}%" for w in words]
        columns, rows, _ = await self._run(
            f"""
            SELECT tableau, any_value(chapitre) AS chapitre, any_value(titre) AS titre,
                   count(*) AS nb_observations,
                   {matched("ligne")} AS lignes,
                   {matched("colonne")} AS colonnes,
                   {matched("ligne_groupe")} AS ligne_groupes,
                   {matched("colonne_groupe")} AS colonne_groupes
            FROM {TABLE_NAME}
            WHERE {" AND ".join(conditions)}
            GROUP BY tableau
            """,
            label_params * 4 + params,
        )
        results = sorted(self._as_dicts(columns, rows), key=lambda r: natural_key(r["tableau"]))
        return results[:max_tables]

    # ------------------------------------------------------------------------------------------------------------------
    # Free SQL
    # ------------------------------------------------------------------------------------------------------------------

    async def run_sql(self, sql: str, max_rows: int) -> tuple[list[str], list[list[Any]], bool]:
        try:
            statements = duckdb.extract_statements(sql)
        except duckdb.Error as exc:
            raise AppToolError(ErrorCode.INVALID_QUERY, f"Requete SQL invalide : {exc}")
        if len(statements) != 1:
            raise AppToolError(ErrorCode.INVALID_QUERY, "Envoie exactement une requete SQL.")
        if statements[0].type != duckdb.StatementType.SELECT:
            raise AppToolError(
                ErrorCode.INVALID_QUERY, "Seules les requetes SELECT (ou WITH ... SELECT) sont permises."
            )
        try:
            columns, rows, truncated = await self._run(statements[0].query, None, max_rows)
        except AppToolError:
            raise
        except duckdb.Error as exc:
            raise AppToolError(ErrorCode.INVALID_QUERY, f"{type(exc).__name__}: {exc}")
        return columns, [list(r) for r in rows], truncated
