"""Product photos: up to MAX_PHOTOS per product, kept in display order. Position 0 is the cover shown in lists."""

from app.models import Product, ProductPhoto

MAX_PHOTOS = 8


class TooManyPhotos(Exception):
    pass


def _renumber(product: Product) -> None:
    for i, ph in enumerate(product.photos):
        ph.position = i


def add(product: Product, file_id: str) -> ProductPhoto:
    if len(product.photos) >= MAX_PHOTOS:
        raise TooManyPhotos()
    ph = ProductPhoto(file_id=file_id, position=len(product.photos))
    product.photos.append(ph)
    return ph


def remove(product: Product, photo_id: int) -> bool:
    ph = next((x for x in product.photos if x.id == photo_id), None)
    if ph is None:
        return False
    product.photos.remove(ph)  # delete-orphan cascade deletes the row
    _renumber(product)
    return True


def set_order(product: Product, photo_ids: list[int]) -> bool:
    """Reorder to exactly `photo_ids` (every photo of the product, each once). Returns False if they don't match."""
    if sorted(photo_ids) != sorted(x.id for x in product.photos):
        return False
    rank = {pid: i for i, pid in enumerate(photo_ids)}
    product.photos.sort(key=lambda x: rank[x.id])
    _renumber(product)
    return True
