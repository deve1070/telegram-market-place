from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    event,
    inspect,
    BigInteger,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from app.core import searchtext
from app.core.db import Base


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(128), default="")
    phone: Mapped[str | None] = mapped_column(String(20))
    language: Mapped[str | None] = mapped_column(String(5))  # None = not chosen yet
    current_shop_id: Mapped[int | None] = mapped_column(
        default=None
    )  # storefront context
    reminders_off: Mapped[bool] = mapped_column(default=False)  # no "items left in your cart" reminders
    # opened a seller's referral link; copied to the shop they register
    referred_by_shop_id: Mapped[int | None] = mapped_column(ForeignKey("shops.id"), default=None)
    cart_updated_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)  # naive UTC
    cart_reminded: Mapped[bool] = mapped_column(default=False)  # reminded since the cart last changed
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Shop(Base):
    __tablename__ = "shops"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    slug: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text, default="")
    phone: Mapped[str] = mapped_column(String(20))
    city: Mapped[str] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(
        String(12), default="pending"
    )  # pending|active|rejected|suspended
    verified: Mapped[bool] = mapped_column(default=False)
    accept_cod: Mapped[bool] = mapped_column(default=True)
    rating_avg: Mapped[Decimal] = mapped_column(
        Numeric(3, 2), default=0
    )  # denormalised from reviews
    rating_count: Mapped[int] = mapped_column(default=0)
    plan_key: Mapped[str] = mapped_column(String(12), default="free")
    plan_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime, default=None
    )  # naive UTC
    plan_reminded: Mapped[bool] = mapped_column(default=False)
    featured_until: Mapped[datetime | None] = mapped_column(DateTime, default=None)  # bought featured placement
    # listed on the advert site; on for new shops, the owner can switch it off (Share my shop link)
    on_website: Mapped[bool] = mapped_column(default=True, server_default=text("true"))
    # public profile: pictures are Telegram file_ids like product photos
    logo_file_id: Mapped[str | None] = mapped_column(String(255), default=None)
    cover_file_id: Mapped[str | None] = mapped_column(String(255), default=None)
    address: Mapped[str] = mapped_column(String(200), default="")  # pickup / shop address
    hours: Mapped[str] = mapped_column(String(120), default="")  # opening hours, free text
    policy: Mapped[str] = mapped_column(Text, default="")  # delivery and returns note
    links: Mapped[dict] = mapped_column(JSONB, default=dict)  # {"telegram": "handle", ...}, see services.shop_profile
    free_delivery_over: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), default=None)  # after discount
    low_stock_at: Mapped[int] = mapped_column(default=2)  # members are told when a variant's stock falls to this
    referred_by_shop_id: Mapped[int | None] = mapped_column(ForeignKey("shops.id"), default=None)
    referral_rewarded: Mapped[bool] = mapped_column(default=False)  # its referrer got the reward (first paid plan)
    # distance-based delivery: used for buyers who share a pin, when the pickup pin and the per-km fee are set
    pickup_lat: Mapped[float | None] = mapped_column(Float, default=None)
    pickup_lng: Mapped[float | None] = mapped_column(Float, default=None)
    km_base_fee: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), default=None)
    km_fee: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), default=None)  # per started km, straight line
    km_max: Mapped[int | None] = mapped_column(default=None)  # beyond this the shop doesn't deliver
    # "invite a friend": the friend's first order and the inviter's next one get this off; None = not offered
    friend_reward_kind: Mapped[str | None] = mapped_column(String(8), default=None)  # percent | fixed
    friend_reward_value: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class ShopMember(Base):
    """A person who works for a shop. The owner (who registered it) has role "owner"; invited helpers are "staff".
    A user belongs to at most one shop."""

    __tablename__ = "shop_members"
    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    role: Mapped[str] = mapped_column(String(8))  # owner | staff
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )


