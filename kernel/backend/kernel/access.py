"""Every route declares who may call it (SPEC.md section 7, 14.13).

A route is **public** (`Depends(public)` or `optional_user`), for **members**
(`current_user`, `require_recent_auth`), for **its owner or a permission
holder** (`require_owner_or`) or behind a **permission**
(`require_permission(key)`); the last four are in `kernel.auth.dependencies`. `undeclared`
lists every API route under /api/ whose access is missing or can't be right;
a test fails on any, so a route can't ship open by accident:

- an HTTP or WebSocket route that declares nothing;
- an admin route (a path segment `admin`) whose only mark is `public`, often
  from a router-level dependency;
- `public` beside another mark, which can't both hold;
- an app mounted under /api/, whose routes can't be audited at all.

**A way out** (`Depends(opt_out)`, decision 0159) is public too, and answers while
its module is off: the link somebody presses to stop the site's emails.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from fastapi import FastAPI
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute, APIWebSocketRoute, iter_route_contexts
from starlette.routing import BaseRoute, Mount

#: Set by the access dependencies: public, member, owner_or or permission.
ACCESS_MARK = "__mechframe_access__"
#: Set by `require_recent_auth`, so the step-up routes can be listed.
STEP_UP_MARK = "__mechframe_step_up__"
#: Set by `opt_out`: the module's switch doesn't close the route.
WAY_OUT_MARK = "__mechframe_way_out__"


def public() -> None:
    """Anyone may call this route, signed in or not."""


setattr(public, ACCESS_MARK, "public")


def opt_out() -> None:
    """Anyone may call this route, in place of `public`, and it answers while its
    module is off, or left out by MODULES. Only for a person's own way out of the
    site's emails: its link works long after the email, whatever staff have
    switched since (decision 0159). `tests/test_ways_out.py` lists every one."""


setattr(opt_out, ACCESS_MARK, "public")
setattr(opt_out, WAY_OUT_MARK, True)


def access_of(call: Callable[..., Any]) -> str | None:
    return getattr(call, ACCESS_MARK, None)


def _marked(dependant: Dependant, mark: str) -> bool:
    stack = [dependant]
    while stack:
        dependant = stack.pop()
        if dependant.call is not None and getattr(dependant.call, mark, False):
            return True
        stack.extend(dependant.dependencies)
    return False


def needs_step_up(dependant: Dependant) -> bool:
    """Whether any dependency of a route asks for a recent sign-in."""
    return _marked(dependant, STEP_UP_MARK)


def ways_out(routes: Iterable[BaseRoute]) -> list[tuple[APIRoute, str]]:
    """The routes marked `opt_out`, the mark on a router around them included,
    each with its address."""
    return [
        (context.original_route, context.path or "")
        for context in iter_route_contexts(list(routes))
        if isinstance(context.original_route, APIRoute) and _marked(context.dependant, WAY_OUT_MARK)
    ]


def _declared(dependant: Dependant) -> list[str]:
    found: list[str] = []
    stack = [dependant]
    while stack:
        dependant = stack.pop()
        if dependant.call is not None and (mark := access_of(dependant.call)):
            found.append(mark)
        stack.extend(dependant.dependencies)
    return found


def _problem(path: str, marks: list[str]) -> str | None:
    """What's wrong with these marks on this path, or None."""
    kinds = set(marks)
    if "public" in kinds and len(kinds) > 1:
        return "public beside " + ", ".join(sorted(kinds - {"public"}))
    if kinds == {"public"} and "admin" in path.split("/"):
        return "an admin route can't be public"
    return None


def undeclared(app: FastAPI) -> list[str]:
    """`METHOD /path`, with the reason when one helps, for each API route whose
    access is missing or can't be right. Sorted."""
    found: list[str] = []
    # FastAPI keeps included routers whole; iter_route_contexts walks them with
    # their prefixes and router-level dependencies applied.
    for context in iter_route_contexts(app.routes):
        path = context.path or ""
        if not path.startswith("/api/") and path != "/api":
            continue
        route = context.original_route
        if isinstance(route, Mount):
            found.append(f"MOUNT {path} (a mounted app under /api can't declare access)")
            continue
        if isinstance(route, APIWebSocketRoute):
            methods = ["WEBSOCKET"]
        elif isinstance(route, APIRoute):
            methods = sorted(context.methods or ())
        else:
            continue
        marks = _declared(context.dependant)
        reason = None if not marks else _problem(path, marks)
        if marks and reason is None:
            continue
        suffix = f" ({reason})" if reason else ""
        found.extend(f"{method} {path}{suffix}" for method in methods)
    return sorted(found)
