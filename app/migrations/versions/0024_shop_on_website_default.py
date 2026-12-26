"""new shops are listed on the website by default

Revision ID: 0024
Revises: 0023
"""

import sqlalchemy as sa
from alembic import op

revision = '0024'
down_revision = '0023'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # existing shops keep their owner's choice; only the default for new shops changes
    op.alter_column('shops', 'on_website', server_default=sa.true())


def downgrade() -> None:
    op.alter_column('shops', 'on_website', server_default=sa.false())
