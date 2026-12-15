"""Entrypoint: builds the settings and the MCP application, then serves it over HTTP."""

import logging
from textwrap import dedent

import uvicorn
from fastmcp import FastMCP
from fastmcp.server.middleware.error_handling import ErrorHandlingMiddleware
from fastmcp.server.middleware.logging import LoggingMiddleware
from fastmcp.server.middleware.rate_limiting import SlidingWindowRateLimitingMiddleware
from fastmcp.server.middleware.timing import TimingMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from .lifespan import build_lifespan
from .logging import build_logging_config, configure_logging
from .settings import Settings, load_settings
from .tools import register_tools
from .utils.client_host import resolve_client_host

logger = logging.getLogger(__name__)

# language=Markdown
INSTRUCTIONS = dedent("""
    Ce serveur expose les donnees publiques de l'Annuaire des statistiques sociodemographiques 2025,
    publie par l'ANSADE (Mauritanie) : environ 100 tableaux (demographie, education, sante, emploi,
    pauvrete, etat civil, gouvernance, hydraulique...).
    Ce serveur n'est PAS un produit officiel de l'ANSADE : il redistribue ses donnees publiees.

    Parcours type :
    1. `search_annuaire` (mots-cles) ou `list_tables` (catalogue) pour trouver le numero de tableau.
    2. `describe_table` pour connaitre les libelles exacts des lignes, colonnes et periodes.
    3. `get_observations` pour lire les valeurs filtrees.
    `query_sql`, s'il est disponible, sert aux calculs transversaux.

    Regles :
    - Ne devine jamais un numero de tableau ni un libelle : ils viennent d'un appel de decouverte.
    - Les donnees et libelles sont en francais, avec l'orthographe de la source (ex. 'Enssemble', 'Lnchiri').
    - Cite toujours le numero du tableau et sa source dans ta reponse, sans presenter ce service comme
      officiel : la reference est l'annuaire publie par l'ANSADE.
    - Un resultat vide est une reponse valide : les filtres etaient sans doute trop etroits.
""").strip()


def create_app(settings: Settings):
    mcp = FastMCP(
        "annuaire-sociodemographique",
        instructions=INSTRUCTIONS,
        mask_error_details=True,
        lifespan=build_lifespan(settings),
    )
    register_tools(mcp, settings)

    @mcp.custom_route("/health", methods=["GET"])
    async def health(_request: Request) -> JSONResponse:
        """Liveness probe for Kubernetes: the MCP endpoint itself answers 400 without a session."""
        return JSONResponse({"status": "ok"})

    # Order matters: error handling first so it sees the whole chain, logging last.
    mcp.add_middleware(ErrorHandlingMiddleware(transform_errors=False, include_traceback=True))
    mcp.add_middleware(
        SlidingWindowRateLimitingMiddleware(
            max_requests=settings.rate_limit_max_requests,
            window_minutes=settings.rate_limit_window_minutes,
            get_client_id=resolve_client_host,
        )
    )
    mcp.add_middleware(TimingMiddleware())
    mcp.add_middleware(LoggingMiddleware())

    if settings.allowed_hosts == ["*"]:
        logger.warning("allowed_hosts is ['*']. Set ALLOWED_HOSTS before exposing the server publicly.")

    return mcp, mcp.http_app(
        host_origin_protection=True,
        allowed_hosts=settings.allowed_hosts,
        allowed_origins=settings.allowed_origins,
    )


def main() -> None:
    settings = load_settings()
    configure_logging(settings.log_level)
    _, app = create_app(settings)
    uvicorn.run(
        app,
        host=settings.mcp_host,
        port=settings.mcp_port,
        proxy_headers=True,
        forwarded_allow_ips=settings.trusted_proxy_hosts,
        log_config=build_logging_config(settings.log_level),
    )


if __name__ == "__main__":
    main()
