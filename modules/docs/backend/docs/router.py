"""docs' routes (`dev plans/contracts/docs.md` §2), mounted by the kernel at
/api/docs behind require_module("docs"). Both are the public's, and read
nothing but the guides the site's code brought."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from docs import service
from docs.models import MAX_ADDRESS
from docs.schemas import DocsMenu, Guide
from kernel import Problem, public

router = APIRouter()


@router.get("/menu", response_model=DocsMenu, dependencies=[Depends(public)])
async def read_menu() -> DocsMenu:
    """The side menu: each section and its guides, in the site's order. No
    sections while the site has no guides."""
    return service.menu()


@router.get("/page", response_model=Guide, dependencies=[Depends(public)])
async def read_page(path: Annotated[str, Query(max_length=MAX_ADDRESS)]) -> Guide:
    """The guide at an address, such as /docs/install. One that moved answers with
    the `path` it has now, and so does /docs when the site has no index.md: the
    first guide in the menu."""
    found = service.find(path)
    if found is None:
        raise Problem("docs.page_not_found", 404, "There's no guide at that address.")
    return found.guide
