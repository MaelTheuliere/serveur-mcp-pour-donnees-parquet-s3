"""Tool registration entrypoint: the only place that knows about the MCP server."""

from fastmcp import FastMCP

from ..settings import Settings
from .catalogue import describe_table, list_tables
from .observations import get_observations
from .search import search_annuaire
from .sql import query_sql


def register_tools(mcp: FastMCP, settings: Settings) -> None:
    mcp.add_tool(list_tables)
    mcp.add_tool(describe_table)
    mcp.add_tool(search_annuaire)
    mcp.add_tool(get_observations)
    # An unregistered tool is the one kind of "disabled" the protocol guarantees.
    if settings.enable_sql_tool:
        mcp.add_tool(query_sql)