class StaffInvite(Base):
    """A one-time link the owner sends to a helper (t.me/<bot>?start=staff_<token>) or to a courier
    (?start=courier_<token>). role says which; a token only works with its own link."""

    __tablename__ = "staff_invites"
    token: Mapped[str] = mapped_column(String(32), primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), index=True)
    role: Mapped[str] = mapped_column(String(8), default="staff", server_default="staff")  # staff | courier
    expires_at: Mapped[datetime] = mapped_column(DateTime)  # naive UTC
    used_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), default=None)


class ShopCourier(Base):
    """A delivery person on a shop's list. Not a shop member: couriers see only the orders offered to them, and one
    person can be a courier for several shops. available=False pauses offers ("I'm off today")."""

    __tablename__ = "shop_couriers"
    __table_args__ = (UniqueConstraint("shop_id", "user_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    available: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )


class CourierOffer(Base):
    """One offer message sent to one courier for one order, kept so it can be edited when the order is taken,
    cancelled or offered again."""

    __tablename__ = "courier_offers"
    __table_args__ = (UniqueConstraint("order_id", "user_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    chat_id: Mapped[int] = mapped_column(BigInteger)
    message_id: Mapped[int] = mapped_column(BigInteger)


class ShopChannel(Base):
    """The seller's Telegram channel, linked when the owner adds the bot there as an admin. One per shop."""

    __tablename__ = "shop_channels"
    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), unique=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    title: Mapped[str] = mapped_column(String(128), default="")
    username: Mapped[str | None] = mapped_column(String(64), default=None)  # public channels only
    linked_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )


class ChannelPost(Base):
    """A product post the bot made in a seller's channel. `signature` is a hash of what the post shows, so the sync
    loop can tell when the product changed and the post needs editing."""

    __tablename__ = "channel_posts"
    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    chat_id: Mapped[int] = mapped_column(BigInteger)
    message_id: Mapped[int]
    has_photo: Mapped[bool] = mapped_column(default=True)  # photo post (caption) or text post
    signature: Mapped[str] = mapped_column(String(40))
    active: Mapped[bool] = mapped_column(default=True)  # False once deleted in the channel or the channel unlinked
    posted_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )


class Thread(Base):
    """A buyer's conversation with one shop through the bot ("Ask the seller"). One per buyer and shop; it remembers
    the product asked about last. Neither side sees the other's phone or username."""

    __tablename__ = "threads"
    __table_args__ = (UniqueConstraint("shop_id", "buyer_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), index=True)
    buyer_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id"), default=None)
    blocked: Mapped[bool] = mapped_column(default=False)  # the shop stopped this buyer's questions
    last_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )


class ThreadMessage(Base):
    __tablename__ = "thread_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    thread_id: Mapped[int] = mapped_column(ForeignKey("threads.id"), index=True)
    from_shop: Mapped[bool]  # False = the buyer wrote it
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )


class DiscountCode(Base):
    """A code buyers enter at checkout: a percent or a fixed amount off the items (not the delivery fee)."""

    __tablename__ = "discount_codes"
    __table_args__ = (UniqueConstraint("shop_id", "code"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), index=True)
    code: Mapped[str] = mapped_column(String(20))  # stored upper-case; buyers may type any case
    kind: Mapped[str] = mapped_column(String(8))  # percent | fixed
    value: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    min_subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    max_uses: Mapped[int | None] = mapped_column(default=None)  # None = unlimited
    used: Mapped[int] = mapped_column(default=0)  # placed orders using it (a cancelled order gives its use back)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)  # naive UTC
    active: Mapped[bool] = mapped_column(default=True)
    # a personal code (invite a friend): only this buyer can use it, and the seller's code list leaves it out
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), default=None)
    # a creator's code: who promotes it, their commission on delivered sales, what the shop has paid them so far, and
    # the token of their read-only page /k/<token>
    partner: Mapped[str] = mapped_column(String(60), default="")
    commission_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), default=None)
    commission_paid: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    partner_token: Mapped[str | None] = mapped_column(String(32), unique=True, default=None)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )


class FriendInvite(Base):
    """A buyer's personal "invite a friend" link for one shop: /start f_<token>."""

    __tablename__ = "friend_invites"
    __table_args__ = (UniqueConstraint("shop_id", "user_id"),)
    token: Mapped[str] = mapped_column(String(16), primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))


