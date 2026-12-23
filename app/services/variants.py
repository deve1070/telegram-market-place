"""Product options, variants, and descriptive details.

An option is something the buyer chooses (Size: S, M, L). A variant is one buyable combination with its own price
and stock. A product without options has exactly one variant with no option values. Variants are never deleted,
only switched off, so an order can always give its stock back to the variant it was taken from."""

from decimal import Decimal

from app.models import Product, ProductVariant

MAX_OPTIONS, MAX_VALUES = 2, 12
NAME_MAX, VALUE_MAX = 30, 30
MAX_ATTRIBUTES, ATTR_VALUE_MAX = 20, 100
CONDITIONS = ("new", "used", "refurbished")


class Invalid(ValueError):
    """`code` names the rule that failed; the API returns it as the error code."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _short_text(value, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())[:limit]  # collapse inner whitespace so "M " and "M" are the same value


def clean_options(raw) -> list[dict]:
    """[{"name": "Size", "values": ["S", "M"]}, ...] with names and values trimmed, non-empty and unique."""
    if raw is None:
        return []
    if not isinstance(raw, list) or len(raw) > MAX_OPTIONS:
        raise Invalid("options")
    out, names = [], set()
    for o in raw:
        if not isinstance(o, dict):
            raise Invalid("options")
        name = _short_text(o.get("name"), NAME_MAX)
        values = o.get("values")
        if not name or name.lower() in names or not isinstance(values, list):
            raise Invalid("options")
        clean = [_short_text(v, VALUE_MAX) for v in values]
        if not 1 <= len(clean) <= MAX_VALUES or not all(clean):
            raise Invalid("options")
        if len({v.lower() for v in clean}) != len(clean):
            raise Invalid("options")
        names.add(name.lower())
        out.append({"name": name, "values": clean})
    return out


def clean_attributes(raw) -> dict:
    """{"RAM": "8 GB", ...}: empty names or values are dropped, at most MAX_ATTRIBUTES remain."""
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise Invalid("attributes")
    out = {}
    for k, v in raw.items():
        name, value = _short_text(k, NAME_MAX), _short_text(v, ATTR_VALUE_MAX)
        if name and value:
            out[name] = value
    if len(out) > MAX_ATTRIBUTES:
        raise Invalid("attributes")
    return out


def clean_condition(raw) -> str:
    if raw not in CONDITIONS:
        raise Invalid("condition")
    return raw


def _key(option_values: dict) -> tuple:
    return tuple(sorted(option_values.items()))


def set_variants(product: Product, options: list[dict], rows: list[dict]) -> None:
    """Make the product's variants exactly `rows`. Each row is {"values", "price", "stock", "sku", "active"} with
    price and stock already validated. `options` must come from clean_options.

    A row whose combination already exists updates that variant (keeping its id, which carts and orders refer to).
    Variants not in `rows` are switched off. At least one row must be active."""
    if not rows:
        raise Invalid("variants")
    allowed = {o["name"]: o["values"] for o in options}
    seen = set()
    for r in rows:
        vals = r["values"]
        if not isinstance(vals, dict) or set(vals) != set(allowed):
            raise Invalid("variant_values")
        if any(vals[n] not in allowed[n] for n in vals):
            raise Invalid("variant_values")
        if _key(vals) in seen:
            raise Invalid("variant_duplicate")
        seen.add(_key(vals))
    if not any(r["active"] for r in rows):
        raise Invalid("variant_none_active")
    if any(r.get("compare_at") is not None and r["compare_at"] <= r["price"] for r in rows):
        raise Invalid("compare_at")  # a sale's earlier price must be above the price

    existing = {_key(v.option_values): v for v in product.variants}
    kept = []
    for pos, r in enumerate(rows):
        v = existing.pop(_key(r["values"]), None)
        if v is None:
            v = ProductVariant(option_values=dict(r["values"]))
            product.variants.append(v)
        v.price, v.stock, v.sku, v.active, v.position = (
            r["price"],
            r["stock"],
            r["sku"],
            r["active"],
            pos,
        )
        v.compare_at_price = r.get("compare_at")
        kept.append(v)
    for pos, v in enumerate(existing.values(), start=len(kept)):  # removed from the table: switched off, kept
        v.active, v.position = False, pos
    product.variants.sort(key=lambda v: v.position)  # the loaded list follows the new order without a reload
    product.options = options


def set_single(product: Product, price: Decimal, stock: int, sku: str = "") -> None:
    """A product without options: one variant carries its price and stock."""
    set_variants(
        product, [], [{"values": {}, "price": price, "stock": stock, "sku": sku, "active": True}]
    )


def buyable(product: Product) -> list[ProductVariant]:
    return [v for v in product.active_variants if v.stock > 0]
