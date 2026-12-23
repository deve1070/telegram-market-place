"""creator codes

Revision ID: 0015
Revises: 0014
"""

import sqlalchemy as sa
from alembic import op

revision = '0015'
down_revision = '0014'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('discount_codes', sa.Column('partner', sa.String(length=60), nullable=False, server_default=''))
    op.alter_column('discount_codes', 'partner', server_default=None)
    op.add_column('discount_codes', sa.Column('commission_percent', sa.Numeric(precision=5, scale=2), nullable=True))
    op.add_column('discount_codes', sa.Column('commission_paid', sa.Numeric(precision=12, scale=2), nullable=False,
                                              server_default='0'))
    op.alter_column('discount_codes', 'commission_paid', server_default=None)
    op.add_column('discount_codes', sa.Column('partner_token', sa.String(length=32), nullable=True))
    op.create_unique_constraint('discount_codes_partner_token_key', 'discount_codes', ['partner_token'])


def downgrade() -> None:
    op.drop_constraint('discount_codes_partner_token_key', 'discount_codes', type_='unique')
    op.drop_column('discount_codes', 'partner_token')
    op.drop_column('discount_codes', 'commission_paid')
    op.drop_column('discount_codes', 'commission_percent')
    op.drop_column('discount_codes', 'partner')