class QuantityDeal(Base):
    """"Buy `min_qty` or more items, get `percent` off the items." A shop has up to 3 tiers; the highest tier the
    cart's item count reaches applies."""

    __tablename__ = "quantity_deals"
    __table_args__ = (UniqueConstraint("shop_id", "min_qty"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id", ondelete="CASCADE"), index=True)
    min_qty: Mapped[int]
    percent: Mapped[int]


class FriendReferral(Base):
    """A new customer came to a shop through a buyer's invite. When the friend's first order there is delivered,
    the inviter gets a personal code and `rewarded_order_id` records which order earned it."""

    __tablename__ = "friend_referrals"
    __table_args__ = (UniqueConstraint("shop_id", "friend_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"))
    friend_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    inviter_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    friend_code_id: Mapped[int] = mapped_column(ForeignKey("discount_codes.id"))
    inviter_code_id: Mapped[int | None] = mapped_column(ForeignKey("discount_codes.id"), default=None)
    rewarded_order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), default=None)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )


class StockAlert(Base):
    """A buyer asked to be told when a sold-out variant has stock again. Deleted once they are told."""

    __tablename__ = "stock_alerts"
    __table_args__ = (UniqueConstraint("user_id", "variant_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    variant_id: Mapped[int] = mapped_column(ForeignKey("product_variants.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )


class CodBlock(Base):
    """A buyer refused a cash-on-delivery order from this shop: until the shop removes this row, that buyer must pay
    first there. It applies only in the shop that recorded it."""

    __tablename__ = "cod_blocks"
    __table_args__ = (UniqueConstraint("shop_id", "buyer_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"))
    buyer_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))  # the refused order
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )


class Broadcast(Base):
    """A shop's message to its past buyers (at least one delivered order, not opted out). The background loop sends
    it in batches; `last_user_id` is how far it got (recipients go in user id order)."""

    __tablename__ = "broadcasts"
    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    text: Mapped[str] = mapped_column(Text)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id"), default=None)
    status: Mapped[str] = mapped_column(String(8), default="queued")  # queued | done
    last_user_id: Mapped[int] = mapped_column(default=0)
    sent: Mapped[int] = mapped_column(default=0)
    failed: Mapped[int] = mapped_column(default=0)  # blocked the bot, deleted their account
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)


