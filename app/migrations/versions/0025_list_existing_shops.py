"""list every existing shop on the website

Revision ID: 0025
Revises: 0024
"""

from alembic import op

revision = '0025'
down_revision = '0024'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # the owner decided shops are public by default; owners can still hide theirs afterwards
    op.execute("UPDATE shops SET on_website = true")


def downgrade() -> None:
    pass  # which shops were hidden before is not recorded
