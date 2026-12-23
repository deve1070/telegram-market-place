"""featured placement

Revision ID: 0018
Revises: 0017
"""

import sqlalchemy as sa
from alembic import op

revision = '0018'
down_revision = '0017'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('shops', sa.Column('featured_until', sa.DateTime(), nullable=True))
    op.add_column('subscription_invoices',
                  sa.Column('kind', sa.String(length=8), nullable=False, server_default='plan'))


def downgrade() -> None:
    op.drop_column('subscription_invoices', 'kind')
    op.drop_column('shops', 'featured_until')
