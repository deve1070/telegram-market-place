"""shop members

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('shop_members',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('shop_id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('role', sa.String(length=8), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['shop_id'], ['shops.id'], ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('user_id')
    )
    op.create_index(op.f('ix_shop_members_shop_id'), 'shop_members', ['shop_id'], unique=False)
    op.create_table('staff_invites',
    sa.Column('token', sa.String(length=32), nullable=False),
    sa.Column('shop_id', sa.Integer(), nullable=False),
    sa.Column('expires_at', sa.DateTime(), nullable=False),
    sa.Column('used_by', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['shop_id'], ['shops.id'], ),
    sa.ForeignKeyConstraint(['used_by'], ['users.id'], ),
    sa.PrimaryKeyConstraint('token')
    )
    op.create_index(op.f('ix_staff_invites_shop_id'), 'staff_invites', ['shop_id'], unique=False)
    # every existing shop's owner becomes its first member
    op.execute(
        "INSERT INTO shop_members (shop_id, user_id, role, created_at) "
        "SELECT DISTINCT ON (owner_id) id, owner_id, 'owner', now() FROM shops ORDER BY owner_id, id "
        "ON CONFLICT (user_id) DO NOTHING"
    )


def downgrade() -> None:
    op.drop_index(op.f('ix_staff_invites_shop_id'), table_name='staff_invites')
    op.drop_table('staff_invites')
    op.drop_index(op.f('ix_shop_members_shop_id'), table_name='shop_members')
    op.drop_table('shop_members')
