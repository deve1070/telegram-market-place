"""product vectors for search by meaning

Revision ID: 0027
Revises: 0026
"""

import sqlalchemy as sa
from alembic import op

revision = '0027'
down_revision = '0026'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('products', sa.Column('embedding', sa.LargeBinary(), nullable=True))
    op.add_column('products', sa.Column('embedded_at', sa.DateTime(), nullable=True))
    op.create_index(op.f('ix_products_embedded_at'), 'products', ['embedded_at'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_products_embedded_at'), table_name='products')
    op.drop_column('products', 'embedded_at')
    op.drop_column('products', 'embedding')
