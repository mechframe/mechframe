"""Outside sign-in's state (decision 0095; `dev plans/contracts/k2-oauth.md`
§3): one more purpose for `auth_token`, the 10-minute state a sign-in with a
provider carries there and back, bound to the browser that started it.

`kernel_0019` landed before this one, so this follows it.

Revision ID: kernel_0018
Revises: kernel_0019
Create Date: 2026-12-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "kernel_0018"
down_revision: str | Sequence[str] | None = "kernel_0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds a purpose and touches no row.
destructive = False

_BEFORE = (
    "verify_email",
    "reset_password",
    "sign_in_code",
    "magic_link",
    "email_change",
    "invite",
    "second_factor",
    "passkey_register",
    "passkey_sign_in",
    "passkey_step_up",
    "factor_undo",
)
_NEW = ("oauth_state",)
_NAME = "ck_auth_token_purpose_known"


def _known(purposes: Sequence[str]) -> str:
    return "purpose IN (" + ", ".join(f"'{purpose}'" for purpose in purposes) + ")"


def upgrade() -> None:
    op.drop_constraint(op.f(_NAME), "auth_token", type_="check")
    op.create_check_constraint(op.f(_NAME), "auth_token", _known(_BEFORE + _NEW))


def downgrade() -> None:
    # The older schema can't hold a state: going down drops the live ones, and a
    # sign-in with a provider started in the last 10 minutes starts again.
    token = sa.table("auth_token", sa.column("purpose", sa.String))
    op.execute(sa.delete(token).where(token.c.purpose.in_(_NEW)))
    op.drop_constraint(op.f(_NAME), "auth_token", type_="check")
    op.create_check_constraint(op.f(_NAME), "auth_token", _known(_BEFORE))
