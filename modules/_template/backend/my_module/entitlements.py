"""my-module: what it can open for a person (kernel.entitlements, decision 0052, hook 9).

A module that sells or grants a way in to a thing (a paid file, a member-only
video) gives a source for each kind of thing here, and lists the kinds in
module.json's `grants`. The start refuses either one without the other. A kind
is `<module id>.<name>` of the thing locked, which may be another module's. A
module that locks a thing asks `kernel.require_access(kind)` on its route, or
`entitlements.check` and `entitlements.granted` in code, and never imports
this one. For example:

    class PaidItems(entitlements.Source):
        kind = "my-module.item"

        async def grant(self, db, subject, resource_id):
            # subject.user_id for the account; subject.email only once it's confirmed.
            ...  # a Grant("purchase") for who may open it, else None
            return None

        async def offers(self, db, resource_id):  # optional: how to get in
            return [entitlements.Offer("Buy it", f"/my-module/{resource_id}/buy")]

    GRANTS = (PaidItems(),)

A grant is a check, never a spend: a module that counts uses ("3 left") spends
in its own transaction and checks there again. Keep the records (purchases,
subscriptions) in this module's own tables. A module that opens nothing deletes
this file.
"""

from __future__ import annotations

from kernel import entitlements

GRANTS: tuple[entitlements.Source, ...] = ()
