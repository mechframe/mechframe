"""Hook 9, entitlements (decision 0052; `dev plans/contracts/entitlements.md`
§7), over HTTP only, on the probe: a route locked with `require_access` is 401
signed out and 403 until the probe's source grants, then 200; an address held
opens only once it's confirmed; `GET /api/kernel/access` says `granted` and
the offers of the modules that are on (nothing from `probe-addon`, which has no
source), with a link off the site dropped; an owner and a holder of the named
permission pass with no grant; a source that raises is no grant; and a module
switched off takes its grants away."""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from .conftest import Api, User

pytestmark = pytest.mark.db

ACCESS = "/api/kernel/access"
THINGS = "/api/probe/things"
PREVIEWS = "/api/probe/previews"
PERMISSION_HOLDER = "admin"  # holds kernel.settings.manage, which the probe's preview names


def _thing() -> str:
    return f"thing-{uuid.uuid4().hex[:10]}"


async def _signed_in(
    api: Api, *, roles: list[str] | None = None, **fields: Any
) -> tuple[Api, User]:
    person = await api.make_user(roles=roles or ["member"], **fields)
    browser = api.another_browser()
    await browser.signed_in_as(person)
    return browser, person


async def _grant(api: Api, thing: str, **who: str) -> None:
    made = await api.http.put(f"{THINGS}/{thing}/grants", json=who)
    assert made.status_code == 204, made.text


async def _access(browser: Api, kind: str, resource: str) -> dict[str, Any]:
    found = await browser.http.get(ACCESS, params={"kind": kind, "id": resource})
    assert found.status_code == 200, found.text
    # It names the person: no shared cache may keep it for the next visitor.
    assert found.headers.get("cache-control") == "no-store"
    body: dict[str, Any] = found.json()
    return body


async def test_a_locked_route_is_401_signed_out_403_without_a_grant_and_200_with_one(
    api: Api,
) -> None:
    thing = _thing()
    browser, person = await _signed_in(api)
    other, _ = await _signed_in(api)

    visitor = await api.http.get(f"{THINGS}/{thing}")
    assert visitor.status_code == 401, visitor.text
    assert visitor.json()["code"] == "kernel.not_signed_in"

    refused = await browser.http.get(f"{THINGS}/{thing}")
    assert refused.status_code == 403, refused.text
    assert refused.json()["code"] == "kernel.no_access"

    await _grant(api, thing, user_id=person.id)
    opened = await browser.http.get(f"{THINGS}/{thing}")
    assert opened.status_code == 200, opened.text
    assert opened.json() == {"thing": thing, "reason": "probe grant"}

    # A grant is one person's, and one thing's.
    assert (await other.http.get(f"{THINGS}/{thing}")).status_code == 403
    assert (await browser.http.get(f"{THINGS}/{_thing()}")).status_code == 403


async def test_a_grant_by_address_opens_only_for_a_confirmed_address(api: Api) -> None:
    thing = _thing()
    confirmed, sure = await _signed_in(api, verified=True)
    unconfirmed, unsure = await _signed_in(api, verified=False)
    # The grant is kept by address, as a guest's purchase is; case doesn't matter.
    await _grant(api, thing, email=sure.email.upper())
    await _grant(api, thing, email=unsure.email)

    assert (await confirmed.http.get(f"{THINGS}/{thing}")).status_code == 200
    refused = await unconfirmed.http.get(f"{THINGS}/{thing}")
    assert refused.status_code == 403, refused.text
    assert refused.json()["code"] == "kernel.no_access"
    assert (await _access(unconfirmed, "probe.thing", thing))["granted"] is False
    assert (await _access(confirmed, "probe.thing", thing))["granted"] is True


async def test_the_access_route_says_granted_and_the_offers_until_it_is(api: Api) -> None:
    thing = _thing()
    browser, person = await _signed_in(api)
    club = {"module": "probe", "label": "Join the probe club", "link": f"/probe/club?thing={thing}"}

    # Signed out, the offers still show: a locked thing can say how to get it. The probe's
    # second offer leaves the site, so it's dropped.
    assert await _access(api, "probe.thing", thing) == {"granted": False, "offers": [club]}
    assert await _access(browser, "probe.thing", thing) == {"granted": False, "offers": [club]}

    await _grant(api, thing, user_id=person.id)
    assert await _access(browser, "probe.thing", thing) == {"granted": True, "offers": []}
    assert await _access(api, "probe.thing", thing) == {"granted": False, "offers": [club]}


async def test_a_kind_probe_addon_or_nobody_opens_is_denied_with_no_offers(api: Api) -> None:
    thing = _thing()
    browser, person = await _signed_in(api)
    await _grant(api, thing, user_id=person.id)
    nothing = {"granted": False, "offers": []}
    assert await _access(browser, "probe-addon.thing", thing) == nothing  # a module with no source
    assert await _access(browser, "nobody.thing", thing) == nothing  # a module that isn't there


