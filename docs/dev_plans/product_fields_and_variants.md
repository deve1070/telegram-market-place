# Product fields and variants

## Goal

Sellers describe a product with the details buyers actually ask about (brand, condition, size, storage…). A product
can come in several **variants**: versions of the same product that a buyer picks between, such as size M in red.
Each variant has its own stock and, optionally, its own price. Buyers choose a variant before adding to the cart. The
seller always sees which variant was ordered.

## Terms

| Term | Meaning | Where it lives |
|---|---|---|
| option | A dimension a buyer chooses along, e.g. "Size" with values S, M, L | `products.options` (JSON list) |
| variant | One buyable version: a value for every option, plus price and stock | new table `product_variants` |
| default variant | The single variant of a product that has no options | a `product_variants` row with empty `values` |
| attribute | A descriptive detail that is not chosen by the buyer, e.g. "RAM: 8 GB" | `products.attributes` (JSON object) |
| attribute template | The suggested attribute names for a category, e.g. Phones → Model, Storage, RAM | code, `app/services/catalog.py` |

## Current state

- `Product.price` and `Product.stock` are single numbers. The cart (`cart_items.product_id`), order lines
  (`order_items.product_id`), the stock check and decrement in `orders.place_order`, and the stock restore on
  cancel/expiry all work per product.
- Products have only title, description, category, price, stock, and photos.

## Chosen design

### Data model

1. **`product_variants`** (new): `id`, `product_id`, `values` (JSON object option name → value, `{}` for the default
   variant), `price`, `stock`, `sku` (optional seller code), `position`, `active`.
2. **Every product has at least one variant.** A product without options has exactly one default variant.
   `Product.price` and `Product.stock` are removed. Lists show "from <lowest active variant price>". "Sold out" means
   every variant has stock 0.
3. **`products.options`**: up to 2 options, each with up to 12 values, e.g.
   `[{"name": "Size", "values": ["S","M","L"]}, {"name": "Color", "values": ["Red","Blue"]}]`. Variants are the
   combinations the seller actually has. Not every combination must exist.
4. **Fixed columns** on `products`, because buyers filter on them: `brand` (text, optional), `condition`
   (`new` | `used` | `refurbished`, default `new`).
5. **`products.attributes`**: a JSON object of name → value for everything else. The seller form offers the
   category's attribute template and allows custom names.
   - Phones: Model, Storage, RAM, Color, Warranty
   - Electronics: Model, Power, Warranty
   - Fashion: Material, Gender, Fit
   - Beauty: Volume, Skin type, Expiry date
   - Home: Material, Dimensions, Weight
   - Vehicles & parts: Make, Model, Year, Part number
   - Every category: Warranty, Country of origin
6. **Cart and orders move to variants.** `cart_items.variant_id` (unique per user + variant) replaces `product_id`.
   `order_items` gains `variant_id` and `variant_label`, a snapshot such as "M / Red" kept so the order still says what
   was bought if the seller later edits the variant. Stock checks, decrements and restores use the variant.
7. **Migration at startup, run once:** one default variant per existing product, copied from its price and stock.
   Cart rows and order lines are pointed at that variant. Then `products.price` and `products.stock` are dropped. Same
   approach as the photo migration.

### Seller side

- **Dashboard editor:**
  - Brand and condition fields.
  - The attribute template of the chosen category, plus "add detail".
  - A "this product has options" switch. Off: one price + stock, as today. On: define up to 2 options and their
    values. A table of combinations appears; each row has price, stock, SKU, and an on/off toggle.
- **Chat:** adds brand and condition as optional questions (buttons, with Skip). Variants and attributes are only
  edited in the dashboard: an option table by chat message would be long and easy to get wrong. The chat says so and
  links to the dashboard.

### Buyer side

- **App product page:** one row of buttons per option (Size: S M L). Combinations that don't exist or are sold out
  are greyed out. Price and stock follow the selection. "Add to cart" is enabled once every option is chosen.
  Attributes are shown as a details table. Brand and condition appear as labels.
- **App cart:** lines are per variant ("Shoes, M / Red").
- **Chat product card:** for a product with options, "Add to cart" becomes "Choose options". That shows one button
  per in-stock variant ("M / Red, 1,500 ETB"). A product with only the default variant behaves as today.
- **Filters** in the app shop page: condition, and brand when the shop has more than one brand.

## Alternatives considered

| Alternative | Advantages | Drawbacks | Decision |
|---|---|---|---|
| Nullable `variant_id` on cart/order lines; products without variants keep `Product.price/stock` | Smaller change; existing rows untouched | Two code paths for every price/stock rule, and the simple path stays the one most tests exercise; stock bugs hide in whichever path is less used | Rejected: one model, every product has variants |
| Variants as free-text labels ("M red") without options | Simplest editor | No per-option selectors, can't grey out impossible combinations, filtering by size impossible | Rejected |
| Generate every combination automatically from the options | Seller types less | Creates variants the seller doesn't have (e.g. XL in pink); seller must remember to switch them off | Partly kept: the table is pre-filled with all combinations but each can be switched off |
| One column per attribute (model, storage, ram, size…) | Easy to query | Mostly empty columns; a schema change for every new attribute | Rejected; only brand and condition are columns |
| Generic attribute table (product_id, name, value) | Fully flexible, queryable | More queries and joins for every list; JSON suffices for display and simple filters | Rejected for now |
| Variants also edited in chat | Sellers who never open the dashboard can use them | Long multi-step chat flow, easy to get wrong | Rejected; the dashboard only |

## Decisions (2026-11-16)

1. Each variant has its own price and its own stock.
2. At most 2 options per product.
3. Per-variant photos are deferred. They can be added later as an optional `photo_id` on the variant.
4. A variant the seller removes from the table is switched off (`active = false`), never deleted. Orders that point at
   it can still restore stock on cancel, and adding the same combination again switches the same row back on.
5. The app's saved cart (browser storage) moves to a new key. A cart saved by the old version holds product ids,
   which the new checkout would read as variant ids, so old carts are discarded instead of being misread.

## Test plan

- Migration: a database with old price/stock columns, a cart and orders becomes one default variant per product, and
  totals are unchanged.
- Stock: ordering a variant decrements only that variant. Cancel/expiry restores it. Two buyers cannot oversell the
  last unit of one variant.
- Seller API: options/variants validation (unknown option value, duplicate combination, more than 2 options, a
  product left with no active variant).
- Chat: "Choose options" flow and cart lines showing the variant label.
- Browser test: option selectors grey out sold-out combinations, and price follows the selection.
