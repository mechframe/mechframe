"""What licensing can show of a sale when its buyer's bank asks (hook 16,
decision 0153): the beat and its license, the agreement the buyer accepted
before paying, from where, and the license issued for it. An erased buyer
leaves the beat, the times and the agreement's hash alone."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import proof
from licensing import sales, service


async def _proof(db: AsyncSession, purpose: str) -> proof.Proof | None:
    found = await sales.sold(db, purpose)
    if found is None:
        return None
    sale, issued = found
    who = sale.legal_name or "The buyer"
    files = ", ".join("the stems" if each == "stems" else each.upper() for each in issued.files)
    return proof.Proof(
        sold=(
            f"{issued.work_title}, a beat, under the {issued.terms['name']} license, with {files}",
        ),
        delivered=(
            proof.Fact(
                f"License {issued.public_id} was issued, with its files ready to download",
                issued.issued_at,
            ),
        ),
        agreed=(
            proof.Fact(
                f"{who} accepted the license agreement before paying"
                f" (SHA-256 {sale.body_hash})",
                sale.accepted_at,
            ),
        ),
        ip=sale.accepted_ip,
        link=f"{service.ADMIN_LICENSES}/{issued.id}",
        buyer=proof.Buyer(sale.user_id, sale.email),
    )


PROOF = _proof