class ShopOptOut(Base):
    """A buyer stopped a shop's messages to past buyers."""

    __tablename__ = "shop_opt_outs"
    __table_args__ = (UniqueConstraint("shop_id", "user_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))


class Category(Base):
    __tablename__ = "categories"
    id: Mapped[int] = mapped_column(primary_key=True)
    name_en: Mapped[str] = mapped_column(String(60))
    name_am: Mapped[str] = mapped_column(String(60))


class Product(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), index=True)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"))
    title: Mapped[str] = mapped_column(String(150))
    description: Mapped[str] = mapped_column(Text, default="")
    brand: Mapped[str] = mapped_column(String(60), default="")
    condition: Mapped[str] = mapped_column(String(12), default="new")  # new | used | refurbished
    # what the buyer chooses between, e.g. [{"name": "Size", "values": ["S", "M"]}]; [] = no choices (one variant)
    options: Mapped[list] = mapped_column(JSONB, default=list)
    attributes: Mapped[dict] = mapped_column(JSONB, default=dict)  # descriptive details, e.g. {"RAM": "8 GB"}
    status: Mapped[str] = mapped_column(String(10), default="active")  # active|hidden
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    views: Mapped[int] = mapped_column(default=0)  # times buyers opened it (chat card or app page)
    views_at_summary: Mapped[int] = mapped_column(default=0)  # `views` when the last weekly summary was made
    # a flash sale: when this passes, every variant's old price (compare_at_price) becomes its price again
    sale_ends_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)  # naive UTC
    # what search matches (app/core/searchtext.py), filled by _fill_search_text on every save:
    # head = title, brand, category names; body = description, details, option values
    search_head: Mapped[str] = mapped_column(Text, default="", server_default="")
    search_body: Mapped[str] = mapped_column(Text, default="", server_default="")
    # meaning of the product: 1,024 float32 numbers of length 1 as raw bytes (app/services/embeddings.py); cleared
    # with the search text when a searched field changes, filled again within a minute by semantic.embed_pending
    embedding: Mapped[bytes | None] = mapped_column(LargeBinary, default=None)
    embedded_at: Mapped[datetime | None] = mapped_column(DateTime, default=None, index=True)  # naive UTC
    # loaded together with the product (one extra query per batch), in display order; the first one is the cover
    photos: Mapped[list["ProductPhoto"]] = relationship(
        lazy="selectin",
        cascade="all, delete-orphan",
        order_by="(ProductPhoto.position, ProductPhoto.id)",
    )
    # every product has at least one variant: price and stock live there. Switched-off variants stay in this list.
    variants: Mapped[list["ProductVariant"]] = relationship(
        lazy="selectin",
        cascade="all, delete-orphan",
        order_by="(ProductVariant.position, ProductVariant.id)",
        back_populates="product",
    )

    @property
    def active_variants(self) -> list["ProductVariant"]:
        return [v for v in self.variants if v.active]

    @property
    def price_from(self) -> Decimal:
        """Lowest price a buyer can pay: of the variants in stock, or of all active ones when everything is sold out."""
        pool = [v for v in self.active_variants if v.stock > 0] or self.active_variants
        return min((v.price for v in pool), default=Decimal(0))

    @property
    def price_varies(self) -> bool:
        return len({v.price for v in self.active_variants}) > 1

    @property
    def total_stock(self) -> int:
        return sum(v.stock for v in self.active_variants)

    @property
    def compare_from(self) -> Decimal | None:
        """The crossed-out earlier price to show next to price_from: the old price of the variant that price_from
        comes from, when that variant is on sale."""
        pool = [v for v in self.active_variants if v.stock > 0] or self.active_variants
        cheapest = min(pool, key=lambda v: v.price, default=None)
        if cheapest and cheapest.compare_at_price and cheapest.compare_at_price > cheapest.price:
            return cheapest.compare_at_price
        return None


Index("ix_products_search_head", Product.search_head, postgresql_using="gin",
      postgresql_ops={"search_head": "gin_trgm_ops"})
Index("ix_products_search_body", Product.search_body, postgresql_using="gin",
      postgresql_ops={"search_body": "gin_trgm_ops"})


class ProductEvent(Base):
    """A buyer viewed a product or put it in the cart (app/services/events.py). Orders are not repeated here: they
    are in orders and order_items. The history later recommendations learn from. After events.PERSONAL_DAYS the
    buyer is removed (user_id None) and `visit` groups that buyer's events of one day under a random number."""

    __tablename__ = "product_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    visit: Mapped[int | None] = mapped_column(BigInteger, default=None)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(8))  # view | cart
    created_at: Mapped[datetime] = mapped_column(DateTime, index=True)  # naive UTC


class SearchMiss(Base):
    """A buyer search that found nothing, counted per day: shop_id is the shop searched, None for all shops.
    No buyer is recorded. Shown in the seller's weekly summary; rows older than search.MISS_DAYS are deleted."""

    __tablename__ = "search_misses"
    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int | None] = mapped_column(ForeignKey("shops.id"), default=None)
    query: Mapped[str] = mapped_column(String(60))
    day: Mapped[date] = mapped_column(Date)
    count: Mapped[int] = mapped_column(default=1)
    __table_args__ = (
        Index("uq_search_miss_shop", "shop_id", "query", "day", unique=True,
              postgresql_where=text("shop_id IS NOT NULL")),
        Index("uq_search_miss_all", "query", "day", unique=True, postgresql_where=text("shop_id IS NULL")),
    )


