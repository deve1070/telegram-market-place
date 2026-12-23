"""invite a friend

Revision ID: 0014
Revises: 0013
"""

import sqlalchemy as sa
from alembic import op

revision = '0014'
down_revision = '0013'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('shops', sa.Column('friend_reward_kind', sa.String(length=8), nullable=True))
    op.add_column('shops', sa.Column('friend_reward_value', sa.Numeric(precision=12, scale=2), nullable=True))
    op.add_column('discount_codes', sa.Column('user_id', sa.Integer(), nullable=True))
    op.create_foreign_key('discount_codes_user_id_fkey', 'discount_codes', 'users', ['user_id'], ['id'])
    op.create_table('friend_invites',
    sa.Column('token', sa.String(length=16), nullable=False),
    sa.Column('shop_id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['shop_id'], ['shops.id'], ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('token'),
    sa.UniqueConstraint('shop_id', 'user_id')
    )
    op.create_table('friend_referrals',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('shop_id', sa.Integer(), nullable=False),
    sa.Column('friend_id', sa.Integer(), nullable=False),
    sa.Column('inviter_id', sa.Integer(), nullable=False),
    sa.Column('friend_code_id', sa.Integer(), nullable=False),
    sa.Column('inviter_code_id', sa.Integer(), nullable=True),
    sa.Column('rewarded_order_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['friend_code_id'], ['discount_codes.id'], ),
    sa.ForeignKeyConstraint(['friend_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['inviter_code_id'], ['discount_codes.id'], ),
    sa.ForeignKeyConstraint(['inviter_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['rewarded_order_id'], ['orders.id'], ),
    sa.ForeignKeyConstraint(['shop_id'], ['shops.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('shop_id', 'friend_id')
    )


def downgrade() -> None:
    op.drop_table('friend_referrals')
    op.drop_table('friend_invites')
    op.drop_constraint('discount_codes_user_id_fkey', 'discount_codes', type_='foreignkey')
    op.drop_column('discount_codes', 'user_id')
    op.drop_column('shops', 'friend_reward_value')
    op.drop_column('shops', 'friend_reward_kind')
