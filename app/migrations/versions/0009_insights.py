"""insights

Revision ID: 0009
Revises: 0008
"""

import sqlalchemy as sa
from alembic import op

revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('product_variants', sa.Column('low_alerted', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.alter_column('product_variants', 'low_alerted', server_default=None)
    op.add_column('products', sa.Column('views', sa.Integer(), nullable=False, server_default='0'))
    op.alter_column('products', 'views', server_default=None)
    op.add_column('products', sa.Column('views_at_summary', sa.Integer(), nullable=False, server_default='0'))
    op.alter_column('products', 'views_at_summary', server_default=None)
    op.add_column('shops', sa.Column('low_stock_at', sa.Integer(), nullable=False, server_default='2'))
    op.alter_column('shops', 'low_stock_at', server_default=None)


def downgrade() -> None:
    op.drop_column('shops', 'low_stock_at')
    op.drop_column('products', 'views_at_summary')
    op.drop_column('products', 'views')
    op.drop_column('product_variants', 'low_alerted')
