"""Building test data the way the app does: every product has at least one variant holding its price and stock."""

from decimal import Decimal


def make_product(price, stock=1, **kw):
    """A product without options: its single variant carries `price` and `stock`."""
    from app.models import Product
    from app.services import variants

    p = Product(options=[], attributes={}, variants=[], photos=kw.pop("photos", []), **kw)
    variants.set_single(p, Decimal(str(price)), stock)
    return p
