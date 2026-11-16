"""A shop's public profile: links to the seller's other pages, and figures shown to buyers.

Sellers give a username per site, never a whole address. The link is always built here from a fixed site address, so a
shop page can only ever send buyers to that seller's page on one of these sites."""

import re

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Order, Shop

LINK_SITES = {  # kind -> (address the username goes into, the site's own host names a pasted link may use)
    "telegram": ("https://t.me/{}", ("t.me", "telegram.me")),
    "instagram": ("https://instagram.com/{}", ("instagram.com", "www.instagram.com")),
    "tiktok": ("https://www.tiktok.com/@{}", ("tiktok.com", "www.tiktok.com")),
    "facebook": ("https://facebook.com/{}", ("facebook.com", "www.facebook.com", "m.facebook.com")),
}
_HANDLE = re.compile(r"^[A-Za-z0-9._]{2,60}$")


class Invalid(ValueError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def clean_handle(kind: str, raw) -> str:
    """"@my_shop", "my_shop" or a pasted "https://t.me/my_shop" all give "my_shop". "" removes the link."""
    if not isinstance(raw, str):
        raise Invalid("links")
    text = raw.strip()
    m = re.match(r"^(?:https?://)?([^/\s]+)/(.+)$", text)
    if m:
        if m.group(1).lower() not in LINK_SITES[kind][1]:
            raise Invalid("links")  # a link to somewhere else
        text = m.group(2).split("?")[0].strip("/")
    text = text.lstrip("@")
    if text and not _HANDLE.match(text):
        raise Invalid("links")
    return text


def clean_links(raw) -> dict:
    if not isinstance(raw, dict) or set(raw) - set(LINK_SITES):
        raise Invalid("links")
    out = {k: clean_handle(k, v) for k, v in raw.items()}
    return {k: v for k, v in out.items() if v}


def link_urls(shop: Shop) -> list[tuple[str, str]]:
    """[(kind, url)] in a fixed order."""
    return [
        (k, LINK_SITES[k][0].format(h))
        for k in LINK_SITES
        if (h := (shop.links or {}).get(k))
    ]


async def delivered_count(session: AsyncSession, shop_id: int) -> int:
    return await session.scalar(
        select(func.count()).select_from(Order).where(Order.shop_id == shop_id, Order.status == "delivered")
    )
