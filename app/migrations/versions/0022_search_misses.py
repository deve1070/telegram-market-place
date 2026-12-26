"""searches that found nothing

Revision ID: 0022
Revises: 0021
"""

import sqlalchemy as sa
from alembic import op

revision = '0022'
down_revision = '0021'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'search_misses',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('shop_id', sa.Integer(), nullable=True),
        sa.Column('query', sa.String(length=60), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('count', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['shop_id'], ['shops.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('uq_search_miss_shop', 'search_misses', ['shop_id', 'query', 'day'], unique=True,
                    postgresql_where=sa.text('shop_id IS NOT NULL'))
    op.create_index('uq_search_miss_all', 'search_misses', ['query', 'day'], unique=True,
                    postgresql_where=sa.text('shop_id IS NULL'))


def downgrade() -> None:
    op.drop_index('uq_search_miss_all', table_name='search_misses')
    op.drop_index('uq_search_miss_shop', table_name='search_misses')
    op.drop_table('search_misses')
