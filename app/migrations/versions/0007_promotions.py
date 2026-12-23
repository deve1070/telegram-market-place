"""promotions

Revision ID: 0007
Revises: 0006
"""

import sqlalchemy as sa
from alembic import op

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('discount_codes',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('shop_id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=20), nullable=False),
    sa.Column('kind', sa.String(length=8), nullable=False),
    sa.Column('value', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('min_subtotal', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('max_uses', sa.Integer(), nullable=True),
    sa.Column('used', sa.Integer(), nullable=False),
    sa.Column('expires_at', sa.DateTime(), nullable=True),
    sa.Column('active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['shop_id'], ['shops.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('shop_id', 'code')
    )
    op.create_index(op.f('ix_discount_codes_shop_id'), 'discount_codes', ['shop_id'], unique=False)
    # existing orders had no discount
    op.add_column('orders', sa.Column('discount', sa.Numeric(precision=12, scale=2), nullable=False, server_default='0'))
    op.alter_column('orders', 'discount', server_default=None)
    op.add_column('orders', sa.Column('discount_code', sa.String(length=20), nullable=True))
    op.add_column('product_variants', sa.Column('compare_at_price', sa.Numeric(precision=12, scale=2), nullable=True))
    op.add_column('shops', sa.Column('free_delivery_over', sa.Numeric(precision=12, scale=2), nullable=True))


def downgrade() -> None:
    op.drop_column('shops', 'free_delivery_over')
    op.drop_column('product_variants', 'compare_at_price')
    op.drop_column('orders', 'discount_code')
    op.drop_column('orders', 'discount')
    op.drop_index(op.f('ix_discount_codes_shop_id'), table_name='discount_codes')
    op.drop_table('discount_codes')
