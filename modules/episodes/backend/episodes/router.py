"""episodes' routes (`dev plans/contracts/episodes.md` §2), mounted by the
kernel at /api/episodes behind require_module("episodes"). The published
episodes are the public's; everything under /admin is for staff holding
`episodes.episode.manage`."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from episodes import service
from episodes.schemas import (
    TYPE,
    AdminEpisode,
    AdminEpisodeList,
    EpisodeAboutChoices,
    EpisodeChange,
    EpisodeList,
    LiveEpisode,
    NewEpisode,
    PublishEpisode,
)
from kernel import Problem, get_db, public, refs, require_permission

router = APIRouter()

MANAGE = require_permission(service.MANAGE)


# --- the public's ----------------------------------------------------------------------------


@router.get("/episodes", response_model=EpisodeList, dependencies=[Depends(public)])
async def list_episodes(
    about_type: Annotated[str | None, Query(max_length=refs.MAX_TYPE, pattern=TYPE)] = None,
    about_id: uuid.UUID | None = None,
    cursor: Annotated[str | None, Query(max_length=80)] = None,
    limit: Annotated[int, Query(ge=1, le=60)] = service.PER_PAGE,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The published episodes, newest date first; with `about_type` and
    `about_id`, those about that thing, for its own page."""
    if (about_type is None) != (about_id is None):
        raise service.invalid(
            "about_type" if about_type is None else "about_id",
            "kernel.invalid_request",
            "What the episodes are about takes both its type and its id.",
        )
    about = (about_type, about_id) if about_type is not None and about_id is not None else None
    return await service.page_of(db, about=about, cursor=cursor, limit=limit)


@router.get("/episodes/{slug}", response_model=LiveEpisode, dependencies=[Depends(public)])
async def read_episode(slug: str, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """The published episode at /episodes/<slug>."""
    found = await service.live(db, slug)
    if found is None:
        raise Problem("episodes.episode_not_found", 404, "There's no episode at that address.")
    (shown,) = await service.shown(db, [found])
    return shown


# --- the admin's -----------------------------------------------------------------------------


@router.get("/admin/episodes", response_model=AdminEpisodeList, dependencies=[Depends(MANAGE)])
async def list_admin_episodes(
    q: Annotated[str | None, Query(max_length=200)] = None,
    cursor: Annotated[str | None, Query(max_length=80)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = service.ADMIN_PER_PAGE,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Every episode, newest date first, 50 a page, matching `q` in the title."""
    return await service.every(db, q=q, cursor=cursor, limit=limit)


@router.post("/admin/episodes", response_model=AdminEpisode, status_code=201)
async def new_episode(
    body: NewEpisode, user: Any = Depends(MANAGE), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """A draft; 409 `episodes.slug_taken` for a slug another episode has."""
    episode = await service.create(db, body.model_dump(exclude_unset=True), by=user.id)
    shown = await service.one(db, episode)
    await db.commit()
    return shown


@router.get(
    "/admin/episodes/{episode_id}", response_model=AdminEpisode, dependencies=[Depends(MANAGE)]
)
async def read_one(episode_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """One episode with its `version`."""
    return await service.one(db, await service.get(db, episode_id))


@router.patch("/admin/episodes/{episode_id}", response_model=AdminEpisode)
async def save_episode(
    episode_id: uuid.UUID,
    body: EpisodeChange,
    user: Any = Depends(MANAGE),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Saves it, and a live episode changes on the site at once; 409
    `episodes.changed` on a stale `version`, with the episode now."""
    fields = body.model_dump(include=body.model_fields_set - {"version"})
    episode = await service.change(db, episode_id, body.version, fields, by=user.id)
    shown = await service.one(db, episode)
    await db.commit()
    return shown


@router.post("/admin/episodes/{episode_id}/publish", response_model=AdminEpisode)
async def publish_episode(
    episode_id: uuid.UUID,
    body: PublishEpisode | None = None,
    user: Any = Depends(MANAGE),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Live now, or scheduled for `at`."""
    episode = await service.publish(db, episode_id, body.at if body else None, by=user.id)
    shown = await service.one(db, episode)
    await db.commit()
    return shown


@router.post("/admin/episodes/{episode_id}/unpublish", response_model=AdminEpisode)
async def unpublish_episode(
    episode_id: uuid.UUID,
    user: Any = Depends(MANAGE),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Back to a draft: its address answers 404."""
    episode = await service.unpublish(db, episode_id, by=user.id)
    shown = await service.one(db, episode)
    await db.commit()
    return shown


@router.delete("/admin/episodes/{episode_id}", status_code=204)
async def delete_episode(
    episode_id: uuid.UUID,
    user: Any = Depends(MANAGE),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Gone, with its picture's use and its search document. What it was about stays."""
    await service.remove(db, episode_id, by=user.id)
    await db.commit()
    return Response(status_code=204)


@router.get("/admin/about", response_model=EpisodeAboutChoices, dependencies=[Depends(MANAGE)])
async def list_about(
    type: Annotated[str | None, Query(max_length=refs.MAX_TYPE, pattern=TYPE)] = None,
    q: Annotated[str | None, Query(max_length=refs.MAX_QUERY)] = None,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The types an episode may be about and, with `type`, a page of its things,
    drafts too, matching `q`."""
    return await service.choices(db, type, q, cursor)