@pytest.mark.parametrize(
    "params",
    [
        {"kind": "thing", "id": "x"},
        {"kind": "Probe.Thing", "id": "x"},
        {"kind": "probe.thing.more", "id": "x"},
        {"kind": "probe." + "t" * 80, "id": "x"},
        {"kind": "probe.thing", "id": "i" * 201},
        {"kind": "probe.thing", "id": ""},
        {"kind": "probe.thing"},
        {"id": "x"},
    ],
)
async def test_a_kind_or_an_id_that_isnt_one_is_422(api: Api, params: dict[str, str]) -> None:
    found = await api.http.get(ACCESS, params=params)
    assert found.status_code == 422, found.text
    assert found.json()["code"] == "kernel.invalid_request"


async def test_the_access_route_is_limited_to_sixty_a_minute(api: Api) -> None:
    params = {"kind": "probe.thing", "id": _thing()}
    for _ in range(60):
        assert (await api.http.get(ACCESS, params=params)).status_code == 200
    limited = await api.http.get(ACCESS, params=params)
    assert limited.status_code == 429, limited.text
    assert limited.json()["code"] == "kernel.rate_limited"


async def test_an_owner_passes_with_no_grant_and_so_does_the_named_permissions_holder(
    api: Api,
) -> None:
    thing = _thing()
    owner, _ = await _signed_in(api, roles=["owner"])
    admin, _ = await _signed_in(api, roles=[PERMISSION_HOLDER])
    editor, _ = await _signed_in(api, roles=["editor"])
    member, _ = await _signed_in(api)

    # The lock that names no permission: an owner passes, no one else does.
    opened = await owner.http.get(f"{THINGS}/{thing}")
    assert opened.status_code == 200, opened.text
    assert opened.json() == {"thing": thing, "reason": "owner"}
    assert (await admin.http.get(f"{THINGS}/{thing}")).status_code == 403

    # The lock that names `kernel.settings.manage`: its holders pass as well, to preview.
    assert (await owner.http.get(f"{PREVIEWS}/{thing}")).json()["reason"] == "owner"
    previewed = await admin.http.get(f"{PREVIEWS}/{thing}")
    assert previewed.status_code == 200, previewed.text
    assert previewed.json() == {"thing": thing, "reason": "permission"}
    for refused in (editor, member):
        found = await refused.http.get(f"{PREVIEWS}/{thing}")
        assert found.status_code == 403, found.text
        assert found.json()["code"] == "kernel.no_access"

    # The access route is the same question: an owner is granted, an admin isn't without the permission.
    assert (await _access(owner, "probe.thing", thing))["granted"] is True
    # An owner passes every lock, a kind no module opens included; no one else does.
    assert await _access(owner, "nobody.thing", thing) == {"granted": True, "offers": []}
    assert (await _access(admin, "nobody.thing", thing))["granted"] is False
    assert (await _access(admin, "probe.thing", thing))["granted"] is False


async def test_a_source_that_raises_is_no_grant_never_a_500(api: Api) -> None:
    browser, person = await _signed_in(api)
    await _grant(api, "explode", user_id=person.id)
    refused = await browser.http.get(f"{THINGS}/explode")
    assert refused.status_code == 403, refused.text
    assert refused.json()["code"] == "kernel.no_access"
    answer = await _access(browser, "probe.thing", "explode")
    assert answer["granted"] is False


async def test_a_module_switched_off_takes_its_grants_and_its_offers_away(api: Api) -> None:
    thing = _thing()
    owner, _ = await _signed_in(api, roles=["owner"], totp=True)
    browser, person = await _signed_in(api)
    await _grant(api, thing, user_id=person.id)
    assert (await _access(browser, "probe.thing", thing))["granted"] is True

    off = await owner.http.put("/api/kernel/admin/modules/probe", json={"on": False})
    assert off.status_code == 200, off.text
    try:
        assert await _access(browser, "probe.thing", thing) == {"granted": False, "offers": []}
        gone = await browser.http.get(f"{THINGS}/{thing}")
        assert gone.status_code == 404, gone.text  # the module's own route, off
    finally:
        back = await owner.http.put("/api/kernel/admin/modules/probe", json={"on": True})
        assert back.status_code == 200, back.text
    assert (await _access(browser, "probe.thing", thing))["granted"] is True


async def test_the_locked_routes_are_declared_not_open(api: Api) -> None:
    routes = await api.test_routes()
    open_ones = [route for route in routes["undeclared"] if "/api/probe/things" in route]
    assert open_ones == [], open_ones
