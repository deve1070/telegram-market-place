import "server-only";

/** The site's own address, for absolute links (sitemap, link previews, canonical addresses). */
export const SITE_URL = (process.env.SITE_URL ?? "http://localhost:3000").replace(/\/$/, "");

/** Opens the bot; sellers then tap "Sell / My shop". */
export const botUrl = () => `https://t.me/${process.env.BOT_USERNAME ?? ""}`;

/** "12 500" style thousands, the same in both languages. */
export const money = (n: number) =>
  new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 }).format(n).replace(/,/g, " ");
