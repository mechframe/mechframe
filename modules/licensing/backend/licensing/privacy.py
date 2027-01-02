"""Export and erase (hook 7, decision 0052). Export lists a person's licenses,
checkouts and requests. Erase deletes their requests, and takes their names,
address, agreement and its PDF off what they bought: the beat, the license, its
price, its date and the agreement's hash stay, so the site's accounts add up,
an exclusive stays sold, and the copy the buyer kept can still be checked."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import made_up, privacy
from licensing import sales

#: What a test copy makes of each column (hook 21). A license's number is checked by
#: anyone on the live site, where it says whose it is, and its PDF names them: neither
#: comes along. Who shares a beat (`licensing_split`) is a credit, the site's own words.
MADE_UP: made_up.MadeUp = {
    "licensing_license": {
        "public_id": made_up.code_like("LIC-????-????-????-????"),
        "email": made_up.EMAIL,
        "legal_name": made_up.name_by("user_id", "email"),
        "artist_name": made_up.name_by("user_id", "email"),
        "body": made_up.WORDS,
        "body_hash": made_up.CODE,
        "pdf_key": made_up.NOTHING,
        "key_hash": made_up.CODE,
        **made_up.kept("work_title", "terms", "files", "status"),
    },
    "licensing_sale": {
        "back_hash": made_up.CODE,
        "email": made_up.EMAIL,
        "legal_name": made_up.name_by("user_id", "email"),
        "artist_name": made_up.name_by("user_id", "email"),
        "body": made_up.WORDS,
        "body_hash": made_up.CODE,
        "accepted_ip": made_up.NOTHING,
        "accepted_agent": made_up.NOTHING,
        **made_up.kept("status", "currency", "terms"),
    },
    "licensing_request": {
        "name": made_up.name_by("email"),
        "email": made_up.EMAIL,
        "company": made_up.WORDS,
        "project": made_up.WORDS,
        "budget": made_up.WORDS,
        "message": made_up.WORDS,
        **made_up.kept("work_title", "use", "status", "held"),
    },
    "licensing_work": made_up.kept("slug", "title", "key", "status"),
    "licensing_file": made_up.kept("format", "storage_key", "filename", "content_type"),
    "licensing_price": made_up.kept("tier_key"),
    "licensing_split": made_up.kept("name"),
    "licensing_template": made_up.kept("key", "body"),
    "licensing_tier": made_up.kept("key", "name", "files", "template_key"),
}


async def export_user_data(db: AsyncSession, subject: privacy.Subject) -> privacy.Exported:
    return await sales.export(db, subject.user_id, subject.email)


async def delete_user_data(db: AsyncSession, subject: privacy.Subject) -> None:
    await sales.forget(db, subject.user_id, subject.email)
