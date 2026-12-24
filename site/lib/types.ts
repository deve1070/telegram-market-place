/** The JSON the bot's /api/site/* endpoints return (app/webapp/site_api.py). */

export type Stats = { shops: number; products: number; delivered: number };

export type Plan = {
  key: string;
  name: string;
  price: number;
  products: number | null; // null: unlimited
  posts_per_day: number | null;
  helpers: number;
  promotions: boolean;
  insights: boolean;
  featured: boolean;
  offers_per_week: number;
};
export type Plans = { plans: Plan[]; boost: { price: number; days: number } | null };

export type Shop = {
  id: number;
  slug: string;
  name: string;
  city: string;
  description: string;
  verified: boolean;
  featured: boolean;
  rating: number;
  rating_count: number;
  logo: string | null; // bot path, see lib/images
};
export type ListedShop = Shop & { products: number };
export type Category = { id: number; name: string };

export type Directory = { shops: ListedShop[]; has_more: boolean; cities: string[]; categories: Category[] };

export type ShopPage = {
  shop: Shop;
  profile: {
    cover: string | null;
    address: string;
    hours: string;
    policy: string;
    links: { kind: string; url: string }[];
    joined: string | null;
    delivered: number;
  };
  categories: Category[];
  deals: { min_qty: number; percent: number }[];
  free_delivery_over: number | null;
  cash_on_delivery: boolean;
  link: string;
};

export type Variant = {
  id: number;
  values: Record<string, string>; // option name -> value; {} for a product without options
  label: string;
  price: number;
  compare_at: number | null;
  stock: number;
};
export type Product = {
  id: number;
  shop_id: number;
  title: string;
  description: string;
  brand: string | null;
  condition: string | null;
  attributes: Record<string, string>;
  options: { name: string; values: string[] }[];
  variants: Variant[];
  price: number;
  compare_at: number | null;
  price_varies: boolean;
  stock: number;
  photos: number[];
  category_id: number | null;
  sold: [number, boolean] | null; // [number, rounded down]
  sale_ends: string | null; // "dd/mm HH:MM", Ethiopian time
};
export type ProductPage = { product: Product; shop: Shop; link: string; shop_link: string };
export type ProductList = { items: Product[]; has_more: boolean };
export type Sitemap = { shops: string[]; products: number[] };
export type Referrer = { name: string; city: string; link: string };
