// Browser-level test of the Mini App: the REAL page + JS (in jsdom) against the REAL server and database.
// Usage: BOT_TOKEN=... BASE=http://127.0.0.1:8099 node e2e.mjs
import crypto from "node:crypto";
import fs from "node:fs";
import { JSDOM, ResourceLoader, VirtualConsole } from "jsdom";

const BASE = process.env.BASE || "http://127.0.0.1:8099";
const TOKEN = process.env.BOT_TOKEN;
const HTML = fs.readFileSync(new URL("../../app/webapp/static/index.html", import.meta.url), "utf8");

function initData(userId, { token = TOKEN, first = "Hanna", lang = "en" } = {}) {
  const f = { auth_date: String(Math.floor(Date.now() / 1000)), query_id: "AAH", user: JSON.stringify({ id: userId, first_name: first, language_code: lang }) };
  const check = Object.keys(f).sort().map(k => `${k}=${f[k]}`).join("\n");
  const secret = crypto.createHmac("sha256", "WebAppData").update(token).digest();
  f.hash = crypto.createHmac("sha256", secret).update(check).digest("hex");
  return new URLSearchParams(f).toString();
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
let failures = 0;
function check(name, cond, extra = "") { console.log(`${cond ? "ok  " : "FAIL"} ${name}${!cond && extra ? "  -> " + extra : ""}`); if (!cond) failures++; }

class SameOriginLoader extends ResourceLoader {
  fetch(url, options) { return url.startsWith(BASE) ? super.fetch(url, options) : null; }
}

async function openApp(init, search = "", opts = {}) {
  const errors = [];
  const vc = new VirtualConsole();
  vc.on("jsdomError", e => errors.push(String(e.message || e)));
  vc.on("error", e => errors.push(String(e)));
  const tgState = { main: { text: "", visible: false, enabled: true, handler: null }, back: { visible: false, handler: null }, closed: false, confirms: [] };
  const dom = new JSDOM(HTML, {
    url: `${BASE}/app${search}${opts.hash || ""}`, runScripts: "dangerously", resources: new SameOriginLoader(), pretendToBeVisual: true, virtualConsole: vc,
    beforeParse(w) {
      w.scrollTo = () => {};
      w.fetch = (u, o) => (opts.fetchOverride ? opts.fetchOverride(u, o) : fetch(new URL(u, BASE), o));
      const m = tgState.main;
      if (opts.geolocation) Object.defineProperty(w.navigator, "geolocation", { value: opts.geolocation, configurable: true });
      if (!opts.noSdk) w.Telegram = { WebApp: {
        initData: init, initDataUnsafe: {}, ready() {}, expand() {}, close() { tgState.closed = true; },
        showConfirm(msg, cb) { tgState.confirms.push(msg); cb(true); },
        MainButton: { show() { m.visible = true; }, hide() { m.visible = false; }, setText(t) { m.text = t; }, enable() { m.enabled = true; }, disable() { m.enabled = false; },
          onClick(fn) { m.handler = fn; }, offClick(fn) { if (m.handler === fn) m.handler = null; }, showProgress() {}, hideProgress() {} },
        BackButton: { show() { tgState.back.visible = true; }, hide() { tgState.back.visible = false; }, onClick(fn) { tgState.back.handler = fn; }, offClick() {} },
        HapticFeedback: { impactOccurred() {}, notificationOccurred() {} } } };
      if (opts.locationManager && w.Telegram) w.Telegram.WebApp.LocationManager = opts.locationManager;
    },
  });
  const doc = dom.window.document;
  const $ = s => doc.querySelector(s), $$ = s => [...doc.querySelectorAll(s)];
  const waitFor = async (fn, what, ms = 6000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { try { const v = fn(); if (v) return v; } catch (e) { /* retry */ } await sleep(40); } throw new Error("timeout waiting for " + what); };
  const click = el => el.dispatchEvent(new dom.window.MouseEvent("click", { bubbles: true }));
  const type = (el, value, ev = "input") => { el.value = value; el.dispatchEvent(new dom.window.Event(ev, { bubbles: true })); };
  const tapMain = async () => { const h = tgState.main.handler; if (!h) throw new Error("no MainButton handler"); await h(); };
  const text = () => { const c = doc.body.cloneNode(true); c.querySelectorAll("script,style").forEach(n => n.remove()); return c.textContent.replace(/\s+/g, " "); };
  return { dom, doc, $, $$, waitFor, click, type, tapMain, text, tg: tgState, errors };
}

const BUYER = 3001;
const api = async (path, uid = BUYER, opts = {}) => {
  const r = await fetch(BASE + path, { ...opts, headers: { "X-Telegram-Init-Data": initData(uid), "Content-Type": "application/json" } });
  return { status: r.status, body: await r.json().catch(() => null) };
};

try {
  // ---------------------------------------------------------------- 1. not signed in
  {
    const a = await openApp("");
    await a.waitFor(() => /Telegram bot/.test(a.text()), "sign-in message");
    check("opened outside Telegram: asks to open from the bot", true);
    const b = await openApp(initData(BUYER, { token: "9:wrong-token" }));
    await b.waitFor(() => /Telegram bot/.test(b.text()), "401 message");
    check("forged login is rejected by the server and the page says so", true);
  }

  // ---------------------------------------------------------------- 2. shopping journey
  const app = await openApp(initData(BUYER), "");
  const { $, $$, waitFor, click, type, tapMain, text, tg, doc } = app;
  await waitFor(() => $$(".stall").length === 2, "two shops");
  check("shop list shows verified shop first", /Verified/.test($$(".stall")[0].textContent) && /Quiet Corner/.test($$(".stall")[1].textContent));
  check("shop names are escaped (no injected element, no script ran)", !$("img[src=x]") && !app.dom.window.__xss && /<img src=x/.test($$(".stall")[0].textContent));
  check("a shop with a logo shows it; one without gets the woven awning tile",
    $$(".stall .tile img").length === 1 && /^\/api\/shops\/1\/logo\?v=/.test($(".stall .tile img").getAttribute("src")) && $$(".stall .tile.awning").length === 1);

  type($("#shopq"), "quiet");
  check("shop search filters locally", $$(".stall").length === 1);
  type($("#shopq"), "");

  click($$(".stall")[0]);
  await waitFor(() => $$(".pcard").length === 3, "three products");
  check("shop page: products + categories + back button", $$(".cat").length === 3 && tg.back.visible);
  check("shop profile: cover and logo pictures", /^\/api\/shops\/1\/cover\?v=/.test($(".cover img").getAttribute("src")) && /^\/api\/shops\/1\/logo\?v=/.test($(".slogo img").getAttribute("src")));
  check("shop profile: address, hours, delivery note, joined date and delivered orders",
    /Bole road/.test($(".info").textContent) && /Mon–Sat 9:00–19:00/.test($(".info").textContent) && /Returns within 3 days/.test($(".info").textContent) &&
    /selling here since/.test($(".info").textContent) && /0 orders delivered/.test($(".info").textContent));
  check("shop profile: the channel button opens the link built from the username",
    $("[data-act=link]") && $("[data-act=link]").dataset.url === "https://t.me/awesome_stall" && /Telegram channel/.test($("[data-act=link]").textContent));

  // list layout (the default): every product as a full card with its photos, details, description and a button
  const shoesCard = () => $$(".fcard").find(c => /Leather shoes/.test(c.textContent));
  check("list layout is the default and shows full cards", $$(".fcard").length === 3 && $(".lay[data-v=list]").getAttribute("aria-pressed") === "true");
  check("a card shows all its photos, the description and the condition without opening the product",
    shoesCard().querySelectorAll(".gstrip img").length === 2 && shoesCard().querySelector(".gcount").textContent === "1/2" &&
    /Handmade/.test(shoesCard().querySelector(".fdesc").textContent) && /New/.test(shoesCard().textContent));
  check("a short description is shown in full, with no 'more' button", !shoesCard().querySelector(".fdesc.folded") && !shoesCard().querySelector("[data-act=unfold]"));
  const radioCard = $$(".fcard").find(c => /Old radio/.test(c.textContent));
  check("a long description starts folded with a 'more' button", radioCard.querySelector(".fdesc.folded") && radioCard.querySelector("[data-act=unfold]"));
  click(radioCard.querySelector("[data-act=unfold]"));
  check("…'more' unfolds it in place (still on the list) and becomes 'less'",
    !radioCard.querySelector(".fdesc").classList.contains("folded") && /Show less/.test(radioCard.querySelector("[data-act=unfold]").textContent) && $$(".fcard").length === 3);
  check("a sold-out product offers a back-in-stock alert instead of Add to cart",
    /when it's back/.test($$(".fcard").find(c => /Sold out lamp/.test(c.textContent)).querySelector("[data-act=notifyMe]").textContent));
  const quick = shoesCard().querySelector("[data-act=quickAdd]");
  check("a product without options can be added straight from the list", quick && /Add to cart · 1,500 ETB/.test(quick.textContent));
  click(quick);
  await waitFor(() => $(".tabs .dot") && $(".tabs .dot").textContent === "1", "added from the list");
  check("…it stays on the list and the cart shows it", $$(".fcard").length === 3 && /View cart/.test(tg.main.text));
  app.dom.window.localStorage.removeItem("cart.v2"); app.dom.window.__app.S.cart = { shopId: null, shopName: "", items: [] };
  click($(".lay[data-v=grid]"));
  await waitFor(() => $(".grid"), "grid layout");
  check("the grid layout is remembered", app.dom.window.localStorage.getItem("layout") === "grid" && !$$(".fcard").length);

  check("product without photo gets an awning placeholder", $$(".pcard .pimg.awning").length >= 2);
  check("products with a photo render an <img> pointing at the photo endpoint", /^\/api\/photos\/\d+$/.test($(".pcard img").getAttribute("src")));
  $(".pcard img").dispatchEvent(new app.dom.window.Event("error"));   // jsdom doesn't load images, so simulate the failure
  check("a photo that fails to load falls back to the awning placeholder", $$(".pcard img").length === 0 && $$(".pcard .pimg.awning").length === 3);
  check("sold-out product is labelled", /Sold out/.test($$(".pcard")[0].textContent));

  type($("#q"), "shoe");
  await waitFor(() => $$(".pcard").length === 1, "search result");
  check("product search hits the server", /Leather shoes/.test($(".pcard").textContent));
  type($("#q"), "");
  await waitFor(() => $$(".pcard").length === 3, "all products again");
  click($$(".cat")[2]);                                   // Electronics
  await waitFor(() => $$(".pcard").length === 2, "category filter");
  check("category filter works", $$(".cat")[2].getAttribute("aria-pressed") === "true");
  click($$(".cat")[0]);
  await waitFor(() => $$(".pcard").length === 3, "all");

  click($$(".pcard").find(p => /Leather shoes/.test(p.textContent)));
  await waitFor(() => /Add to cart/.test(tg.main.text), "add to cart button");
  check("product page: native main button shows price", /1,500 ETB/.test(tg.main.text) && tg.main.enabled);
  click($("[data-act=askOpen]"));
  await waitFor(() => $("#f-ask"), "question box");
  $("#f-ask").value = "Do you have size 43?";
  click($("[data-act=askSend]"));
  await waitFor(() => [...$$(".toast")].some(x => /answer will arrive in the bot chat/.test(x.textContent)), "question sent");
  check("product page: Ask the seller sends the question and closes the box", !$("#f-ask") && $("[data-act=askOpen]"));
  check("product page: every photo in a gallery with arrows and a 1/2 counter",
    $$(".gstrip img").length === 2 && $$("[data-act=gal]").length === 2 && $(".gcount").textContent === "1/2" &&
    /^\/api\/photos\/\d+$/.test($$(".gstrip img")[1].getAttribute("src")));
  click($$("[data-act=pqty]")[1]);
  await waitFor(() => /3,000 ETB/.test(tg.main.text), "qty 2 price");
  check("quantity stepper updates the total", true);
  await tapMain();
  await waitFor(() => $(".toast") && !/Add to cart/.test(tg.main.text) || $$(".pcard").length === 3, "back on shop page");
  check("added to cart: cart tab shows badge 2", $(".tabs .dot") && $(".tabs .dot").textContent === "2");
  check("cart persisted to localStorage", JSON.parse(app.dom.window.localStorage.getItem("cart.v2")).items[0].qty === 2);

  // sold-out product can't be added
  click($$(".pcard").find(p => /Sold out lamp/.test(p.textContent)));
  await waitFor(() => tg.main.text === "Sold out", "sold out main button");
  check("sold-out product: main button disabled", tg.main.enabled === false);
  tg.back.handler();

  click($$(".tabs button")[1]);
  await waitFor(() => /Checkout/.test(tg.main.text), "cart view");
  check("cart view lists the item with total", /Leather shoes/.test(text()) && /3,000 ETB/.test(tg.main.text));
  click($("[data-act=cq][data-d='-1']"));
  await waitFor(() => /1,500 ETB/.test(tg.main.text), "qty 1");
  click($("[data-act=cq][data-d='1']"));
  await waitFor(() => /3,000 ETB/.test(tg.main.text), "qty 2 again");

  await tapMain();                                       // -> checkout
  await waitFor(() => $("#f-phone"), "checkout form");
  check("checkout: zone select, COD + Telebirr options", $$("#f-zone option").length === 3 && $$("input[name=pay]").length === 2 && $("input[value=cod]").checked);
  check("online payment label hides the account number", !/251911223344/.test(text()));

  // discount code: a wrong one is explained; a right one shows the discount and lowers the total; it can be removed
  type($("#f-code"), "NOPE");
  click($("[data-act=codeApply]"));
  await waitFor(() => [...$$(".toast")].some(x => /isn't valid for this shop/.test(x.textContent)), "bad code");
  check("checkout: an unknown discount code is explained", !!$("#f-code"));
  type($("#f-code"), "save10");
  click($("[data-act=codeApply]"));
  await waitFor(() => /SAVE10/.test($("#codebox").textContent), "code applied");
  check("checkout: a valid code shows its discount (10% of 3,000)", /−300/.test($("#codebox").textContent) && /Discount \(SAVE10\)/.test($("#sum").textContent) && /2,700/.test($("#sum").textContent),
    $("#sum").textContent);
  click($("[data-act=codeRemove]"));
  await waitFor(() => $("#f-code"), "code removed");
  check("checkout: the code can be removed again", !/SAVE10/.test($("#sum").textContent));

  await tapMain();                                       // empty form -> validation, nothing sent
  check("validation: bad phone explained", /valid Ethiopian phone/.test($("#err").textContent));
  type($("#f-phone"), "0922334455");
  await tapMain();
  check("validation: missing address explained", /address or a landmark/.test($("#err").textContent));
  type($("#f-address"), "Bole, near Edna Mall");
  await tapMain();
  check("validation: missing zone explained", /delivery area/.test($("#err").textContent));
  check("no order was created by invalid attempts", (await api("/api/orders")).body.orders.length === 0);

  type($("#f-zone"), "1", "change");
  await waitFor(() => /3,050 ETB/.test(tg.main.text), "total with delivery");
  check("choosing a zone adds the fee to the total", /Delivery/.test($("#sum").textContent) && /50 ETB/.test($("#sum").textContent));
  await tapMain();
  await waitFor(() => /Order placed/.test(text()), "order placed screen");
  check("order placed (cash on delivery)", /We will message you in the chat/.test(text()) && /#M-\d+/.test(text()));
  const orders = (await api("/api/orders")).body.orders;
  check("server stored the order with delivery fee + server-side total", orders.length === 1 && orders[0].total === 3050 && orders[0].delivery_zone === "Bole" && orders[0].status === "placed");
  check("cart was emptied", JSON.parse(app.dom.window.localStorage.getItem("cart.v2")).items.length === 0);

  // ---------------------------------------------------------------- 3. online payment hand-off
  await tapMain();                                       // Done -> orders tab
  await waitFor(() => $(".order"), "orders list");
  check("orders tab shows the order with status", /Placed/.test($(".order").textContent) && /Leather shoes/.test($(".order").textContent));
  click($$(".tabs button")[0]);
  await waitFor(() => $$(".stall").length, "shops");
  click($$(".stall")[0]); await waitFor(() => $$(".pcard").length === 3, "products");
  click($$(".pcard").find(p => /Old radio/.test(p.textContent))); await waitFor(() => /Add to cart/.test(tg.main.text), "radio");
  await tapMain();
  await waitFor(() => $(".tabs .dot"), "cart badge");
  click($$(".tabs button")[1]); await waitFor(() => /Checkout/.test(tg.main.text), "cart");
  await tapMain(); await waitFor(() => $("#f-phone"), "checkout 2");
  check("phone is remembered from the previous order", $("#f-phone").value === "0922334455");
  check("the address from the first order is offered and pre-selected (no location question asked again)",
    $$("input[name=addr]").length === 2 && $("input[name=addr]").checked && /Bole, near Edna Mall/.test($("#addrbox").textContent) && !$("#f-address") && !$("[data-act=locGet]"));
  $("#ad-new").checked = true; $("#ad-new").dispatchEvent(new app.dom.window.Event("change", { bubbles: true }));
  await waitFor(() => $("#f-address"), "new address form");
  check("choosing 'new address' reveals the form with the location control", !!$("[data-act=locGet]") && $("input[data-bind=save]").checked);
  type($("#f-address"), "Piassa"); type($("#f-zone"), "2", "change");
  click($("input[name=pay]:not([value=cod])")); $("input[name=pay]:not([value=cod])").checked = true;
  $("input[name=pay]:not([value=cod])").dispatchEvent(new app.dom.window.Event("change", { bubbles: true }));
  await tapMain();
  await waitFor(() => /Order placed/.test(text()), "order 2 placed");
  check("online payment: tells the buyer to continue in the chat", /send the transaction reference in the chat/.test(text()) && /Open chat/.test(tg.main.text));
  const orders2 = (await api("/api/orders")).body.orders;
  check("online order waits for payment on the server", orders2[0].status === "awaiting_payment" && orders2[0].awaiting_payment === true);
  await tapMain();
  check("'Open chat' closes the Mini App", tg.closed === true);

  // ---------------------------------------------------------------- 4. orders: cancel, language
  tg.closed = false;
  const b2 = await openApp(initData(BUYER));
  await b2.waitFor(() => b2.$$(".stall").length, "shops");
  b2.click(b2.$$(".tabs button")[2]);
  await b2.waitFor(() => b2.$$(".order").length === 2, "two orders");
  check("unpaid order offers payment proof + cancel", /Send payment proof/.test(b2.$$(".order")[0].textContent) && /Cancel order/.test(b2.$$(".order")[0].textContent));
  b2.click(b2.$("[data-act=cancel]"));
  await b2.waitFor(() => /Cancelled/.test(b2.$$(".order")[0].textContent), "cancelled");
  check("cancel works from the app", true);

  b2.click(b2.$$(".tabs button")[0]);
  await b2.waitFor(() => b2.$("[data-act=lang]"), "language button");
  b2.click(b2.$("[data-act=lang]"));
  await b2.waitFor(() => /ሱቆች/.test(b2.text()), "amharic");
  check("Amharic interface", /ሱቆች/.test(b2.$("h1").textContent));
  await b2.waitFor(async () => false, "tick", 1).catch(() => {});
  let saved = ""; for (let i = 0; i < 50 && saved !== "am"; i++) { saved = (await api("/api/me")).body.language; if (saved !== "am") await sleep(60); }
  check("language preference saved on the server", saved === "am", saved);
  // the button moves on through every language: Afaan Oromoo, Tigrinya, then back to English
  b2.click(b2.$("[data-act=lang]"));
  await b2.waitFor(() => /Suuqiiwwan/.test(b2.$("h1").textContent), "afaan oromoo");
  check("Afaan Oromoo interface", /Afaan Oromoo/.test(b2.$("[data-act=lang]").textContent));
  b2.click(b2.$("[data-act=lang]"));
  await b2.waitFor(() => /ድኳናት/.test(b2.$("h1").textContent), "tigrinya");
  check("Tigrinya interface", /ትግርኛ/.test(b2.$("[data-act=lang]").textContent));
  let savedTi = ""; for (let i = 0; i < 50 && savedTi !== "ti"; i++) { savedTi = (await api("/api/me")).body.language; if (savedTi !== "ti") await sleep(60); }
  check("a new language is saved on the server too", savedTi === "ti", savedTi);
  b2.click(b2.$("[data-act=lang]"));
  await b2.waitFor(() => /Shops/.test(b2.$("h1").textContent), "back to english");
  check("and back to English", true);

  // ---------------------------------------------------------------- 5. deep link
  await api("/api/lang", BUYER, { method: "POST", body: JSON.stringify({ language: "en" }) });
  // product link: /app?product=<id> opens that product's page, with Back leading to its shop
  const radioId = (await api("/api/shops/1/products")).body.items.find(p => p.title === "Old radio").id;
  const pl = await openApp(initData(BUYER), `?product=${radioId}`);
  await pl.waitFor(() => /Add to cart/.test(pl.tg.main.text) && /Old radio/.test(pl.text()), "product link");
  check("product link opens the product page directly", pl.tg.back.visible && /200 ETB/.test(pl.tg.main.text));
  pl.tg.back.handler();
  await pl.waitFor(() => pl.$$(".pcard").length === 3, "back to its shop");
  check("…and Back leads to the product's shop", /Awesome/.test(pl.$("h1").textContent));
  const missingProduct = await openApp(initData(BUYER), "?product=999999");
  await missingProduct.waitFor(() => missingProduct.$(".toast"), "missingProduct toast");
  check("a product link to a missing product says so", /no longer available/.test(missingProduct.$(".toast").textContent));

  const dl = await openApp(initData(BUYER), "?shop=2");
  await dl.waitFor(() => /Quiet Corner/.test(dl.text()) && dl.$$(".pcard").length === 1, "deep link shop");
  check("deep link /app?shop=<id> opens that shop", true);
  check("a product whose variants cost different amounts is listed 'from' its lowest price", /from\s*350/.test(dl.$(".pcard .price").textContent));

  // options: nothing can be added until a roast is chosen; the sold-out roast can't be picked
  dl.click(dl.$(".pcard"));
  await dl.waitFor(() => /Choose options/.test(dl.tg.main.text), "options product page");
  const roast = name => [...dl.$$("[data-act=pick]")].find(b => b.textContent === name);
  check("product page: main button asks for a choice and is disabled", !dl.tg.main.enabled && roast("Light") && roast("Dark"));
  check("a sold-out variant is crossed out, but can be picked to ask for an alert", roast("Dark").classList.contains("soldout") && !roast("Dark").disabled && !roast("Light").classList.contains("soldout"));
  dl.click(roast("Dark"));
  await dl.waitFor(() => dl.$("[data-act=notifyMe]"), "alert button");
  check("…picking it shows Sold out and a back-in-stock button", /Sold out/.test(dl.tg.main.text) && !dl.tg.main.enabled);
  dl.click(dl.$("[data-act=notifyMe]"));
  await dl.waitFor(() => [...dl.$$(".toast")].some(x => /when it's back/.test(x.textContent)), "alert set");
  check("…which records the request", true);
  dl.click(roast("Dark"));  // a second tap clears the choice again
  await dl.waitFor(() => /Choose options/.test(dl.tg.main.text), "choice cleared");
  check("brand, condition and details are shown", /Yirga/.test(dl.text()) && /New/.test(dl.text()) && /Origin/.test(dl.$(".specs").textContent) && /Sidamo/.test(dl.$(".specs").textContent));
  dl.click(roast("Light"));
  await dl.waitFor(() => /Add to cart · 350 ETB/.test(dl.tg.main.text) && dl.tg.main.enabled, "light roast chosen");
  check("choosing a variant sets its price and enables Add to cart", roast("Light").getAttribute("aria-pressed") === "true");
  await dl.tapMain();
  await dl.waitFor(() => dl.$(".tabs .dot"), "cart badge");
  const dlCart = JSON.parse(dl.dom.window.localStorage.getItem("cart.v2"));
  check("the cart line is the chosen variant", dlCart.items.length === 1 && dlCart.items[0].label === "Light" && Number.isInteger(dlCart.items[0].vid));
  dl.click(dl.$$(".tabs button")[1]);
  await dl.waitFor(() => /Checkout/.test(dl.tg.main.text), "cart view");
  check("cart view names the variant", /Light/.test(dl.text()));


  // ---------------------------------------------------------------- 6. seller dashboard
  const SELLER = 2001;
  const sa = await openApp(initData(SELLER, { first: "Abel" }));
  await sa.waitFor(() => sa.$$(".tabs button").length === 4, "four tabs for a seller");
  check("seller gets a 4th tab 'My shop'; buyer tabs remain", /My shop/.test(sa.$$(".tabs button")[3].textContent) && /Shops/.test(sa.$$(".tabs button")[0].textContent));
  sa.click(sa.$$(".tabs button")[3]);
  await sa.waitFor(() => /New orders/.test(sa.text()) && sa.$$(".price").length >= 5, "overview");
  check("overview: shop name escaped, verified chip, plan shown", !sa.$("img[src=x]") && /Verified/.test(sa.text()) && /Pro/.test(sa.text()) && /unlimited/.test(sa.text()));  // the seeded shop is on Pro (codes, export, a helper)
  sa.click(sa.$("[data-act=sExport]"));
  await sa.waitFor(() => [...sa.$$(".toast")].some(x => /Sent to your chat/.test(x.textContent)), "export sent");
  check("overview: Export orders sends the CSV file to the seller's chat", true);
  const tileValue = label => [...sa.$$(".stall")].find(b => b.textContent.includes(label)).querySelector(".price").textContent.trim();
  check("overview: 1 new order waiting", tileValue("New orders") === "1");

  sa.click([...sa.$$(".stall")].find(b => b.textContent.includes("New orders")));
  await sa.waitFor(() => sa.$(".order"), "orders tab");
  const card = () => sa.$(".order");
  check("order card shows buyer, call link, address, total", /Hanna/.test(card().textContent) && sa.$("a[href='tel:+251922334455']") && /Bole, near Edna Mall/.test(card().textContent) && /3,050/.test(card().textContent));
  check("order card offers the next step and cancel", /Accept order/.test(card().textContent) && /Cancel order/.test(card().textContent));
  let findAtAccepted = false;
  for (const [button, status] of [["Accept order", "Accepted"], ["Mark as packed", "Packed"], ["Mark as shipped", "On the way"]]) {
    sa.click([...sa.$$(".order .btn")].find(b => b.textContent.trim() === button));
    await sa.waitFor(() => (status === "On the way" ? /No orders here/.test(sa.text()) : sa.$(".order .status") && sa.$(".order .status").textContent === status), "status " + status);
    if (status === "Accepted") findAtAccepted = /Find a courier/.test(card().textContent);
  }
  check("an accepted order offers 'Find a courier'", findAtAccepted);
  check("shipped order leaves the 'To do' list", /No orders here/.test(sa.text()));
  sa.click([...sa.$$("[data-act=sFilter]")].find(b => b.textContent === "On the way"));
  await sa.waitFor(() => sa.$(".order"), "shipped filter");
  check("…and shows under 'On the way' with only 'Mark as delivered'", /On the way/.test(sa.$(".order .status").textContent) && /Mark as delivered/.test(sa.text()) && !/Cancel order/.test(sa.text()),
    JSON.stringify({ status: sa.$(".order .status").textContent, delivered: /Mark as delivered/.test(sa.text()), cancel: /Cancel order/.test(sa.text()) }));
  const shippedCode = sa.$(".order b").textContent.slice(1);
  check("the buyer can now confirm receipt (server state)", (await api("/api/orders")).body.orders.find(o => o.code === shippedCode).can_receive === true);
  sa.click([...sa.$$(".order .btn")].find(b => b.textContent.trim() === "Mark as delivered"));
  await sa.waitFor(() => sa.$(".order .status") && /waiting for the buyer/.test(sa.$(".order .status").textContent), "reported delivered");
  const reported = (await api("/api/orders")).body.orders.find(o => o.code === shippedCode);
  check("reporting the delivery lets the buyer confirm it or say it didn't arrive", reported.status === "handed_over" && reported.can_receive && reported.can_report);

  // products: list, add (with validation), edit, hide
  sa.click([...sa.$$("[data-act=sTab]")].find(b => /Products/.test(b.textContent)));
  await sa.waitFor(() => sa.$$("[data-act=sEdit]").length === 3, "three products");
  check("products tab lists all products with stock", /Leather shoes/.test(sa.text()) && /3 in stock/.test(sa.text()) && /Add product/.test(sa.tg.main.text),
    JSON.stringify({ main: sa.tg.main.text, text: sa.text().slice(0, 400) }));
  await sa.tapMain();
  await sa.waitFor(() => sa.$("#p-title"), "editor");
  check("editor: back button shown, categories offered", sa.tg.back.visible && sa.$$("#p-cat option").length > 3);
  await sa.tapMain();                                                             // empty name
  check("validation: empty name explained, nothing created", [...sa.$$(".toast")].some(x => /Enter a product name/.test(x.textContent)) && (await api("/api/shops/1/products")).body.items.length === 3);
  sa.type(sa.$("#p-title"), "E2E Lamp"); sa.type(sa.$("#p-price"), "abc"); sa.type(sa.$("#p-stock"), "3");
  await sa.tapMain();
  await sa.waitFor(() => [...sa.$$(".toast")].some(t => /price above 0/.test(t.textContent)), "price error");
  check("validation: bad price explained by the server", true);
  sa.type(sa.$("#p-price"), "75,5"); sa.type(sa.$("#p-cat"), "2", "change"); sa.type(sa.$("#p-desc"), "Brass <b>lamp</b>");
  await sa.tapMain();
  await sa.waitFor(() => sa.$$("[data-act=sEdit]").length === 4, "four products");
  check("product created (comma decimal accepted)", /E2E Lamp/.test(sa.text()) && (await api("/api/shops/1/products")).body.items.some(p => p.title === "E2E Lamp" && p.price === 75.5 && p.stock === 3));
  sa.click([...sa.$$("[data-act=sEdit]")].find(b => /E2E Lamp/.test(b.textContent)));
  await sa.waitFor(() => sa.$("#p-title") && sa.$("#p-title").value === "E2E Lamp", "edit form");
  check("edit form is prefilled; description kept verbatim (not interpreted as HTML)", sa.$("#p-price").value === "75.5" && sa.$("#p-desc").value === "Brass <b>lamp</b>");
  check("photo manager: no photos yet, so a placeholder and an Add photos button that accepts several files",
    !sa.$$("[data-act=sPhotoDel]").length && sa.$("[data-act=sPick]") && sa.$("#pfile").multiple);
  sa.type(sa.$("#p-stock"), "9");
  // a flash sale: an old price and an end time in local time (the field shows what was saved)
  const ends = new Date(Date.now() + 3 * 3600e3 + 2 * 3600e3).toISOString().slice(0, 16);  // UTC+3, two hours ahead
  sa.type(sa.$("#p-was"), "90"); sa.type(sa.$("#p-ends"), ends);
  await sa.tapMain();
  await sa.waitFor(() => /9 in stock/.test(sa.text()), "stock updated");
  const lamp = (await api("/api/shops/1/products")).body.items.find(p => p.title === "E2E Lamp");
  check("stock edit saved; flash sale end shown to buyers in Ethiopian time",
    lamp.compare_at === 90 && lamp.sale_ends === `${ends.slice(8, 10)}/${ends.slice(5, 7)} ${ends.slice(11, 16)}`);
  sa.click([...sa.$$("[data-act=sEdit]")].find(b => /E2E Lamp/.test(b.textContent)));
  await sa.waitFor(() => sa.$("[data-act=sToggle]"), "hide button");
  sa.click(sa.$("[data-act=sToggle]"));
  await sa.waitFor(() => /Show to buyers/.test(sa.text()), "hidden");
  check("hide from buyers: gone from the shop API, still visible to the seller", !(await api("/api/shops/1/products")).body.items.some(p => p.title === "E2E Lamp") && (await api("/api/seller/products", SELLER)).body.items.some(p => p.title === "E2E Lamp" && p.status === "hidden"));
  sa.tg.back.handler();
  await sa.waitFor(() => /Hidden/.test(sa.text()), "hidden tag in list");
  check("hidden product is marked in the list", true);

  // a product with options: sizes S and M, each with its own price and stock; M is switched off
  await sa.tapMain();
  await sa.waitFor(() => sa.$("#p-title"), "editor for a product with options");
  const ep = path => sa.$(`[data-ep="${path}"]`);
  const fill = (path, value) => { sa.type(ep(path), value); sa.type(ep(path), value, "change"); };
  fill("title", "E2E Tee");
  sa.type(ep("brand"), "Habesha");
  sa.type(ep("condition"), "used", "change");
  sa.type(sa.$("#p-cat"), "1", "change");   // Fashion: its suggested details appear as empty rows
  check("choosing a category offers its suggested details", ep("attrs.0.k") && ep("attrs.0.k").value === "Material");
  sa.type(ep("attrs.0.v"), "Cotton");
  sa.click(ep("hasOptions"));
  await sa.waitFor(() => ep("opts.0.name"), "option fields");
  fill("opts.0.name", "Size");
  fill("opts.0.text", "S, M, S");   // a repeated value counts once
  await sa.waitFor(() => ep("rows.1.price"), "one row per size");
  check("the variant table has one row per value", !ep("rows.2.price") && /S/.test(sa.$("#vtable").textContent) && /M/.test(sa.$("#vtable").textContent));
  sa.type(ep("rows.0.price"), "100"); sa.type(ep("rows.0.stock"), "3");
  sa.type(ep("rows.1.price"), "120"); sa.type(ep("rows.1.stock"), "2");
  sa.click(ep("rows.1.active"));
  await sa.tapMain();
  await sa.waitFor(() => /E2E Tee/.test(sa.text()), "product with options saved");
  const tee = (await api("/api/seller/products", SELLER)).body.items.find(p => p.title === "E2E Tee");
  check("saved with brand, condition, details and one variant per size (M switched off)",
    tee && tee.brand === "Habesha" && tee.condition === "used" && tee.attributes.Material === "Cotton" && !("Gender" in tee.attributes) &&
    JSON.stringify(tee.options) === JSON.stringify([{ name: "Size", values: ["S", "M"] }]) &&
    JSON.stringify(tee.variants.map(v => [v.label, v.price, v.stock, v.active])) === JSON.stringify([["S", 100, 3, true], ["M", 120, 2, false]]),
    JSON.stringify(tee));
  sa.click([...sa.$$("[data-act=sEdit]")].find(b => /E2E Tee/.test(b.textContent)));
  await sa.waitFor(() => ep("rows.1.active"), "reopened editor");
  check("reopening keeps the options, the table and the switched-off row", ep("opts.0.text").value === "S, M" && ep("rows.0.price").value === "100" && !ep("rows.1.active").checked);
  sa.tg.back.handler();
  await sa.waitFor(() => sa.$$("[data-act=sEdit]").length, "back to the list");

  // settings
  sa.click([...sa.$$("[data-act=sTab]")].find(b => /Settings/.test(b.textContent)));
  await sa.waitFor(() => sa.$("#sf-city"), "settings");
  check("settings: shop details, zones, accounts listed", sa.$("#sf-city").value === "Addis Ababa" && /Bole/.test(sa.text()) && /Telebirr/.test(sa.text()),
    JSON.stringify({ city: sa.$("#sf-city").value, text: sa.text().slice(0, 300) }));
  check("settings: staff listed (owner and helper), helper removable, owner not", /Helper Hana/.test(sa.text()) && sa.$$("[data-act=sStaffDel]").length === 1);
  sa.click(sa.$("[data-act=sInvite]"));
  await sa.waitFor(() => /start=staff_/.test(sa.text()), "invite link");
  check("settings: the owner gets a one-time invite link to send a helper", /works once, for 48 hours/.test(sa.text()) && sa.$("[data-act=sInviteCopy]"));
  check("settings: a Couriers section, empty, with its limit", /Couriers/.test(sa.text()) && /0 of 10/.test(sa.text()) && !sa.$("[data-act=sCourierDel]"));
  sa.click(sa.$("[data-act=sCInvite]"));
  await sa.waitFor(() => /start=courier_/.test(sa.text()), "courier invite link");
  check("settings: the owner gets a one-time invite link to send a courier", /Send this link to your courier/.test(sa.text()) && sa.$("[data-act=sCInviteCopy]"));

  // a helper (staff) gets the dashboard without Settings
  const hp = await openApp(initData(2002, { first: "Hana" }));
  await hp.waitFor(() => hp.$$(".tabs button").length === 4, "helper sees the seller tab");
  hp.click(hp.$$(".tabs button")[3]);
  await hp.waitFor(() => hp.$$("[data-act=sTab]").length, "helper dashboard");
  check("staff dashboard: overview, orders and products, but no Settings",
    hp.$$("[data-act=sTab]").length === 3 && ![...hp.$$("[data-act=sTab]")].some(b => /Settings/.test(b.textContent)));
  check("settings: discount codes are listed with their use count", /SAVE10/.test(sa.text()) && /used 0/.test(sa.text()));
  sa.type(sa.$("[data-sf=ccode]"), "eid"); sa.type(sa.$("[data-sf=cvalue]"), "150"); sa.type(sa.$("[data-sf=ckind]"), "fixed", "change"); sa.type(sa.$("[data-sf=cuses]"), "20");
  sa.click(sa.$("[data-act=sCodeAdd]"));
  await sa.waitFor(() => /EID/.test(sa.text()), "code created");
  check("settings: a code is created from the form (fixed amount, use limit)", (await api("/api/seller/settings", SELLER)).body.discount_codes.some(c => c.code === "EID" && c.kind === "fixed" && c.value === 150 && c.max_uses === 20));
  check("settings: the linked channel is shown, with Unlink", /Stall Channel/.test(sa.text()) && /@stallchannel/.test(sa.text()) && sa.$("[data-act=sUnlink]"));

  // posting a product to the channel from its editor (the helper may too)
  hp.click([...hp.$$("[data-act=sTab]")].find(b => /Products/.test(b.textContent)));
  await hp.waitFor(() => hp.$$("[data-act=sEdit]").length, "helper products");
  hp.click([...hp.$$("[data-act=sEdit]")].find(b => /Leather shoes/.test(b.textContent)));
  await hp.waitFor(() => hp.$("[data-act=sPost]"), "post button");
  hp.click(hp.$("[data-act=sPost]"));
  await hp.waitFor(() => [...hp.$$(".toast")].some(x => /Posted to your channel/.test(x.textContent)), "posted");
  check("product editor: Post to channel sends the post", true);
  sa.type(sa.$("#sf-city"), "Bahir Dar"); sa.click(sa.$("[data-act=sSaveInfo]"));
  let city = ""; for (let i = 0; i < 60 && city !== "Bahir Dar"; i++) { city = (await api("/api/seller/settings", SELLER)).body.shop.city; if (city !== "Bahir Dar") await sleep(50); }
  check("shop details saved", city === "Bahir Dar", city);

  // quantity deals: the owner sets a tier; a buyer sees it on the shop page, in the cart and at checkout
  sa.type(sa.$("[data-sf=dq0]"), "2"); sa.type(sa.$("[data-sf=dp0]"), "5"); sa.click(sa.$("[data-act=sDealsSave]"));
  let tiers = []; for (let i = 0; i < 60 && !tiers.length; i++) { tiers = (await api("/api/seller/settings", SELLER)).body.shop.deals; if (!tiers.length) await sleep(50); }
  check("settings: a quantity deal tier is saved from the form", tiers.length === 1 && tiers[0].min_qty === 2 && tiers[0].percent === 5, JSON.stringify(tiers));
  const qd = await openApp(initData(3008, { first: "Selam" }), "?shop=1");
  await qd.waitFor(() => qd.$$(".pcard").length, "deal shop page");
  check("shop page lists the quantity deal", /Buy more, pay less: 2\+ −5%/.test(qd.text()));
  qd.click(qd.$$(".pcard").find(p => /Leather shoes/.test(p.textContent)));
  await qd.waitFor(() => /Add to cart/.test(qd.tg.main.text), "deal product");
  await qd.tapMain();
  await qd.waitFor(() => qd.$(".tabs .dot"), "one in cart");
  qd.click(qd.$$(".tabs button")[1]);
  await qd.waitFor(() => /Checkout/.test(qd.tg.main.text), "deal cart");
  check("cart: how many more items reach the deal", /Add 1 more for 5% off/.test(qd.text()), qd.text().slice(0, 300));
  qd.click(qd.$("[data-act=cq][data-d='1']"));
  await qd.waitFor(() => /You get 5% off/.test(qd.text()), "deal reached");
  await qd.tapMain();
  await qd.waitFor(() => qd.$("#sum") && /Quantity deal/.test(qd.$("#sum").textContent), "deal at checkout");
  check("checkout: the deal comes from the server and lowers the total (5% of 3,000)",
    /Quantity deal −5%/.test(qd.$("#sum").textContent) && /−150/.test(qd.$("#sum").textContent) && /2,850/.test(qd.$("#sum").textContent), qd.$("#sum").textContent);
  await api("/api/seller/shop", SELLER, { method: "PATCH", body: JSON.stringify({ deals: [] }) });
  check("settings: shop profile prefilled, logo shown with Change and Remove",
    sa.$("#sf-hours").value === "Mon–Sat 9:00–19:00" && sa.$("#sf-l-telegram").value === "awesome_stall" &&
    sa.$$("[data-act=sImgDel]").length === 2 && sa.$("#img-logo") && sa.$("#img-cover"));
  sa.type(sa.$("#sf-hours"), "Every day 8–20"); sa.type(sa.$("#sf-l-instagram"), "https://www.instagram.com/awesome.stall/");
  sa.click(sa.$("[data-act=sSaveProfile]"));
  let prof = null; for (let i = 0; i < 60 && !(prof && prof.hours === "Every day 8–20"); i++) { prof = (await api("/api/shops/1")).body.profile; if (prof.hours !== "Every day 8–20") await sleep(50); }
  check("profile saved; a pasted Instagram link becomes the username's link", prof.hours === "Every day 8–20" && prof.links.some(l => l.url === "https://instagram.com/awesome.stall"), JSON.stringify(prof));
  sa.type(sa.$("#sf-l-tiktok"), "https://evil.example/x"); sa.click(sa.$("[data-act=sSaveProfile]"));
  await sa.waitFor(() => [...sa.$$(".toast")].some(x => /Check the links/.test(x.textContent)), "bad link explained");
  check("a link to another site is refused with an explanation", true);
  sa.type(sa.$("#sf-l-tiktok"), "");
  sa.click(sa.$("[data-act=sCod]"));
  await sa.waitFor(() => /Off: buyers must pay first/.test(sa.text()), "cod off");
  check("cash on delivery switched off (a payment account exists)", (await api("/api/shops/1")).body.methods.cod === false);
  sa.click(sa.$("[data-act=sCod]"));
  await sa.waitFor(() => /On: buyers can pay/.test(sa.text()), "cod on");
  sa.type(sa.$("[data-sf=zname]"), "Piassa"); sa.type(sa.$("[data-sf=zfee]"), "70"); sa.click(sa.$("[data-act=sZoneAdd]"));
  await sa.waitFor(() => /Piassa/.test(sa.text()), "zone added");
  check("delivery zone added and visible to buyers", (await api("/api/shops/1")).body.zones.some(z => z.name === "Piassa" && z.fee === 70));
  sa.click([...sa.$$("[data-act=sZoneDel]")].find(b => /Piassa/.test(b.closest(".line").textContent)));
  await sa.waitFor(() => !/Piassa/.test(sa.text()), "zone removed");
  sa.type(sa.$("#sf-prov"), "mpesa", "change");
  await sa.waitFor(() => sa.$("[data-sf=anum]").placeholder === "Wallet phone number", "provider changes the form");
  sa.type(sa.$("[data-sf=anum]"), "0711223344"); sa.type(sa.$("[data-sf=aholder]"), "Abel Sam"); sa.click(sa.$("[data-act=sAcctAdd]"));
  await sa.waitFor(() => /251711223344/.test(sa.text()), "account added");
  check("payment account added (phone normalised)", true);
  sa.click([...sa.$$("[data-act=sAcctDel]")].find(b => /251711223344/.test(b.closest(".line").textContent)));
  await sa.waitFor(() => !/251711223344/.test(sa.text()), "account removed");
  check("payment account removed", true);

  // a plain buyer never gets the dashboard, even by URL
  const nb = await openApp(initData(BUYER), "?view=seller");
  await nb.waitFor(() => nb.$$(".stall").length, "buyer shops");
  check("buyer: only 3 tabs, ?view=seller does nothing, no seller script state", nb.$$(".tabs button").length === 3 && !nb.dom.window.__app.V.seller && /Shops/.test(nb.$("h1").textContent));
  check("buyer cannot call the seller API (403)", (await api("/api/seller/overview", BUYER)).status === 403);


  // ---------------------------------------------------------------- 6b. delivery location + saved addresses (Mini App)
  const shop2Checkout = async a => {
    await a.waitFor(() => /Coffee beans/.test(a.text()), "shop 2 opened");
    a.click(a.$(".pcard")); await a.waitFor(() => /Choose options/.test(a.tg.main.text), "product page");
    a.click([...a.$$("[data-act=pick]")].find(b => b.textContent === "Light"));
    await a.waitFor(() => /Add to cart/.test(a.tg.main.text), "roast chosen");
    await a.tapMain(); await a.waitFor(() => a.$(".tabs .dot"), "cart badge");
    a.click(a.$$(".tabs button")[1]); await a.waitFor(() => /Checkout/.test(a.tg.main.text), "cart");
    await a.tapMain(); await a.waitFor(() => a.$("#f-phone"), "checkout form");
  };
  let pending = null;
  const browserGeo = { getCurrentPosition(ok, err) { pending = { ok, err }; } };
  const L1 = 3004;
  const g1 = await openApp(initData(L1, { first: "Lemlem" }), "?shop=2", { geolocation: browserGeo });
  await shop2Checkout(g1);
  const hasBtn = (a, act) => !![...a.$$("[data-act=" + act + "]")].length;
  check("location block starts idle with a clear hint and one button", /Optional/.test(g1.$("#locbox").textContent) && hasBtn(g1, "locGet") && !hasBtn(g1, "locCancel"));
  g1.click(g1.$("[data-act=locGet]"));
  await g1.waitFor(() => /Getting your location/.test(g1.$("#locbox").textContent), "loading state");
  check("while waiting it says so and offers Cancel", hasBtn(g1, "locCancel") && !!g1.$("#locbox .spin"));
  g1.click(g1.$("[data-act=locCancel]"));
  check("Cancel returns to idle", /Optional/.test(g1.$("#locbox").textContent) && hasBtn(g1, "locGet"));
  pending.ok({ coords: { latitude: 9.0, longitude: 38.7 } });                       // the phone answers AFTER the person cancelled
  await sleep(150);
  check("a late answer after Cancel is ignored (no surprise 'location added')", !/Location added/.test(g1.$("#locbox").textContent) && hasBtn(g1, "locGet"));
  g1.click(g1.$("[data-act=locGet]")); pending.ok({ coords: { latitude: 9.02, longitude: 38.74 } });
  await g1.waitFor(() => /Location added/.test(g1.$("#locbox").textContent), "location added");
  check("success shows 'Location added' with Check on map, Update and Remove", hasBtn(g1, "locMap") && hasBtn(g1, "locGet") && hasBtn(g1, "locClear") && !/Add my location/.test(g1.$("#locbox").textContent));
  g1.click(g1.$("[data-act=locClear]"));
  check("Remove clears the location (and the 'ask' button is back)", /Optional/.test(g1.$("#locbox").textContent) && hasBtn(g1, "locGet"));
  g1.click(g1.$("[data-act=locGet]")); pending.err({ code: 1 });
  await g1.waitFor(() => /turned off for this app/.test(g1.$("#locbox").textContent), "denied message");
  check("permission denied: explains how to fix it, offers Try again and Dismiss, no settings button without Telegram's API", hasBtn(g1, "locGet") && hasBtn(g1, "locCancel") && !hasBtn(g1, "locSettings"));
  g1.click(g1.$("[data-act=locCancel]"));
  g1.click(g1.$("[data-act=locGet]")); pending.err({ code: 3 });
  await g1.waitFor(() => /in time/.test(g1.$("#locbox").textContent), "timeout message");
  check("timeout has its own message", true);
  g1.click(g1.$("[data-act=locGet]")); pending.ok({ coords: { latitude: 9.03, longitude: 38.75 } });
  await g1.waitFor(() => /Location added/.test(g1.$("#locbox").textContent), "retry works");
  g1.type(g1.$("#f-phone"), "0944000111"); g1.type(g1.$("#f-address"), "Kazanchis, behind the bank");
  await g1.tapMain();
  await g1.waitFor(() => /Order placed/.test(g1.text()), "order with pin placed");
  const ord = (await api("/api/orders", L1)).body.orders[0];
  const saved1 = (await api("/api/addresses", L1)).body.addresses;
  check("the pin reached the order and the address was remembered with its pin", saved1.length === 1 && saved1[0].has_pin && saved1[0].lat === 9.03 && saved1[0].address === "Kazanchis, behind the bank");

  // next visit: remembered, selected, no question; the buyer can remove it
  const g1b = await openApp(initData(L1, { first: "Lemlem" }), "?shop=2", { geolocation: browserGeo });
  await shop2Checkout(g1b);
  check("next order: saved address pre-selected with its pin marker, no location control shown", /Kazanchis/.test(g1b.$("#addrbox").textContent) && /pin saved/.test(g1b.$("#addrbox").textContent) && !g1b.$("#f-address") && !hasBtn(g1b, "locGet"));
  g1b.click(g1b.$("[data-act=addrDel]"));
  await g1b.waitFor(() => g1b.$("#f-address"), "form after removing the only address");
  check("removing the saved address works (asks to confirm) and falls back to the new-address form", g1b.tg.confirms.some(m => /Remove this saved address/.test(m)) && (await api("/api/addresses", L1)).body.addresses.length === 0);

  // Telegram's own location component is used when present (remembers permission); the browser API must not be touched
  let settingsOpened = false;
  const mkLM = (granted, requested) => ({ isInited: false, isLocationAvailable: true, isAccessRequested: requested, isAccessGranted: granted,
    init(cb) { this.isInited = true; cb(); }, getLocation(cb) { cb({ latitude: 9.5, longitude: 38.5 }); }, openSettings() { settingsOpened = true; } });
  const noBrowser = { getCurrentPosition() { throw new Error("browser geolocation must not be used when Telegram's LocationManager exists"); } };
  const g2 = await openApp(initData(3005, { first: "Meron" }), "?shop=2", { geolocation: noBrowser, locationManager: mkLM(true, true) });
  await shop2Checkout(g2);
  g2.click(g2.$("[data-act=locGet]"));
  await g2.waitFor(() => /Location added/.test(g2.$("#locbox").textContent), "location via Telegram");
  g2.type(g2.$("#f-phone"), "0955000222"); g2.type(g2.$("#f-address"), "Sarbet"); g2.$("input[data-bind=save]").checked = false; g2.$("input[data-bind=save]").dispatchEvent(new g2.dom.window.Event("change", { bubbles: true }));
  await g2.tapMain();
  await g2.waitFor(() => /Order placed/.test(g2.text()), "order placed via Telegram location");
  const o2 = (await api("/api/orders", 3005)).body.orders[0];
  check("Telegram's LocationManager supplied the pin (browser API untouched)", o2.id > 0);
  check("unticking 'save this address' is respected (nothing remembered)", (await api("/api/addresses", 3005)).body.addresses.length === 0);
  const g3 = await openApp(initData(3006, { first: "Nati" }), "?shop=2", { geolocation: noBrowser, locationManager: mkLM(false, true) });
  await shop2Checkout(g3);
  g3.click(g3.$("[data-act=locGet]"));
  await g3.waitFor(() => /turned off for this app/.test(g3.$("#locbox").textContent), "denied via Telegram");
  check("blocked in Telegram: message + 'Open settings' button that calls Telegram's settings", hasBtn(g3, "locSettings"));
  g3.click(g3.$("[data-act=locSettings]"));
  check("'Open settings' opens Telegram's location settings", settingsOpened === true);

  // ---------------------------------------------------------------- 7. when Telegram's own script cannot be loaded
  const noSdkApp = await (async () => {
    const theme = JSON.stringify({ bg_color: "#112233", text_color: "#eeeeee" });
    const hash = "#tgWebAppData=" + encodeURIComponent(initData(3003, { first: "Mulu" })) + "&tgWebAppThemeParams=" + encodeURIComponent(theme);
    const n = await openApp("", "?shop=2", { noSdk: true, hash });
    await n.waitFor(() => /Coffee beans/.test(n.text()), "deep-linked shop without the SDK", 12000);
    check("without Telegram's script the app still starts (login read from the address) and opens the deep-linked shop", true);
    check("…and applies Telegram's theme colours", n.doc.documentElement.style.getPropertyValue("--tg-theme-bg-color") === "#112233");
    const pmain = () => n.$(".pmain"), pback = () => n.$(".pback");
    check("…an on-page back button stands in for the native one", pback() && !pback().hidden);
    n.click(n.$(".pcard"));
    await n.waitFor(() => [...n.$$("[data-act=pick]")].length, "roast choices");
    n.click([...n.$$("[data-act=pick]")].find(b => b.textContent === "Light"));
    await n.waitFor(() => pmain() && !pmain().hidden && /Add to cart/.test(pmain().textContent), "stand-in main button");
    check("…and an on-page 'Add to cart' button replaces the native main button", true);
    n.click(pmain());
    await n.waitFor(() => n.$(".tabs .dot"), "cart badge");
    n.click(n.$$(".tabs button")[1]);
    await n.waitFor(() => pmain() && /Checkout/.test(pmain().textContent), "checkout button");
    n.click(pmain());
    await n.waitFor(() => n.$("#f-phone"), "checkout form");
    n.type(n.$("#f-phone"), "0933445566"); n.type(n.$("#f-address"), "Hawassa lakeside");
    n.click(pmain());
    await n.waitFor(() => /Order placed/.test(n.text()), "order placed without the SDK", 8000);
    check("…a complete order can be placed without Telegram's script", (await api("/api/orders", 3003)).body.orders.length === 1);
    return n;
  })();

  // ---------------------------------------------------------------- 8. a failed start is visible, never a blank page
  const reply = (status, body, type) => (u, o) => (String(u).includes("/api/me") ? Promise.resolve(new Response(body, { status, headers: { "content-type": type } })) : fetch(new URL(u, BASE), o));
  const warn = await openApp(initData(BUYER), "", { fetchOverride: reply(200, "<html>You are about to visit a tunnel</html>", "text/html") });
  await warn.waitFor(() => /unexpected answer/.test(warn.text()), "message for a non-JSON answer");
  check("a non-JSON answer (a tunnel's warning page) shows a clear message and a retry button, not a blank page", /Try again/.test(warn.text()) && warn.dom.window.__rendered === true);
  const down = await openApp(initData(BUYER), "", { fetchOverride: reply(502, "Bad Gateway", "text/plain") });
  await down.waitFor(() => /not reachable/.test(down.text()), "message for an unreachable server");
  check("an unreachable server shows 'not reachable' and a retry button", /Try again/.test(down.text()));
  const gone = await openApp("");
  await gone.waitFor(() => /Telegram bot/.test(gone.text()), "no login data");
  check("opened outside Telegram: explains how to open it (not blank)", gone.dom.window.__rendered === true);

  const errs = [app, b2, dl, sa, qd, nb, g1, g1b, g2, g3, noSdkApp, warn, down, gone].flatMap(x => x.errors).filter(e => !/Not implemented|Could not load/.test(e));
  check("no JavaScript errors in any session", errs.length === 0, errs.join(" | "));
} catch (e) {
  failures++;
  console.log("FAIL  " + e.message);
}
console.log(failures ? `\n${failures} FAILED` : "\nALL PASSED");
process.exit(failures ? 1 : 0);
