"""alerts and reminders

Revision ID: 0008
Revises: 0007
"""

import sqlalchemy as sa
from alembic import op

revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('stock_alerts',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('variant_id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['variant_id'], ['product_variants.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('user_id', 'variant_id')
    )
    op.create_index(op.f('ix_stock_alerts_variant_id'), 'stock_alerts', ['variant_id'], unique=False)
    op.add_column('users', sa.Column('reminders_off', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.alter_column('users', 'reminders_off', server_default=None)
    op.add_column('users', sa.Column('cart_updated_at', sa.DateTime(), nullable=True))
    op.add_column('users', sa.Column('cart_reminded', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.alter_column('users', 'cart_reminded', server_default=None)


def downgrade() -> None:
    op.drop_column('users', 'cart_reminded')
    op.drop_column('users', 'cart_updated_at')
    op.drop_column('users', 'reminders_off')
    op.drop_index(op.f('ix_stock_alerts_variant_id'), table_name='stock_alerts')
    op.drop_table('stock_alerts')
