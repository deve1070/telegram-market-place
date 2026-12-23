"""messages to past buyers

Revision ID: 0013
Revises: 0012
"""

import sqlalchemy as sa
from alembic import op

revision = '0013'
down_revision = '0012'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('plans', sa.Column('broadcasts_per_week', sa.Integer(), nullable=False, server_default='0'))
    op.alter_column('plans', 'broadcasts_per_week', server_default=None)
    op.execute("UPDATE plans SET broadcasts_per_week = 1 WHERE key = 'basic'")
    op.execute("UPDATE plans SET broadcasts_per_week = 3 WHERE key = 'pro'")
    op.create_table('broadcasts',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('shop_id', sa.Integer(), nullable=False),
    sa.Column('created_by', sa.Integer(), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('product_id', sa.Integer(), nullable=True),
    sa.Column('status', sa.String(length=8), nullable=False),
    sa.Column('last_user_id', sa.Integer(), nullable=False),
    sa.Column('sent', sa.Integer(), nullable=False),
    sa.Column('failed', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('finished_at', sa.DateTime(), nullable=True),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], ),
    sa.ForeignKeyConstraint(['product_id'], ['products.id'], ),
    sa.ForeignKeyConstraint(['shop_id'], ['shops.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_broadcasts_shop_id'), 'broadcasts', ['shop_id'], unique=False)
    op.create_table('shop_opt_outs',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('shop_id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['shop_id'], ['shops.id'], ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('shop_id', 'user_id')
    )


def downgrade() -> None:
    op.drop_table('shop_opt_outs')
    op.drop_index(op.f('ix_broadcasts_shop_id'), table_name='broadcasts')
    op.drop_table('broadcasts')
    op.drop_column('plans', 'broadcasts_per_week')