class ProductVariant(Base):
    """One buyable version of a product: a value for each of the product's options (none for a product without
    options), with its own price and stock. Never deleted once created, only switched off, so orders keep a valid
    variant to restore stock to."""

    __tablename__ = "product_variants"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), index=True
    )
    option_values: Mapped[dict] = mapped_column(JSONB, default=dict)  # option name -> value; {} = the only variant
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    # sale: the earlier price, shown crossed out next to `price`; only meaningful when above it
    compare_at_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), default=None)
    stock: Mapped[int] = mapped_column(default=0)
    sku: Mapped[str] = mapped_column(String(40), default="")  # the seller's own item code, optional
    position: Mapped[int] = mapped_column(default=0)
    active: Mapped[bool] = mapped_column(default=True)
    low_alerted: Mapped[bool] = mapped_column(default=False)  # members were told it's low; reset when restocked
    product: Mapped["Product"] = relationship(back_populates="variants", lazy="joined")

    @property
    def label(self) -> str:
        """"M / Red", in the order of the product's options; "" for a product without options."""
        names = [o["name"] for o in (self.product.options or [])]
        return " / ".join(str(self.option_values[n]) for n in names if n in self.option_values)


class ProductPhoto(Base):
    """One picture of a product. `file_id` is the Telegram file_id, so no separate file hosting is needed."""

    __tablename__ = "product_photos"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), index=True
    )
    file_id: Mapped[str] = mapped_column(String(255))
    position: Mapped[int] = mapped_column(default=0)  # 0 = cover


class CartItem(Base):
    __tablename__ = "cart_items"
    __table_args__ = (UniqueConstraint("user_id", "variant_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    variant_id: Mapped[int] = mapped_column(ForeignKey("product_variants.id"))
    qty: Mapped[int] = mapped_column(default=1)


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(12), unique=True, index=True)
    buyer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), index=True)
    phone: Mapped[str] = mapped_column(String(20))
    address_text: Mapped[str] = mapped_column(Text, default="")
    lat: Mapped[float | None] = mapped_column(Float)
    lng: Mapped[float | None] = mapped_column(Float)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    delivery_fee: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2))  # subtotal - deal_discount - discount + delivery_fee
    deal_discount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)  # the quantity deal's part
    deal_percent: Mapped[int | None] = mapped_column(default=None)  # snapshot of the tier reached
    discount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)  # the discount code's part
    discount_code: Mapped[str | None] = mapped_column(String(20), default=None)  # snapshot of the code used
    payment_method: Mapped[str] = mapped_column(
        String(12), default="cod"
    )  # cod | provider key
    payment_status: Mapped[str] = mapped_column(
        String(10), default="unpaid"
    )  # unpaid|awaiting|review|paid|disputed|expired
    payment_account_id: Mapped[int | None] = mapped_column(default=None)
    payment_deadline: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    delivery_zone: Mapped[str | None] = mapped_column(
        String(60), default=None
    )  # snapshot of the zone name
    # awaiting_payment|placed|accepted|packed|shipped|handed_over|problem|delivered|cancelled|refused
    status: Mapped[str] = mapped_column(String(16), default="placed")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )  # naive UTC
    # a courier's page /c/<token>: no login, so the token is long and random and stops working when it expires or
    # the order is delivered or cancelled
    courier_token: Mapped[str | None] = mapped_column(String(32), unique=True, default=None)
    courier_expires_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    # the shop's courier who accepted the offer (see services.dispatch); set once, under a row lock
    courier_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), default=None)
    # when offers went out to the shop's couriers; cleared when one accepts or the seller is told nobody did
    courier_offered_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    # delivery confirmation (docs/dev_plans/delivery_confirmation.md), all naive UTC:
    # when the seller or courier reported the delivery, starting the buyer's time to confirm or object
    handed_at: Mapped[datetime | None] = mapped_column(DateTime, default=None, index=True)
    reminded_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)  # the buyer's one reminder
    problem_at: Mapped[datetime | None] = mapped_column(DateTime, default=None, index=True)  # "not received"
    escalated_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)  # admins told of the problem
    confirmed_by: Mapped[str | None] = mapped_column(String(8), default=None)  # buyer | auto | admin


