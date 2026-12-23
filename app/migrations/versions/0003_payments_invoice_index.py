"""payments.invoice_id index on databases created before migrations

Revision ID: 0003
Revises: 0002

Databases from before migrations got payments.invoice_id from a hand-written ALTER, without the index the model
declares. New databases already have it from the baseline, hence IF NOT EXISTS.
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE INDEX IF NOT EXISTS ix_payments_invoice_id ON payments (invoice_id)")


def downgrade() -> None:
    pass  # the index belongs to the baseline schema
