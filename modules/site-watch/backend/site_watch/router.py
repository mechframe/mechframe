"""site-watch's routes (`dev plans/contracts/site-watch.md` §4), mounted by the kernel
at /api/site-watch behind require_module("site-watch"). All are staff's, and take
`site-watch.site.manage`."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import get_db, rate_limit, require_permission
from site_watch import service
from site_watch.schemas import (
    SiteToWatch,
    SiteWatched,
    WatchedSiteOpened,
    WatchedSites,
    WatchedSiteSave,
)

router = APIRouter()

_MANAGE = Depends(require_permission(service.MANAGE))


@router.get("/admin/sites", response_model=WatchedSites, dependencies=[_MANAGE])
async def sites(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Every site that's watched and how it stands, the ones in trouble first."""
    return await service.sites(db)


@router.post("/admin/sites", response_model=SiteWatched, status_code=201)
async def add(
    body: SiteToWatch, user: Any = _MANAGE, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Watches one more, and looks at it at once: 422 for what isn't a site's address,
    409 `site-watch.already_watched` and `site-watch.full`."""
    site_id = await service.add(db, body.address, by=user.id)
    await db.commit()
    return {"id": str(site_id)}


@router.get("/admin/sites/{site_id}", response_model=WatchedSiteOpened, dependencies=[_MANAGE])
async def site(site_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """One site, each thing that's looked at on it and what broke in the last 90 days:
    404 `site-watch.site_not_found`."""
    return await service.one(db, site_id)


@router.put("/admin/sites/{site_id}", response_model=WatchedSiteOpened)
async def change(
    site_id: uuid.UUID,
    body: WatchedSiteSave,
    user: Any = _MANAGE,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Its name, its pages, and whether it's watched: 409 `site-watch.changed` when
    somebody else changed it since it was opened."""
    await service.change(
        db,
        site_id,
        name=body.name,
        paths=body.paths,
        on=body.on,
        version=body.version,
        by=user.id,
    )
    await db.commit()
    return await service.one(db, site_id)


@router.delete("/admin/sites/{site_id}", status_code=204)
async def remove(
    site_id: uuid.UUID, user: Any = _MANAGE, db: AsyncSession = Depends(get_db)
) -> Response:
    """Not watched any more, and what was known of it gone."""
    await service.remove(db, site_id, by=user.id)
    await db.commit()
    return Response(status_code=204)


@router.post(
    "/admin/sites/{site_id}/look",
    response_model=WatchedSiteOpened,
    status_code=202,
    dependencies=[_MANAGE, Depends(rate_limit("20/10m", key="account"))],
)
async def look(site_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Asks for a look at everything on it, which the jobs worker does: 409
    `site-watch.off` for one that's switched off."""
    await service.ask_for(db, site_id)
    await db.commit()
    return await service.one(db, site_id)