class OrderItem(Base):
    __tablename__ = "order_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    variant_id: Mapped[int] = mapped_column(ForeignKey("product_variants.id"))
    title: Mapped[str] = mapped_column(String(150))  # snapshot
    variant_label: Mapped[str] = mapped_column(String(80), default="")  # snapshot, e.g. "M / Red"
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2))  # snapshot
    qty: Mapped[int]


class ShopPaymentAccount(Base):
    """Where buyers pay a seller directly (bank account or wallet phone)."""

    __tablename__ = "shop_payment_accounts"
    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), index=True)
    provider: Mapped[str] = mapped_column(
        String(12)
    )  # key in app.payments.base.PROVIDERS
    label: Mapped[str] = mapped_column(
        String(60), default=""
    )  # bank name for provider "other"
    account_number: Mapped[str] = mapped_column(String(30))
    holder_name: Mapped[str] = mapped_column(String(100))
    active: Mapped[bool] = mapped_column(default=True)


class Payment(Base):
    """One payment-proof attempt for an order. A (provider, reference) may be used ONCE platform-wide."""

    __tablename__ = "payments"
    __table_args__ = (
        Index(
            "uq_payment_ref_active",
            "provider",
            "reference",
            unique=True,
            postgresql_where=text("status <> 'rejected'"),
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), index=True)
    invoice_id: Mapped[int | None] = mapped_column(
        default=None, index=True
    )  # set for plan payments
    provider: Mapped[str] = mapped_column(String(12))
    reference: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(
        String(16)
    )  # verified | pending_seller | seller_confirmed | admin_approved | rejected
    verified_by: Mapped[str | None] = mapped_column(String(8))  # auto | seller | admin
    reason: Mapped[str | None] = mapped_column(
        String(120)
    )  # reject reason / why auto-check was inconclusive
    amount_verified: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    receipt: Mapped[dict | None] = mapped_column(
        JSONB
    )  # parsed receipt snapshot = dispute evidence
    screenshot_file_id: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )


class DeliveryZone(Base):
    """A seller-defined delivery area with a flat fee (0 = free / pickup)."""

    __tablename__ = "delivery_zones"
    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), index=True)
    name: Mapped[str] = mapped_column(String(60))
    fee: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    active: Mapped[bool] = mapped_column(default=True)


class Review(Base):
    """One verified-purchase review per delivered order."""

    __tablename__ = "reviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), unique=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), index=True)
    buyer_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    rating: Mapped[int]
    comment: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(8), default="visible"
    )  # visible | hidden (admin moderation)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )


class Plan(Base):
    __tablename__ = "plans"
    key: Mapped[str] = mapped_column(String(12), primary_key=True)
    name: Mapped[str] = mapped_column(String(30))
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)  # ETB per 30 days
    max_products: Mapped[int] = mapped_column(default=10)
    featured: Mapped[bool] = mapped_column(
        default=False
    )  # listed first in the shop directory
    max_staff: Mapped[int] = mapped_column(default=0)  # helpers besides the owner
    channel_posts_per_day: Mapped[int] = mapped_column(default=3)  # in any 24 hours
    promotions: Mapped[bool] = mapped_column(default=False)  # discount codes and sale prices
    insights: Mapped[bool] = mapped_column(default=False)  # low-stock alerts, weekly summary, order export
    broadcasts_per_week: Mapped[int] = mapped_column(default=0)  # messages to past buyers in any 7 days


class SubscriptionInvoice(Base):
    """A seller's request to buy a plan, or featured placement on its own (kind "boost", plan_key ""): where to
    pay, how much. Proofs are stored in `payments` (invoice_id)."""

    __tablename__ = "subscription_invoices"
    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), index=True)
    kind: Mapped[str] = mapped_column(String(8), default="plan")  # plan | boost
    plan_key: Mapped[str] = mapped_column(String(12))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    days: Mapped[int] = mapped_column(default=30)
    provider: Mapped[str] = mapped_column(String(12))
    label: Mapped[str] = mapped_column(String(60), default="")
    account_number: Mapped[str] = mapped_column(String(30))
    holder_name: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(
        String(10), default="awaiting"
    )  # awaiting | review | paid
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )

    @property
    def total(
        self,
    ) -> Decimal:  # lets the receipt verifier treat an invoice like an order
        return self.amount


