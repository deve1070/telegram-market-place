"""product search text with trigram indexes

Revision ID: 0021
Revises: 0020
"""

import sqlalchemy as sa
from alembic import op

from app.core import searchtext

revision = '0021'
down_revision = '0020'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.add_column('products', sa.Column('search_head', sa.Text(), nullable=False, server_default=''))
    op.add_column('products', sa.Column('search_body', sa.Text(), nullable=False, server_default=''))

    conn = op.get_bind()
    cats = {r.id: [r.name_en, r.name_am] for r in conn.execute(sa.text("SELECT id, name_en, name_am FROM categories"))}
    rows = conn.execute(sa.text(
        "SELECT id, title, brand, category_id, description, attributes, options FROM products")).all()
    for r in rows:
        conn.execute(
            sa.text("UPDATE products SET search_head = :h, search_body = :b WHERE id = :id"),
            {"id": r.id,
             "h": searchtext.product_head(r.title or "", r.brand or "", cats.get(r.category_id, [])),
             "b": searchtext.product_body(r.description or "", r.attributes or {}, r.options or [])},
        )

    op.create_index('ix_products_search_head', 'products', ['search_head'], unique=False,
                    postgresql_using='gin', postgresql_ops={'search_head': 'gin_trgm_ops'})
    op.create_index('ix_products_search_body', 'products', ['search_body'], unique=False,
                    postgresql_using='gin', postgresql_ops={'search_body': 'gin_trgm_ops'})


def downgrade() -> None:
    op.drop_index('ix_products_search_body', table_name='products')
    op.drop_index('ix_products_search_head', table_name='products')
    op.drop_column('products', 'search_body')
    op.drop_column('products', 'search_head')
