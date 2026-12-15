"""The service a tool can be handed through `Depends` (hidden from the tool's schema)."""

from fastmcp import Context
from fastmcp.dependencies import CurrentContext

from .services.annuaire_service import AnnuaireService


def get_annuaire_service(ctx: Context = CurrentContext()) -> AnnuaireService:
    return ctx.lifespan_context["annuaire_service"]
