"""`probe-delivery`, the harness's stand-in for a module that delivers what shop
sells (decision 0087), mounted by its test support only, beside `harness.probe`
and `harness.probe_payments`.

shop's Delivers offers only the things of a module that hears
`shop.order.paid` (`kernel.events.listeners`). Until downloads is built, this
is that module: its files, `probe-delivery.file`, are what another module may
point at (hook 11, `REFS`), made by `POST /api/probe-delivery/files` `{title}`
and kept in memory; it hears `shop.order.paid`, `shop.order.refunded` and
`shop.order.held`, keeping each in `HEARD`, in order, for `GET /api/probe-delivery/heard` (the
reset forgets both). `harness.probe`'s `probe.note` is a type it doesn't
deliver, so a suite can see Delivers leave it out.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Answer, events, jobs, refs
from kernel.access import public
from kernel.modules import InstalledModule, Manifest

#: What it heard of shop's events, oldest first: `{event, ...payload}`.
HEARD: list[dict[str, Any]] = []
#: Its files, by id: their titles.
FILES: dict[uuid.UUID, str] = {}

router = APIRouter()


class NewFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)


class MadeFile(Answer):
    id: str


@router.post("/files", status_code=201, response_model=MadeFile, dependencies=[Depends(public)])
async def new_file(body: NewFile) -> dict[str, Any]:
    made = uuid.uuid4()
    FILES[made] = body.title
    return {"id": str(made)}


class Heard(Answer):
    heard: list[dict[str, Any]]


@router.get("/heard", response_model=Heard, dependencies=[Depends(public)])
async def heard() -> dict[str, Any]:
    return {"heard": list(HEARD)}


def forget() -> None:
    HEARD.clear()
    FILES.clear()


class Files(refs.Source):
    type = "probe-delivery.file"
    label = "Files"

    def _ref(self, ident: uuid.UUID) -> refs.Ref:
        return refs.Ref(ident, FILES[ident], "A file", None, None, True)

    async def find(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, refs.Ref]:
        return {ident: self._ref(ident) for ident in ids if ident in FILES}

    async def pick(
        self, db: AsyncSession, q: str | None, *, cursor: str | None, limit: int
    ) -> refs.RefPage:
        found = [
            self._ref(ident)
            for ident, title in FILES.items()
            if not q or q.lower() in title.lower()
        ]
        return {"items": found[:limit], "next_cursor": None}


REFS = (Files(),)


async def _hear(ctx: jobs.Context, event: events.Event) -> None:
    HEARD.append({"event": event.name, **event.payload})


_HEARD = (
    events.on("shop.order.paid", "probe-delivery.paid")(_hear),
    events.on("shop.order.refunded", "probe-delivery.refunded")(_hear),
    events.on("shop.order.held", "probe-delivery.held")(_hear),
)

MODULES = (
    InstalledModule(
        Manifest.from_dict(
            {
                "id": "probe-delivery",
                "name": "Probe delivery",
                "version": "0.1.0",
                "summary": "Delivers what shop sells, so the test support can check shop's Delivers",
                "category": "commerce",
                "requires": {"modules": {"shop": "^0.1"}},
                "routes": {"api": "/api/probe-delivery"},
                "events": {"emits": [], "listens": [listener.event for listener in _HEARD]},
            }
        ),
        router=router,
        listeners=_HEARD,
        referable=REFS,
    ),
)
