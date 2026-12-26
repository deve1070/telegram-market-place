"""old buyer events keep an anonymous visit number instead of the buyer

Revision ID: 0026
Revises: 0025
"""

import sqlalchemy as sa
from alembic import op

revision = '0026'
down_revision = '0025'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column('product_events', 'user_id', existing_type=sa.Integer(), nullable=True)
    op.add_column('product_events', sa.Column('visit', sa.BigInteger(), nullable=True))


def downgrade() -> None:
    op.execute("DELETE FROM product_events WHERE user_id IS NULL")
    op.drop_column('product_events', 'visit')
    op.alter_column('product_events', 'user_id', existing_type=sa.Integer(), nullable=False)