class SellerVerification(Base):
    """Identity check for a shop owner. Photos are Telegram file_ids; they are erased after the decision
    unless settings.kyc_keep_documents is on."""

    __tablename__ = "seller_verifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), index=True)
    doc_type: Mapped[str] = mapped_column(
        String(16)
    )  # national_id | passport | driver_license | kebele_id
    full_name: Mapped[str] = mapped_column(String(100))
    id_photo: Mapped[str | None] = mapped_column(String(255))
    selfie_photo: Mapped[str | None] = mapped_column(String(255))
    license_photo: Mapped[str | None] = mapped_column(
        String(255)
    )  # optional trade/business license
    status: Mapped[str] = mapped_column(
        String(10), default="pending"
    )  # pending | approved | rejected
    reject_reason: Mapped[str | None] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    decided_by: Mapped[int | None] = mapped_column(
        BigInteger, default=None
    )  # admin's telegram id
    admin_msgs: Mapped[dict | None] = mapped_column(
        JSONB, default=None
    )  # {admin_id: [photo message ids]} so they can be deleted


class Report(Base):
    """A buyer's report about a shop. One OPEN report per (shop, reporter); admins decide, nothing is automatic."""

    __tablename__ = "reports"
    __table_args__ = (
        Index(
            "uq_report_open",
            "shop_id",
            "reporter_id",
            unique=True,
            postgresql_where=text("status = 'open'"),
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), index=True)
    reporter_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(String(16))  # scam | fake | abuse | other
    status: Mapped[str] = mapped_column(String(10), default="open")  # open | dismissed
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )


class SavedAddress(Base):
    """A buyer's remembered delivery address (and optional map pin), offered at the next checkout. Buyers can delete them."""

    __tablename__ = "saved_addresses"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    address: Mapped[str] = mapped_column(Text)
    lat: Mapped[float | None] = mapped_column(Float)
    lng: Mapped[float | None] = mapped_column(Float)
    is_default: Mapped[bool] = mapped_column(
        default=False
    )  # the most recently used address
    used_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )


class JobRun(Base):
    """When a scheduled job (daily backup, weekly summary) last ran, so it runs once per slot even across restarts."""

    __tablename__ = "job_runs"
    name: Mapped[str] = mapped_column(String(40), primary_key=True)
    last_run_at: Mapped[datetime] = mapped_column(DateTime)  # naive UTC


@event.listens_for(Shop, "after_insert")
def _owner_is_member(mapper, connection, shop: Shop) -> None:
    """Every shop has its owner as a member, however the shop is created. A user belongs to at most one shop, so an
    owner of an earlier shop stays that shop's member (only possible for admin-made or test shops)."""
    connection.execute(
        pg_insert(ShopMember.__table__)
        .values(shop_id=shop.id, user_id=shop.owner_id, role="owner",
                created_at=datetime.now(timezone.utc).replace(tzinfo=None))
        .on_conflict_do_nothing(index_elements=["user_id"])
    )


_SEARCHED = ("title", "brand", "category_id", "description", "attributes", "options")


@event.listens_for(Session, "before_flush")
def _fill_search_text(session: Session, flush_context, instances) -> None:
    """Keep Product.search_head and search_body in step with the fields they are made from, on every saving path."""
    for obj in [*session.new, *session.dirty]:
        if not isinstance(obj, Product):
            continue
        state = inspect(obj)
        if obj not in session.new and not any(state.attrs[a].history.has_changes() for a in _SEARCHED):
            continue
        names: list[str] = []
        if obj.category_id:
            with session.no_autoflush:
                cat = session.get(Category, obj.category_id)
            if cat:
                names = [cat.name_en, cat.name_am]
        obj.search_head = searchtext.product_head(obj.title or "", obj.brand or "", names)
        obj.search_body = searchtext.product_body(obj.description or "", obj.attributes, obj.options)
        obj.embedding = obj.embedded_at = None  # its meaning may have changed: embed it again
