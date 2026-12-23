"""quantity deals

Revision ID: 0017
Revises: 0016
"""

import sqlalchemy as sa
from alembic import op

revision = '0017'
down_revision = '0016'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'quantity_deals',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('shop_id', sa.Integer(), sa.ForeignKey('shops.id', ondelete='CASCADE'), nullable=False),
        sa.Column('min_qty', sa.Integer(), nullable=False),
        sa.Column('percent', sa.Integer(), nullable=False),
        sa.UniqueConstraint('shop_id', 'min_qty'),
    )
    op.create_index('ix_quantity_deals_shop_id', 'quantity_deals', ['shop_id'])
    op.add_column('orders', sa.Column('deal_discount', sa.Numeric(12, 2), nullable=False, server_default='0'))
    op.add_column('orders', sa.Column('deal_percent', sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column('orders', 'deal_percent')
    op.drop_column('orders', 'deal_discount')
    op.drop_index('ix_quantity_deals_shop_id', table_name='quantity_deals')
    op.drop_table('quantity_deals')
