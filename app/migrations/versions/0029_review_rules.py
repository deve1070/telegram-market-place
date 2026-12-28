"""shop ratings: hide reviews by the shop's own people, count one vote per buyer

Hides reviews whose buyer is a member of the reviewed shop, or whose order used a phone the shop is known by (the
shop's phone, a member's phone, a wallet account number). Then recomputes every shop's rating from each buyer's
newest visible review.

Revision ID: 0029
Revises: 0028
"""

import sqlalchemy as sa
from alembic import op

from app.core.utils import norm_phone

revision = '0029'
down_revision = '0028'
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    conn.execute(sa.text(
        "UPDATE reviews r SET status = 'hidden' FROM shop_members m "
        "WHERE m.shop_id = r.shop_id AND m.user_id = r.buyer_id AND r.status = 'visible'"
    ))

    phones: dict[int, set[str]] = {}
    for shop_id, raw in conn.execute(sa.text(
        "SELECT id, phone FROM shops "
        "UNION ALL SELECT m.shop_id, u.phone FROM shop_members m JOIN users u ON u.id = m.user_id "
        "UNION ALL SELECT shop_id, account_number FROM shop_payment_accounts"
    )):
        p = norm_phone(raw) if raw else None
        if p:
            phones.setdefault(shop_id, set()).add(p)
    hide = [
        rid for rid, shop_id, raw in conn.execute(sa.text(
            "SELECT r.id, r.shop_id, o.phone FROM reviews r JOIN orders o ON o.id = r.order_id "
            "WHERE r.status = 'visible'"
        ))
        if raw and norm_phone(raw) in phones.get(shop_id, ())
    ]
    if hide:
        conn.execute(sa.text("UPDATE reviews SET status = 'hidden' WHERE id = ANY(:ids)"), {"ids": hide})

    conn.execute(sa.text(
        "UPDATE shops s SET rating_avg = COALESCE(v.avg, 0), rating_count = COALESCE(v.n, 0) "
        "FROM (SELECT sh.id, ROUND(AVG(l.rating), 2) AS avg, COUNT(l.rating) AS n FROM shops sh "
        "      LEFT JOIN (SELECT DISTINCT ON (buyer_id, shop_id) shop_id, rating FROM reviews "
        "                 WHERE status = 'visible' ORDER BY buyer_id, shop_id, id DESC) l ON l.shop_id = sh.id "
        "      GROUP BY sh.id) v "
        "WHERE v.id = s.id"
    ))


def downgrade() -> None:
    # The hidden reviews can't be told apart from ones an admin hid, so they stay hidden.
    pass
