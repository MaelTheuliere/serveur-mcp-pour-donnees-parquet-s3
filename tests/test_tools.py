"""End-to-end tests of every tool through an in-process MCP client."""

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError


async def call(client: Client, name: str, args: dict | None = None) -> dict:
    async with client:
        result = await client.call_tool(name, args or {})
    return result.structured_content


async def test_tools_registered(client: Client):
    async with client:
        names = {t.name for t in await client.list_tools()}
    assert names == {"list_tables", "describe_table", "search_annuaire", "get_observations", "query_sql"}


async def test_sql_tool_can_be_disabled(settings):
    from mcpannuaire.server import create_app

    mcp, _ = create_app(settings.model_copy(update={"enable_sql_tool": False}))
    async with Client(mcp) as c:
        names = {t.name for t in await c.list_tools()}
    assert "query_sql" not in names


async def test_list_tables_natural_order_and_chapters(client):
    out = await call(client, "list_tables")
    assert [t["tableau"] for t in out["tableaux"]] == ["1.2", "1.4", "2.9", "2.10", "2.13A"]
    assert [c["chapitre"] for c in out["chapitres"]] == ["Démographie", "Éducation"]


async def test_list_tables_filters_without_accents(client):
    out = await call(client, "list_tables", {"chapitre": "education", "mots_cles": "WILAYA"})
    assert [t["tableau"] for t in out["tableaux"]] == ["2.9"]


async def test_describe_table(client):
    out = await call(client, "describe_table", {"tableau": "1.2"})
    assert out["lignes"] == ["Trarza", "Nouakchott-Sud", "Enssemble"]
    assert out["periodes"] == ["2023", "2024"]
    assert out["colonnes"] == []


async def test_describe_unknown_table_suggests(client):
    async with client:
        with pytest.raises(ToolError, match=r"NOT_FOUND.*2\.13A"):
            await client.call_tool("describe_table", {"tableau": "2.13B"})


async def test_get_observations_filters_case_and_accent_insensitive(client):
    out = await call(client, "get_observations", {"tableau": "1.4", "colonnes": ["garcons"]})
    assert out["nb_observations"] == 1
    assert out["observations"][0]["valeur"] == 82.0
    assert out["observations"][0]["unite"] == "‰"


async def test_get_observations_keeps_published_order_and_truncates(client):
    out = await call(client, "get_observations", {"tableau": "1.2", "max_rows": 2})
    assert [o["ligne"] for o in out["observations"]] == ["Trarza", "Trarza"]
    assert out["truncated"] is True


async def test_get_observations_null_value(client):
    out = await call(client, "get_observations", {"tableau": "2.10"})
    obs = out["observations"][0]
    assert obs["valeur"] is None
    assert obs["valeur_publiee"] == "-"
    assert obs["note"] == "Source douteuse"


async def test_search_reports_matching_labels(client):
    out = await call(client, "search_annuaire", {"recherche": "trarza"})
    assert [r["tableau"] for r in out["resultats"]] == ["1.2", "2.9"]
    assert out["resultats"][0]["lignes"] == ["Trarza"]


async def test_search_all_words_required(client):
    out = await call(client, "search_annuaire", {"recherche": "nouakchott scolarisation"})
    assert out["nb_tableaux"] == 0
    out = await call(client, "search_annuaire", {"recherche": "nouakchott achevement"})
    assert [r["tableau"] for r in out["resultats"]] == ["2.10"]


async def test_sql_select(client):
    out = await call(
        client, "query_sql", {"sql": "SELECT ligne, valeur FROM annuaire WHERE tableau='1.2' AND periode='2024'"}
    )
    assert out["columns"] == ["ligne", "valeur"]
    assert out["nb_rows"] == 3


async def test_sql_catalogue_view(client):
    out = await call(client, "query_sql", {"sql": "SELECT count(*) FROM tableaux"})
    assert out["rows"] == [[5]]


@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE annuaire",
        "CREATE TABLE x AS SELECT 1",
        "SELECT 1; SELECT 2",
        "COPY annuaire TO '/tmp/out.csv'",
        "SELECT * FROM read_csv('/etc/passwd')",
        "SELECT * FROM read_parquet('https://example.org/x.parquet')",
        "INSTALL httpfs",
        "SET enable_external_access = true",
        "ATTACH '/tmp/x.db'",
    ],
)
async def test_sql_rejects_anything_but_reading_memory(client, sql):
    async with client:
        with pytest.raises(ToolError, match="INVALID_QUERY"):
            await client.call_tool("query_sql", {"sql": sql})


async def test_sql_timeout(client):
    async with client:
        with pytest.raises(ToolError, match="TIMEOUT"):
            await client.call_tool("query_sql", {"sql": "SELECT count(*) FROM range(100000000000) a"})


async def test_health_route(settings):
    from httpx import ASGITransport, AsyncClient

    from mcpannuaire.server import create_app

    _, app = create_app(settings)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost") as http:
        response = await http.get("/health")
    assert response.status_code == 200
