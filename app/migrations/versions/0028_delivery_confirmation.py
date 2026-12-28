"""delivery confirmation: hand-over time, reminder, problem, who confirmed

Revision ID: 0028
Revises: 0027
"""

import sqlalchemy as sa
from alembic import op

revision = '0028'
down_revision = '0027'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('orders', sa.Column('handed_at', sa.DateTime(), nullable=True))
    op.add_column('orders', sa.Column('reminded_at', sa.DateTime(), nullable=True))
    op.add_column('orders', sa.Column('problem_at', sa.DateTime(), nullable=True))
    op.add_column('orders', sa.Column('escalated_at', sa.DateTime(), nullable=True))
    op.add_column('orders', sa.Column('confirmed_by', sa.String(length=8), nullable=True))
    op.create_index(op.f('ix_orders_handed_at'), 'orders', ['handed_at'], unique=False)
    op.create_index(op.f('ix_orders_problem_at'), 'orders', ['problem_at'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_orders_problem_at'), table_name='orders')
    op.drop_index(op.f('ix_orders_handed_at'), table_name='orders')
    for col in ('confirmed_by', 'escalated_at', 'problem_at', 'reminded_at', 'handed_at'):
        op.drop_column('orders', col)
