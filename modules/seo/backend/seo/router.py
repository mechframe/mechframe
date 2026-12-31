"""seo's routes (`dev plans/contracts/seo.md` §2), mounted by the kernel at
/api/seo behind require_module("seo"). Reading, and looking again, take
`seo.page.read`; anything that changes how a page is shared, `seo.picture.write`."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import get_db, require_permission
from seo import service
from seo.models import MAX_PATH
from seo.schemas import LookAt, MakePicture, Path, Rule, SeoPages, SeoPageView, SeoSite, Show

router = APIRouter()

_READ = Depends(require_permission(service.READ))
_WRITE = Depends(require_permission(service.WRITE))


@router.get("/admin/site", response_model=SeoSite, dependencies=[_READ])
async def site(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """What every page leans on, how many are ready, and when it was last looked at."""
    return await service.site(db)


@router.get("/admin/pages", response_model=SeoPages, dependencies=[_READ])
async def pages(
    show: Show | None = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    cursor: Annotated[str | None, Query(max_length=MAX_PATH + 10)] = None,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The pages as the last look found them, the ones that need a look most first,
    50 a page. `q` is part of a title or an address."""
    return await service.pages(db, show=show, q=q, cursor=cursor)


@router.post("/admin/look", response_model=SeoSite, status_code=202, dependencies=[_READ])
async def look(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Asks for a look at the whole site, which the jobs worker makes."""
    await service.ask(db)
    await db.commit()
    return await service.site(db)


@router.post("/admin/pages/look", response_model=SeoPageView, dependencies=[_READ])
async def look_at(body: LookAt, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Reads one page again now: 404 `seo.page_not_found`."""
    found = await service.look_at(db, body.path)
    await db.commit()
    return found


@router.put("/admin/pictures", response_model=SeoPageView)
async def make(
    body: MakePicture, user: Any = _WRITE, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Draws the page a share picture and puts it in use: 404 `seo.page_not_found`,
    409 `seo.has_picture`, 422 `seo.cannot_draw`, 502 `seo.picture_failed`, 503
    `seo.storage_off`."""
    found = await service.make(db, body.path, body.colours, by=user.id)
    await db.commit()
    return found


@router.delete("/admin/pictures", response_model=SeoPageView)
async def take_off(
    path: Annotated[Path, Query()], user: Any = _WRITE, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Takes the picture made here off its page: 404 `seo.no_picture`."""
    found = await service.take_off(db, path, by=user.id)
    await db.commit()
    return found


@router.put("/admin/pictures/rule", response_model=SeoSite)
async def rule(
    body: Rule, user: Any = _WRITE, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Makes a picture for every page that has none, or takes those off again."""
    await service.rule(db, body.on, body.colours, by=user.id)
    await db.commit()
    return await service.site(db)
