"""plan features and referrals

Revision ID: 0011
Revises: 0010
"""

import sqlalchemy as sa
from alembic import op

revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('plans', sa.Column('max_staff', sa.Integer(), nullable=False, server_default='0'))
    op.alter_column('plans', 'max_staff', server_default=None)
    op.add_column('plans', sa.Column('channel_posts_per_day', sa.Integer(), nullable=False, server_default='3'))
    op.alter_column('plans', 'channel_posts_per_day', server_default=None)
    op.add_column('plans', sa.Column('promotions', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.alter_column('plans', 'promotions', server_default=None)
    op.add_column('plans', sa.Column('insights', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.alter_column('plans', 'insights', server_default=None)
    op.add_column('shops', sa.Column('referred_by_shop_id', sa.Integer(), nullable=True))
    op.add_column('shops', sa.Column('referral_rewarded', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.alter_column('shops', 'referral_rewarded', server_default=None)
    op.create_foreign_key('shops_referred_by_shop_id_fkey', 'shops', 'shops', ['referred_by_shop_id'], ['id'])
    op.add_column('users', sa.Column('referred_by_shop_id', sa.Integer(), nullable=True))
    op.create_foreign_key('users_referred_by_shop_id_fkey', 'users', 'shops', ['referred_by_shop_id'], ['id'])
    # the agreed features of the standard plans (an admin can change them later with /planfeatures)
    op.execute("UPDATE plans SET max_staff = 1, channel_posts_per_day = 30, promotions = true, insights = true "
               "WHERE key = 'basic'")
    op.execute("UPDATE plans SET max_staff = 3, channel_posts_per_day = 10000, promotions = true, insights = true "
               "WHERE key = 'pro'")


def downgrade() -> None:
    op.drop_constraint('users_referred_by_shop_id_fkey', 'users', type_='foreignkey')
    op.drop_column('users', 'referred_by_shop_id')
    op.drop_constraint('shops_referred_by_shop_id_fkey', 'shops', type_='foreignkey')
    op.drop_column('shops', 'referral_rewarded')
    op.drop_column('shops', 'referred_by_shop_id')
    op.drop_column('plans', 'insights')
    op.drop_column('plans', 'promotions')
    op.drop_column('plans', 'channel_posts_per_day')
    op.drop_column('plans', 'max_staff')
