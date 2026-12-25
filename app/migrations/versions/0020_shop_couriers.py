"""shop couriers and order offers

Revision ID: 0020
Revises: 0019
"""

import sqlalchemy as sa
from alembic import op

revision = '0020'
down_revision = '0019'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('staff_invites', sa.Column('role', sa.String(length=8), nullable=False, server_default='staff'))
    op.create_table(
        'shop_couriers',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('shop_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('available', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['shop_id'], ['shops.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('shop_id', 'user_id'),
    )
    op.create_index(op.f('ix_shop_couriers_shop_id'), 'shop_couriers', ['shop_id'], unique=False)
    op.create_index(op.f('ix_shop_couriers_user_id'), 'shop_couriers', ['user_id'], unique=False)
    op.create_table(
        'courier_offers',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('order_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('chat_id', sa.BigInteger(), nullable=False),
        sa.Column('message_id', sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(['order_id'], ['orders.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('order_id', 'user_id'),
    )
    op.create_index(op.f('ix_courier_offers_order_id'), 'courier_offers', ['order_id'], unique=False)
    op.add_column('orders', sa.Column('courier_id', sa.Integer(), nullable=True))
    op.create_foreign_key('orders_courier_id_fkey', 'orders', 'users', ['courier_id'], ['id'])
    op.add_column('orders', sa.Column('courier_offered_at', sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column('orders', 'courier_offered_at')
    op.drop_constraint('orders_courier_id_fkey', 'orders', type_='foreignkey')
    op.drop_column('orders', 'courier_id')
    op.drop_index(op.f('ix_courier_offers_order_id'), table_name='courier_offers')
    op.drop_table('courier_offers')
    op.drop_index(op.f('ix_shop_couriers_user_id'), table_name='shop_couriers')
    op.drop_index(op.f('ix_shop_couriers_shop_id'), table_name='shop_couriers')
    op.drop_table('shop_couriers')
    op.drop_column('staff_invites', 'role')
