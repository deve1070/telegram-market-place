"""Distance-based delivery fees: base fee + fee per started km of straight-line distance from the shop's pickup pin
to the buyer's pin. Straight-line is shorter than the road; sellers set the per-km rate with that in mind."""

import math
from decimal import Decimal

from app.models import Shop

EARTH_KM = 6371.0


class TooFar(Exception):
    def __init__(self, km: int, max_km: int):
        super().__init__(f"{km} km > {max_km} km")
        self.km, self.max_km = km, max_km


def enabled(shop: Shop) -> bool:
    return shop.pickup_lat is not None and shop.pickup_lng is not None and shop.km_fee is not None


def km_between(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance (haversine)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_KM * math.asin(math.sqrt(a))


def quote(shop: Shop, lat: float | None, lng: float | None) -> tuple[int, Decimal] | None:
    """(started km, fee) for a buyer pin, or None when distance pricing doesn't apply (not set up, or no pin).
    TooFar beyond the shop's maximum distance."""
    if not enabled(shop) or lat is None or lng is None:
        return None
    km = max(1, math.ceil(km_between(shop.pickup_lat, shop.pickup_lng, lat, lng)))
    if shop.km_max is not None and km > shop.km_max:
        raise TooFar(km, shop.km_max)
    return km, (Decimal(shop.km_base_fee or 0) + Decimal(shop.km_fee) * km).quantize(Decimal("0.01"))
