/* Seller dashboard. Loaded by index.html only for shop owners; it extends the shared app object (state, views, actions).
   Every figure and every change goes through /api/seller/*, where the server derives the shop from the signed login. */
(() => {
"use strict";
const X = window.__app;
if (!X || !X.S || !X.S.me || !X.S.me.is_seller) return;
const { S, V, A, TXT, W, api, t, esc, money, moneyText, draw, go, back, tab, setMain, clearMain, toast, fail, awn, initial, setHtml, hooks, ask, buzz } = X;

/* ---------- text ---------- */
Object.assign(TXT.en, {
  sOverview: "Overview", sOrders: "Orders", sProducts: "Products", sSettings: "Settings",
  newOrders: "New orders", toConfirm: "Payments to confirm", ordersToday: "Orders today", sales30: "Sales, last 30 days",
  toPack: "To pack", onTheWay: "On the way", disputes: "Open disputes", delivered: "Delivered orders",
  plan: "Plan", planUntil: "until {d}", productsUsed: "{u} of {l} products", unlimited: "unlimited", planHint: "To change your plan or get verified, open the bot and use its menu: My plan, Get verified.",
  shareLink: "Your shop link", copy: "Copy link", copied: "Link copied",
  f_todo: "To do", f_payment: "Payments", f_shipped: "On the way", f_done: "Done", f_all: "All", noOrdersS: "No orders here",
  sst_placed: "New", sst_accepted: "Accepted", sst_packed: "Packed", sst_shipped: "On the way", sst_delivered: "Delivered", sst_cancelled: "Cancelled", sst_awaiting_payment: "Waiting for payment",
  do_accepted: "Accept order", do_packed: "Mark as packed", do_shipped: "Mark as shipped", cancel: "Cancel order", cancelAsk: "Cancel this order? The buyer is told and the stock goes back.",
  call: "Call", map: "Open map", payCod: "Pay on delivery", payPaid: "Paid", payReviewS: "Confirm this payment", payAwait: "Waiting for the buyer to pay", payDisputed: "Payment dispute",
  reference: "Reference", showShot: "Show screenshot", got: "Money received", notGot: "Not received", confirmPayHint: "Check your bank or wallet app before answering.",
  addProduct: "Add product", editProduct: "Edit product", noProductsS: "No products yet. Add your first one.", hiddenTag: "Hidden", stockN: "{n} in stock",
  price: "Price (ETB)", pname: "Name", descr: "Description", category: "Category", none: "None", stockLabel: "Stock", addPhotos: "Add photos", photosHint: "Up to {n} photos. The first one is the cover.", makeCover: "Make cover", removePhoto: "Remove photo", tooManyPhotos: "A product can have at most {n} photos.",
  save: "Save", saved: "Saved", hide: "Hide from buyers", show: "Show to buyers", uploading: "Uploading photo",
  shopInfo: "Shop details", sname: "Shop name", city: "City", sphone: "Phone", codTitle: "Cash on delivery", codOn: "On: buyers can pay when the order arrives", codOff: "Off: buyers must pay first",
  zones: "Delivery zones", zonesHint: "No zones means free delivery everywhere.", zoneName: "Zone name", zoneFee: "Fee (ETB, 0 = free)", add: "Add",
  accounts: "Payment accounts", accountsHint: "Buyers pay you directly to these accounts.", provider: "Bank or wallet", number: "Account number", walletNumber: "Wallet phone number",
  holder: "Account holder name", bankName: "Bank name", del: "Delete",
  s_title: "Enter a product name.", s_price: "Enter a price above 0.", s_stock: "Enter a stock number, 0 or more.", s_category: "Pick a valid category.",
  s_plan_limit: "Your plan's product limit is reached. Upgrade in the bot (menu: My plan) to add more.", s_need_account: "Add a payment account first: buyers must always have a way to pay.",
  s_bad_state: "This order just changed. Reload and try again.", s_phone: "Enter a valid Ethiopian phone number.", s_number: "Enter a valid number.", s_label: "Enter the bank name.",
  s_holder: "Enter the account holder name.", s_fee: "Enter a fee of 0 or more.", s_name: "Enter a name.", s_city: "Enter the city.", s_too_large: "That photo is too large (5 MB max).",
  s_bad_image: "Please use a JPG or PNG photo.", s_upload_failed: "The photo could not be uploaded. Try again.", s_not_a_seller: "Your shop is not active.",
  s_too_many_photos: "A product can have at most 8 photos.",
  s_options: "Check the options: each needs a name and at least one value, with no value twice (at most 2 options, 12 values each).",
  s_variants: "Fill in a price and stock for the product.", s_variant_values: "A row of the table doesn't match the options. Check the option values.",
  s_variant_duplicate: "Two rows have the same combination.", s_variant_none_active: "At least one combination must be available.",
  s_condition: "Pick the condition.", s_plan_promotions: "Discount codes and sale prices are part of the Basic and Pro plans. Upgrade in the bot: 💎 My plan.",
  s_plan_insights: "Order export is part of the Basic and Pro plans. Upgrade in the bot: 💎 My plan.", s_plan_staff: "Your plan's helper limit is reached. Upgrade in the bot: 💎 My plan.",
  s_plan_posts: "Your plan's channel posts for today are used up. Try later, or upgrade in the bot: 💎 My plan.", s_compare_at: "The old price must be above the price (leave it empty if there's no sale).", s_free_delivery_over: "Enter an amount, or leave it empty.",
  s_code_code: "Codes are 3-20 letters, digits, - or _.", s_code_value: "Enter a discount above 0 (at most 90%).", s_code_min: "Check the minimum order.", s_code_uses: "The use limit must be 1 or more.", s_code_days: "Expiry must be 1-365 days.", s_code_taken: "You already have a code with that name.", s_value: "Enter the discount.",
  courierLink: "Courier link", courierCopied: "Courier link copied. Send it to whoever delivers.",
  byKmTitle: "Delivery fee by distance", byKmHint: "For buyers who share their location: base fee + fee per km (straight line from your shop, so set the per-km rate a little higher than road distance would need), up to a maximum distance. Buyers without a location choose a zone above, so keep at least one zone.",
  pickupPin: "Your shop's location (latitude, longitude)", pinHere: "Use where I am", pinFailed: "Couldn't get your location. Type it, or allow location access.",
  kmBase: "Base fee", kmFee: "Per km", kmMax: "Max km", s_pickup: "Enter the location as: latitude, longitude", s_km_base_fee: "Check the base fee.", s_km_fee: "Check the fee per km.", s_km_max: "Max distance must be 1-1000 km.",
  exportOrders: "Export orders (CSV)", exportSent: "Sent to your chat with the bot.", lowStockAt: "Low-stock alert at (items left)", s_low_stock_at: "Enter a number from 0 to 1000.",
  oldPrice: "Old price (sale)", oldPriceHint: "Optional: shown crossed out", freeOver: "Free delivery from (ETB)", freeOverHint: "Empty = always charge the zone fee",
  codesTitle: "Discount codes", codesHint: "Buyers enter a code at checkout. It comes off the items, not delivery.", codeUses: "used {n}", codeMin: "min {a}", codeUntil: "until {d}", codePause: "Pause", codeResume: "Resume",
  codeName: "Code, e.g. EID10", codeValue: "Discount", codeKind: "Percent or ETB", codeMinLabel: "Minimum order (optional)", codeUsesLabel: "Use limit (optional)", codeDaysLabel: "Valid for days (optional)", codeCreate: "Create code", s_no_channel: "Link your channel first (Settings → Channel).", s_hidden_product: "This product is hidden. Show it first, then post it.", s_post_failed: "The post couldn't be sent. Check the bot is still an admin of your channel.",
  channelTitle: "Channel", channelLinkedHint: "Post products from each product's page. Posts update themselves when a product sells out or changes.",
  channelHowTo: "Link your Telegram channel: open it → Administrators → Add administrator → @{bot}, allow Post messages and Edit messages of others. The bot confirms in the chat.",
  channelUnlink: "Unlink channel", channelUnlinkAsk: "Unlink this channel? The bot leaves it, and its posts stop updating.", postToChannel: "Post to channel", posted: "Posted to your channel", s_owner_only: "Only the shop owner can do this.",
  staffTitle: "Staff", staffHint: "Helpers can handle orders, products and payment confirmations. Payment accounts, plan, staff and these settings stay with you.",
  inviteStaff: "Invite a helper", inviteLink: "Send this link to your helper. It works once, for {h} hours:", staffRemoveAsk: "Remove this helper from your shop?", s_links: "Check the links: give your username on that site (e.g. @my_shop), or a link to your page there.",
  profile: "Shop profile", profileHint: "Buyers see this on your shop page and in the bot.", logo: "Logo", cover: "Cover picture",
  addPic: "Choose picture", changePic: "Change picture", shopAddress: "Shop address", hours: "Opening hours", hoursHint: "e.g. Mon–Sat 9:00–19:00",
  policy: "Delivery and returns", policyHint: "e.g. Delivery in Addis within 24 h. Returns within 3 days.",
  linksHint: "Your pages elsewhere: type your username on each site.",
  s_attributes: "A product can have at most 20 details.",
  brand: "Brand", condition: "Condition", priceStock: "Price and stock", sku: "Code (optional)", available: "Available",
  hasOptions: "This product comes in options (e.g. sizes or colors)", optName: "Option name, e.g. Size", optValues: "Values separated by commas, e.g. S, M, L",
  addOption: "Add option", removeOption: "Remove option", variantsHint: "One row per combination, each with its own price and stock. Untick the ones you don't have.",
  detailsTitle: "Details", detailsHint: "Shown to buyers as a table. Leave a value empty to skip it.", addDetail: "Add detail", detailName: "Name", detailValue: "Value"
});
Object.assign(TXT.am, {
  sOverview: "አጠቃላይ", sOrders: "ትዕዛዞች", sProducts: "ምርቶች", sSettings: "ቅንብር", newOrders: "አዲስ ትዕዛዞች", toConfirm: "የሚረጋገጡ ክፍያዎች", ordersToday: "የዛሬ ትዕዛዞች", sales30: "የ30 ቀን ሽያጭ",
  f_todo: "የሚሰሩ", f_payment: "ክፍያዎች", f_shipped: "በመንገድ ላይ", f_done: "የተጠናቀቁ", noOrdersS: "እዚህ ትዕዛዝ የለም",
  sst_placed: "አዲስ", sst_accepted: "ተቀባይነት አግኝቷል", sst_packed: "ተጠቅልሏል", sst_shipped: "በመንገድ ላይ", sst_delivered: "ደርሷል", sst_cancelled: "ተሰርዟል",
  do_accepted: "ትዕዛዙን ተቀበል", do_packed: "ተጠቅልሏል በል", do_shipped: "ተልኳል በል", call: "ደውል", got: "ገንዘቡ ደርሶኛል", notGot: "አልደረሰኝም", cancel: "ትዕዛዝ ሰርዝ",
  addProduct: "ምርት ጨምር", save: "አስቀምጥ", saved: "ተቀምጧል", price: "ዋጋ (ብር)", pname: "ስም", descr: "መግለጫ", category: "ምድብ", stockLabel: "ክምችት",
  zones: "የመላኪያ ዞኖች", accounts: "የክፍያ አካውንቶች", add: "ጨምር", del: "ሰርዝ", copy: "ሊንክ ቅዳ", copied: "ሊንክ ተቀድቷል", codTitle: "ሲደርስ በጥሬ ገንዘብ",
  courierLink: "የመልዕክተኛ ሊንክ", courierCopied: "የመልዕክተኛ ሊንክ ተቀድቷል። ለሚያደርሰው ሰው ይላኩት።",
  byKmTitle: "በርቀት የሚሰላ መላኪያ", byKmHint: "ሎኬሽን ለሚያጋሩ ገዢዎች፦ መነሻ ክፍያ + በኪ.ሜ ክፍያ (ከሱቅዎ ቀጥታ መስመር ስለሆነ ከመንገድ ርቀት ትንሽ ከፍ ያድርጉት)፣ እስከ ከፍተኛ ርቀት። ሎኬሽን የማያጋሩ ገዢዎች ከላይ ዞን ይመርጣሉ፣ ስለዚህ ቢያንስ አንድ ዞን ይኑርዎት።",
  pickupPin: "የሱቅዎ ሎኬሽን (ላቲቲዩድ፣ ሎንጊቲዩድ)", pinHere: "ያለሁበትን ተጠቀም", pinFailed: "ሎኬሽንዎን ማግኘት አልተቻለም። ይጻፉት ወይም ሎኬሽን ይፍቀዱ።",
  kmBase: "መነሻ ክፍያ", kmFee: "በኪ.ሜ", kmMax: "ከፍተኛ ኪ.ሜ",
  exportOrders: "ትዕዛዞችን አውጣ (CSV)", exportSent: "ከቦቱ ጋር ባለው ቻትዎ ተልኳል።", lowStockAt: "ክምችት ሲቀር ማሳወቂያ (የቀሩ ብዛት)",
  oldPrice: "የቀድሞ ዋጋ (ቅናሽ)", oldPriceHint: "አማራጭ፦ ተሰርዞ ይታያል", freeOver: "ከዚህ ጀምሮ መላኪያ ነፃ (ብር)", freeOverHint: "ባዶ = ሁልጊዜ የዞኑ ክፍያ",
  codesTitle: "የቅናሽ ኮዶች", codesHint: "ገዢዎች ሲያዝዙ ኮድ ያስገባሉ። ቅናሹ ከዕቃዎቹ እንጂ ከመላኪያ አይቀነስም።", codeUses: "{n} ጊዜ ተጠቅሟል", codeMin: "ቢያንስ {a}", codeUntil: "እስከ {d}", codePause: "አቁም", codeResume: "ቀጥል",
  codeName: "ኮድ፣ ለምሳሌ EID10", codeValue: "ቅናሽ", codeKind: "በመቶ ወይም በብር", codeMinLabel: "ዝቅተኛ ትዕዛዝ (አማራጭ)", codeUsesLabel: "የአጠቃቀም ገደብ (አማራጭ)", codeDaysLabel: "ለስንት ቀን (አማራጭ)", codeCreate: "ኮድ ፍጠር",
  channelTitle: "ቻናል", channelLinkedHint: "ምርቶችን ከእያንዳንዱ ምርት ገጽ ይለጥፉ። ምርቱ ሲያልቅ ወይም ሲቀየር ልጥፎቹ ራሳቸው ይዘምናሉ።",
  channelHowTo: "የቴሌግራም ቻናልዎን ያገናኙ፦ ቻናሉን ይክፈቱ → Administrators → Add administrator → @{bot}፣ Post messages እና Edit messages of others ይፍቀዱ። ቦቱ በቻቱ ያረጋግጣል።",
  channelUnlink: "ቻናሉን አላቅቅ", channelUnlinkAsk: "ይህን ቻናል ያላቅቁ? ቦቱ ከቻናሉ ይወጣል፣ ልጥፎቹም መዘመን ያቆማሉ።", postToChannel: "ወደ ቻናል ለጥፍ", posted: "ወደ ቻናልዎ ተለጥፏል",
  staffTitle: "ሰራተኞች", staffHint: "ረዳቶች ትዕዛዞችን፣ ምርቶችንና የክፍያ ማረጋገጫዎችን ማስተናገድ ይችላሉ። የክፍያ አካውንቶች፣ ፕላን፣ ሰራተኞችና እነዚህ ቅንብሮች በእርስዎ እጅ ይቆያሉ።",
  inviteStaff: "ረዳት ጋብዝ", inviteLink: "ይህን ሊንክ ለረዳትዎ ይላኩ። አንድ ጊዜ፣ ለ{h} ሰዓት ይሰራል፦", staffRemoveAsk: "ይህን ረዳት ከሱቅዎ ያስወግዱ?",
  profile: "የሱቅ መገለጫ", profileHint: "ገዢዎች ይህን በሱቅዎ ገጽና በቦቱ ላይ ያያሉ።", logo: "ሎጎ", cover: "የሽፋን ምስል",
  addPic: "ምስል ምረጥ", changePic: "ምስል ቀይር", shopAddress: "የሱቅ አድራሻ", hours: "የስራ ሰዓት", hoursHint: "ለምሳሌ ሰኞ–ቅዳሜ 3:00–1:00",
  policy: "መላኪያና መመለሻ", policyHint: "ለምሳሌ በአዲስ አበባ በ24 ሰዓት ውስጥ ይደርሳል። በ3 ቀን ውስጥ መመለስ ይቻላል።",
  linksHint: "ሌሎች ገጾችዎ፦ በእያንዳንዱ ገጽ ያለዎትን የተጠቃሚ ስም ይጻፉ።",
  brand: "ብራንድ", condition: "ሁኔታ", priceStock: "ዋጋና ክምችት", sku: "ኮድ (አማራጭ)", available: "አለ",
  hasOptions: "ይህ ምርት አማራጮች አሉት (ለምሳሌ መጠን ወይም ቀለም)", optName: "የአማራጭ ስም፣ ለምሳሌ መጠን", optValues: "እሴቶች በኮማ ተለያይተው፣ ለምሳሌ S, M, L",
  addOption: "አማራጭ ጨምር", removeOption: "አማራጭ አስወግድ", variantsHint: "ለእያንዳንዱ ጥምረት አንድ ረድፍ፣ በራሱ ዋጋና ክምችት። የሌሉዎትን ምልክት ያንሱ።",
  detailsTitle: "ዝርዝር", detailsHint: "ለገዢዎች በሰንጠረዥ ይታያል። ባዶ የተተወ አይታይም።", addDetail: "ዝርዝር ጨምር", detailName: "ስም", detailValue: "እሴት",
  addPhotos: "ፎቶ ጨምር", photosHint: "እስከ {n} ፎቶ። የመጀመሪያው ዋና ፎቶ ነው።", makeCover: "ዋና ፎቶ አድርግ", removePhoto: "ፎቶ አስወግድ", tooManyPhotos: "አንድ ምርት ከ{n} በላይ ፎቶ ሊኖረው አይችልም።"
});
const STATUS_COLOR = { placed: "var(--clay)", shipped: "var(--saffron)", delivered: "var(--leaf)" };
const serr = e => { const k = "s_" + (e && e.message); const known = (TXT[X.lang] && TXT[X.lang][k]) || TXT.en[k]; return known ? t(k) : t("e_generic"); };
const fail2 = e => { if (e && e.status === 401) return fail(e); toast(serr(e)); };

/* ---------- state ---------- */
S.sel = { tab: "overview", ov: null, orders: null, ofilter: "todo", omore: false, opage: 0, products: null, quota: null, pq: "", pmore: false, ppage: 0,
  settings: null, edit: null, queue: [], busy: false, invite: null,   // queue: photos picked but not uploaded yet [{file, url}]
  sf: { aprov: "telebirr", anum: "", aholder: "", alabel: "", zname: "", zfee: "", name: "", description: "", city: "", phone: "" } };
const T = S.sel;
const when = iso => new Date(iso).toLocaleString(X.lang === "am" ? "am-ET" : "en-GB", { dateStyle: "short", timeStyle: "short" });

/* ---------- loading ---------- */
async function loadOverview() { try { T.ov = await api("/api/seller/overview"); } catch (e) { fail2(e); } if (S.view === "seller") draw(); }
async function loadOrders(more) {
  if (!more) { T.opage = 0; T.orders = null; if (S.view === "seller") draw(); }
  try {
    const d = await api(`/api/seller/orders?filter=${T.ofilter}&page=${T.opage}`);
    T.orders = (more ? T.orders || [] : []).concat(d.orders); T.omore = d.has_more;
  } catch (e) { fail2(e); T.orders = T.orders || []; }
  if (S.view === "seller") draw();
}
async function loadProducts(more) {
  if (!more) T.ppage = 0;
  try {
    const d = await api(`/api/seller/products?page=${T.ppage}&q=${encodeURIComponent(T.pq.trim())}`);
    T.products = (more ? T.products || [] : []).concat(d.items); T.pmore = d.has_more; T.quota = d.quota;
  } catch (e) { fail2(e); T.products = T.products || []; }
  if (S.view === "seller") { if (more || !document.getElementById("splist")) draw(); else setHtml("splist", productList()); }
}
function applySettings(d) {
  T.settings = d;
  Object.assign(T.sf, { name: d.shop.name, description: d.shop.description, city: d.shop.city, phone: d.shop.phone,
    address: d.shop.address, hours: d.shop.hours, policy: d.shop.policy,
    free: d.shop.free_delivery_over == null ? "" : String(d.shop.free_delivery_over), low: String(d.shop.low_stock_at),
    pin: d.shop.pickup ? `${d.shop.pickup.lat}, ${d.shop.pickup.lng}` : "",
    kmBase: d.shop.km_base_fee == null ? "" : String(d.shop.km_base_fee), kmFee: d.shop.km_fee == null ? "" : String(d.shop.km_fee),
    kmMax: d.shop.km_max == null ? "" : String(d.shop.km_max) });
  for (const k of LINK_KINDS) T.sf["l_" + k] = d.shop.links[k] || "";
}
const LINK_KINDS = ["telegram", "instagram", "tiktok", "facebook"];
async function loadSettings() {
  try { applySettings(await api("/api/seller/settings")); } catch (e) { fail2(e); }
  if (S.view === "seller") draw();
}
function loadTab(name) {
  T.tab = name;
  if (name === "overview") loadOverview(); else if (name === "orders") loadOrders(false); else if (name === "products") loadProducts(false); else if (!T.settings) loadSettings();   // loaded once: reloading would overwrite what the seller is typing
  draw();
}
hooks.seller = () => loadTab(T.tab);

/* ---------- views ---------- */
const spin = () => `<span class="spin" role="status"></span>`;
/* staff run orders and products; money, plan, staff and shop settings are the owner's, so staff get no Settings tab */
const isOwner = () => (S.me && S.me.seller_role) === "owner";
const subtabs = () => `<div class="cats" role="tablist" style="margin-top:12px">${[["overview", "sOverview"], ["orders", "sOrders"], ["products", "sProducts"], ...(isOwner() ? [["settings", "sSettings"]] : [])].map(([k, label]) =>
  `<button class="cat" role="tab" data-act="sTab" data-v="${k}" aria-pressed="${T.tab === k}">${t(label)}${k === "orders" && T.ov && T.ov.todo.new ? ` <b style="color:${T.tab === k ? "inherit" : "var(--clay)"}">${T.ov.todo.new}</b>` : ""}</button>`).join("")}</div>`;
const shopHead = () => {
  const s = (T.ov && T.ov.shop) || (T.settings && T.settings.shop) || { name: "" };
  return `<div class="band awning" ${awn((T.ov && T.ov.shop.id) || 1)}></div><h1>${esc(s.name)}</h1>`;
};

V.seller = function () {
  clearMain();
  let body = "";
  if (T.tab === "overview") body = overviewHtml();
  else if (T.tab === "orders") body = ordersHtml();
  else if (T.tab === "products") { setMain(t("addProduct"), newProduct); body = productsHtml(); }
  else body = settingsHtml();
  return `<div class="page">${shopHead()}${subtabs()}${body}</div>`;
};

function tile(label, value, attrs) {
  return `<button class="stall" ${attrs ? `data-act="sGo" ${attrs}` : ""} style="display:block;border:1px solid var(--line);border-radius:14px;padding:12px;margin:0">
    <span class="muted small" style="display:block">${label}</span><span class="price" style="font-size:22px;display:block;margin-top:2px">${value}</span></button>`;
}
function overviewHtml() {
  const d = T.ov;
  if (!d) return spin();
  const todo = d.todo, alerts = [];
  if (todo.payments) alerts.push(`<button class="btn" data-act="sGo" data-tab="orders" data-f="payment">${t("toConfirm")}: ${todo.payments}</button>`);
  if (todo.disputes) alerts.push(`<p class="muted small" style="margin:0">${t("disputes")}: ${todo.disputes}</p>`);
  const planLine = `${esc(d.plan.name)}${d.plan.until ? ", " + t("planUntil", { d: new Date(d.plan.until).toLocaleDateString(X.lang === "am" ? "am-ET" : "en-GB") }) : ""}`;
  const prods = d.plan.unlimited ? `${d.plan.products_used}, ${t("unlimited")}` : t("productsUsed", { u: d.plan.products_used, l: d.plan.products_limit });
  return `<div class="chips" style="margin-top:0">${d.shop.verified ? `<span class="chip ok">✔ ${t("verified")}</span>` : ""}
      <span class="chip">${d.shop.rating_count ? `★ ${d.shop.rating.toFixed(1)} (${d.shop.rating_count})` : t("noReviews")}</span></div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:14px 0">
      ${tile(t("newOrders"), todo.new, 'data-tab="orders" data-f="todo"')}${tile(t("toConfirm"), todo.payments, 'data-tab="orders" data-f="payment"')}
      ${tile(t("toPack"), todo.pack, 'data-tab="orders" data-f="todo"')}${tile(t("onTheWay"), todo.shipped, 'data-tab="orders" data-f="shipped"')}
      ${tile(t("ordersToday"), d.stats.today)}${tile(t("sales30"), moneyText(d.stats.sales_30d))}</div>
    <div style="display:grid;gap:10px">${alerts.join("")}</div>
    <div class="sum"><div><span>${t("plan")}</span><span>${planLine}</span></div><div><span>${t("sProducts")}</span><span>${prods}</span></div><div><span>${t("delivered")}</span><span>${d.stats.delivered}</span></div></div>
    <p class="muted small">${t("planHint")}</p>
    <button class="btn alt" data-act="sCopy">${t("copy")}</button>
    <button class="btn alt" data-act="sExport" style="margin-top:8px">📄 ${t("exportOrders")}</button>`;
}

function ordersHtml() {
  const chips = `<div class="cats" style="margin-top:6px">${["todo", "payment", "shipped", "done", "all"].map(f => `<button class="cat" data-act="sFilter" data-f="${f}" aria-pressed="${T.ofilter === f}">${t("f_" + f)}</button>`).join("")}</div>`;
  if (!T.orders) return chips + spin();
  if (!T.orders.length) return chips + `<div class="empty"><p class="muted">${t("noOrdersS")}</p></div>`;
  return chips + T.orders.map(orderCard).join("") + (T.omore ? `<p><button class="btn alt" data-act="sOrdersMore">${t("more")}</button></p>` : "");
}
function orderCard(o) {
  const items = o.items.map(i => `<div class="small">${i.qty} × ${esc(i.title)}</div>`).join("");
  const payState = o.payment_method === "cod" ? t("payCod") : o.payment_status === "paid" ? t("payPaid") : o.payment_status === "review" ? t("payReviewS")
    : o.payment_status === "disputed" ? t("payDisputed") : o.payment_status === "expired" ? "" : t("payAwait");
  const loc = o.lat != null ? `<button class="ghost small" data-act="sMap" data-lat="${o.lat}" data-lng="${o.lng}">${t("map")}</button>` : "";
  const phone = esc(o.phone), pend = o.pending_payment;
  const pp = pend ? `<div class="sum" style="margin:10px 0 0"><div><span>${t("reference")}</span><span>${esc(pend.reference)}</span></div>
      <div><span>${esc(pend.provider)}</span><span>${moneyText(o.total)}</span></div><p class="muted small" style="margin:6px 0">${t("confirmPayHint")}</p>
      <div style="display:grid;gap:8px">${pend.has_screenshot ? `<button class="btn alt" data-act="sShot" data-id="${pend.id}">${t("showShot")}</button>` : ""}
      <button class="btn" data-act="sPay" data-id="${pend.id}" data-v="1">${t("got")}</button>
      <button class="btn danger" data-act="sPay" data-id="${pend.id}" data-v="0">${t("notGot")}</button></div></div>` : "";
  const next = o.next_status ? `<button class="btn" data-act="sNext" data-id="${o.id}" data-s="${o.next_status}">${t("do_" + o.next_status)}</button>` : "";
  const cancel = o.can_cancel ? `<button class="btn danger" data-act="sCancel" data-id="${o.id}">${t("cancel")}</button>` : "";
  const courierBtn = ["accepted", "packed", "shipped"].includes(o.status) ? `<button class="btn alt" data-act="sCourier" data-id="${o.id}">🛵 ${t("courierLink")}</button>` : "";
  return `<div class="order"><div class="band awning" ${awn(o.id)}></div><div class="in">
    <div class="top"><b>#${esc(o.code)}</b><span class="status" style="color:${STATUS_COLOR[o.status] || "inherit"}">${t("sst_" + o.status)}</span></div>
    <div class="muted small">${when(o.created_at)}</div>
    <div style="margin:8px 0">${items}</div>
    <div class="price">${money(o.total)}</div><div class="small muted">${o.delivery_zone ? esc(o.delivery_zone) + ", " : ""}${esc(o.payment_label || t("cod"))}${payState ? ", " + payState : ""}</div>
    <div style="margin-top:10px"><div>${esc(o.buyer)}</div><div class="small">${esc(o.address)}</div>
      <div style="display:flex;gap:8px;margin-top:8px;flex-wrap:wrap"><a class="ghost small" style="text-decoration:none;color:inherit" href="tel:${phone}">${t("call")} ${phone}</a>${loc}</div></div>
    ${pp}<div style="display:grid;gap:8px;margin-top:12px">${next}${courierBtn}${cancel}</div></div></div>`;
}

function productList() {
  if (!T.products) return spin();
  if (!T.products.length) return `<div class="empty"><p class="muted">${t("noProductsS")}</p></div>`;
  return T.products.map(p => `<button class="stall" data-act="sEdit" data-id="${p.id}" style="opacity:${p.status === "hidden" ? .55 : 1}">
    <span class="tile awning" ${awn(p.shop_id)} style="width:52px;height:52px">${p.photos.length ? `<img alt="" src="/api/photos/${p.photos[0]}" style="width:100%;height:100%;object-fit:cover;border-radius:12px">` : `<b>${initial(p.title)}</b>`}</span>
    <span class="grow"><span class="name" style="font-size:15px">${esc(p.title)}</span><span class="muted small" style="display:block">${t("stockN", { n: p.stock })}${p.status === "hidden" ? ", " + t("hiddenTag") : ""}</span></span>
    <span class="price">${p.price_varies ? `<small>${t("from")}</small> ` : ""}${money(p.price)}</span></button>`).join("") + (T.pmore ? `<p><button class="btn alt" data-act="sProdMore">${t("more")}</button></p>` : "");
}
function productsHtml() {
  const q = T.quota ? `<p class="muted small" style="margin:4px 0">${T.quota.unlimited ? `${T.products ? T.products.length : 0}` : t("productsUsed", { u: T.quota.used, l: T.quota.limit })}</p>` : "";
  return `<input id="spq" class="search" type="search" placeholder="${t("search")}" value="${esc(T.pq)}" aria-label="${t("search")}">${q}<div id="splist">${productList()}</div>`;
}

function settingsHtml() {
  const d = T.settings, f = T.sf;
  if (!d) return spin();
  const prov = d.providers.find(p => p.key === f.aprov) || d.providers[0];
  return `<h2>${t("shopInfo")}</h2>
    <div class="field"><label for="sf-name">${t("sname")}</label><input id="sf-name" type="text" data-sf="name" data-scope="sf" value="${esc(f.name)}" maxlength="100"></div>
    <div class="field"><label for="sf-desc">${t("descr")}</label><textarea id="sf-desc" data-sf="description" data-scope="sf" maxlength="500">${esc(f.description)}</textarea></div>
    <div class="field"><label for="sf-city">${t("city")}</label><input id="sf-city" type="text" data-sf="city" data-scope="sf" value="${esc(f.city)}" maxlength="60"></div>
    <div class="field"><label for="sf-phone">${t("sphone")}</label><input id="sf-phone" type="tel" data-sf="phone" data-scope="sf" value="${esc(f.phone)}"></div>
    <button class="btn" data-act="sSaveInfo">${t("save")}</button>
    <h2>${t("profile")}</h2><p class="muted small">${t("profileHint")}</p>
    ${imageField("logo", d.shop.logo)}${imageField("cover", d.shop.cover)}
    <div class="field"><label for="sf-address">${t("shopAddress")}</label><input id="sf-address" type="text" data-sf="address" data-scope="sf" value="${esc(f.address)}" maxlength="200"></div>
    <div class="field"><label for="sf-hours">${t("hours")}</label><input id="sf-hours" type="text" data-sf="hours" data-scope="sf" value="${esc(f.hours)}" maxlength="120" placeholder="${t("hoursHint")}"></div>
    <div class="field"><label for="sf-policy">${t("policy")}</label><textarea id="sf-policy" data-sf="policy" data-scope="sf" maxlength="500" placeholder="${t("policyHint")}">${esc(f.policy)}</textarea></div>
    <p class="muted small">${t("linksHint")}</p>
    ${LINK_KINDS.map(k => `<div class="field"><label for="sf-l-${k}">${t("link_" + k)}</label><input id="sf-l-${k}" type="text" data-sf="l_${k}" data-scope="sf" value="${esc(f["l_" + k])}" maxlength="100" placeholder="@username"></div>`).join("")}
    <button class="btn" data-act="sSaveProfile">${t("save")}</button>
    <h2>${t("codTitle")}</h2>
    <button class="opt" data-act="sCod" style="width:100%;background:none;text-align:left" aria-pressed="${d.shop.accept_cod}"><input type="checkbox" tabindex="-1" ${d.shop.accept_cod ? "checked" : ""} style="pointer-events:none">${d.shop.accept_cod ? t("codOn") : t("codOff")}</button>
    <h2>${t("codesTitle")}</h2><p class="muted small">${t("codesHint")}</p>
    ${d.discount_codes.map(c => `<div class="line"><div class="grow"><div>${c.active ? "✅" : "⏸"} <b>${esc(c.code)}</b> −${c.kind === "percent" ? c.value + "%" : moneyText(c.value)}</div><div class="muted small">${t("codeUses", { n: c.used })}${c.max_uses ? " / " + c.max_uses : ""}${c.min_subtotal ? ", " + t("codeMin", { a: moneyText(c.min_subtotal) }) : ""}${c.expires_at ? ", " + t("codeUntil", { d: new Date(c.expires_at).toLocaleDateString() }) : ""}</div></div><button class="ghost small" data-act="sCodeToggle" data-id="${c.id}">${c.active ? t("codePause") : t("codeResume")}</button></div>`).join("")}
    <div class="field" style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
      <input type="text" aria-label="${t("codeName")}" placeholder="${t("codeName")}" data-sf="ccode" data-scope="sf" value="${esc(f.ccode || "")}" maxlength="20" autocapitalize="characters">
      <div style="display:grid;grid-template-columns:1fr auto;gap:6px"><input type="text" inputmode="decimal" aria-label="${t("codeValue")}" placeholder="${t("codeValue")}" data-sf="cvalue" data-scope="sf" value="${esc(f.cvalue || "")}">
        <select aria-label="${t("codeKind")}" data-sf="ckind" data-scope="sf"><option value="percent" ${f.ckind !== "fixed" ? "selected" : ""}>%</option><option value="fixed" ${f.ckind === "fixed" ? "selected" : ""}>ETB</option></select></div>
      <input type="text" inputmode="decimal" aria-label="${t("codeMinLabel")}" placeholder="${t("codeMinLabel")}" data-sf="cmin" data-scope="sf" value="${esc(f.cmin || "")}">
      <input type="text" inputmode="numeric" aria-label="${t("codeUsesLabel")}" placeholder="${t("codeUsesLabel")}" data-sf="cuses" data-scope="sf" value="${esc(f.cuses || "")}">
      <input type="text" inputmode="numeric" aria-label="${t("codeDaysLabel")}" placeholder="${t("codeDaysLabel")}" data-sf="cdays" data-scope="sf" value="${esc(f.cdays || "")}"></div>
    <button class="btn alt" data-act="sCodeAdd">${t("codeCreate")}</button>
    <h2>${t("zones")}</h2><p class="muted small">${t("zonesHint")}</p>
    ${d.zones.map(z => `<div class="line"><div class="grow">${esc(z.name)}</div><div>${z.fee ? moneyText(z.fee) : t("free")}</div><button class="ghost small" data-act="sZoneDel" data-id="${z.id}">${t("del")}</button></div>`).join("")}
    <div class="field" style="display:grid;grid-template-columns:1fr 110px;gap:8px"><input type="text" placeholder="${t("zoneName")}" aria-label="${t("zoneName")}" data-sf="zname" data-scope="sf" value="${esc(f.zname)}" maxlength="60">
      <input type="text" inputmode="decimal" placeholder="${t("zoneFee")}" aria-label="${t("zoneFee")}" data-sf="zfee" data-scope="sf" value="${esc(f.zfee)}"></div>
    <button class="btn alt" data-act="sZoneAdd">${t("add")}</button>
    <h2>${t("byKmTitle")}</h2><p class="muted small">${t("byKmHint")}</p>
    <div class="field"><label for="sf-pin">${t("pickupPin")}</label><div style="display:grid;grid-template-columns:1fr auto;gap:8px"><input id="sf-pin" type="text" inputmode="decimal" data-sf="pin" data-scope="sf" value="${esc(f.pin)}" placeholder="9.0108, 38.7613"><button class="ghost small" data-act="sPinHere">📍 ${t("pinHere")}</button></div></div>
    <div class="field" style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px"><input type="text" inputmode="decimal" aria-label="${t("kmBase")}" placeholder="${t("kmBase")}" data-sf="kmBase" data-scope="sf" value="${esc(f.kmBase)}">
      <input type="text" inputmode="decimal" aria-label="${t("kmFee")}" placeholder="${t("kmFee")}" data-sf="kmFee" data-scope="sf" value="${esc(f.kmFee)}">
      <input type="text" inputmode="numeric" aria-label="${t("kmMax")}" placeholder="${t("kmMax")}" data-sf="kmMax" data-scope="sf" value="${esc(f.kmMax)}"></div>
    <button class="btn alt" data-act="sKmSave">${t("save")}</button>
    <div class="field" style="margin-top:12px"><label for="sf-low">${t("lowStockAt")}</label><div style="display:grid;grid-template-columns:1fr auto;gap:8px"><input id="sf-low" type="text" inputmode="numeric" data-sf="low" data-scope="sf" value="${esc(f.low)}"><button class="btn alt" data-act="sLowSave">${t("save")}</button></div></div>
    <div class="field" style="margin-top:12px"><label for="sf-free">${t("freeOver")}</label><div style="display:grid;grid-template-columns:1fr auto;gap:8px"><input id="sf-free" type="text" inputmode="decimal" data-sf="free" data-scope="sf" value="${esc(f.free)}" placeholder="${t("freeOverHint")}"><button class="btn alt" data-act="sFreeSave">${t("save")}</button></div></div>
    <h2>${t("accounts")}</h2><p class="muted small">${t("accountsHint")}</p>
    ${d.accounts.map(a => `<div class="line"><div class="grow"><div>${esc(a.label)}</div><div class="muted small">${esc(a.number)}, ${esc(a.holder)}</div></div><button class="ghost small" data-act="sAcctDel" data-id="${a.id}">${t("del")}</button></div>`).join("")}
    <div class="field"><label for="sf-prov">${t("provider")}</label><select id="sf-prov" data-sf="aprov" data-scope="sf" data-rerender="1">${d.providers.map(p => `<option value="${p.key}" ${p.key === f.aprov ? "selected" : ""}>${esc(p.label)}</option>`).join("")}</select></div>
    ${f.aprov === "other" ? `<div class="field"><input type="text" placeholder="${t("bankName")}" aria-label="${t("bankName")}" data-sf="alabel" data-scope="sf" value="${esc(f.alabel)}" maxlength="60"></div>` : ""}
    <div class="field"><input type="${prov.wallet ? "tel" : "text"}" inputmode="numeric" placeholder="${prov.wallet ? t("walletNumber") : t("number")}" aria-label="${t("number")}" data-sf="anum" data-scope="sf" value="${esc(f.anum)}"></div>
    <div class="field"><input type="text" placeholder="${t("holder")}" aria-label="${t("holder")}" data-sf="aholder" data-scope="sf" value="${esc(f.aholder)}" maxlength="100"></div>
    <button class="btn alt" data-act="sAcctAdd">${t("add")}</button>
    <h2>${t("channelTitle")}</h2>
    ${d.channel ? `<p>✅ ${esc(d.channel.title)}${d.channel.username ? ` <span class="muted small">@${esc(d.channel.username)}</span>` : ""}</p><p class="muted small">${t("channelLinkedHint")}</p><button class="ghost small" data-act="sUnlink">${t("channelUnlink")}</button>`
      : `<p class="muted small">${t("channelHowTo", { bot: esc(d.bot_username || "") })}</p>`}
    <h2>${t("staffTitle")}</h2><p class="muted small">${t("staffHint")}</p>
    ${d.staff.map(m => `<div class="line"><div class="grow">${m.role === "owner" ? "👑" : "👤"} ${esc(m.name)}</div>${m.role === "staff" ? `<button class="ghost small" data-act="sStaffDel" data-id="${m.id}">${t("del")}</button>` : ""}</div>`).join("")}
    ${T.invite ? `<p class="small" style="word-break:break-all">${t("inviteLink", { h: T.invite.hours })}<br>${esc(T.invite.link)}</p><button class="btn alt" data-act="sInviteCopy">${t("copy")}</button>` : `<button class="btn alt" data-act="sInvite">${t("inviteStaff")}</button>`}
    ${d.share_link ? `<h2>${t("shareLink")}</h2><p class="small" style="word-break:break-all">${esc(d.share_link)}</p><button class="btn alt" data-act="sCopy">${t("copy")}</button>` : ""}`;
}

/* the shop's logo or cover: a preview with Change / Remove, uploaded as soon as a picture is picked */
function imageField(kind, url) {
  const prev = url ? `<img alt="" src="${esc(url)}" style="width:100%;height:100%;object-fit:cover">` : "";
  const box = kind === "logo" ? "width:72px;height:72px;border-radius:14px" : "width:100%;aspect-ratio:3/1;border-radius:12px";
  return `<div class="field"><div class="muted small">${t(kind)}</div>
    <div style="${box};overflow:hidden;background:var(--surface);margin:6px 0">${prev}</div>
    <input id="img-${kind}" type="file" accept="image/jpeg,image/png" hidden>
    <button class="ghost small" data-act="sImgPick" data-kind="${kind}">${url ? t("changePic") : t("addPic")}</button>
    ${url ? `<button class="ghost small" data-act="sImgDel" data-kind="${kind}">${t("removePhoto")}</button>` : ""}</div>`;
}

/* ---------- product editor ---------- */
V.sprod = function () {
  const p = T.edit, cats = (T.settings && T.settings.categories) || [];
  setMain(T.busy ? t("uploading") : t("save"), saveProduct, T.busy);
  return `<div class="page"><h1>${p.id ? t("editProduct") : t("addProduct")}</h1>
    ${photosHtml(p)}
    <div class="field"><label for="p-title">${t("pname")}</label><input id="p-title" type="text" data-ep="title" value="${esc(p.title)}" maxlength="150"></div>
    <div class="field" style="display:grid;grid-template-columns:1fr 1fr;gap:10px"><div><label for="p-brand" class="muted small">${t("brand")}</label><input id="p-brand" type="text" data-ep="brand" value="${esc(p.brand)}" maxlength="60"></div>
      <div><label for="p-cond" class="muted small">${t("condition")}</label><select id="p-cond" data-ep="condition">${["new", "used", "refurbished"].map(c => `<option value="${c}" ${p.condition === c ? "selected" : ""}>${t("cond_" + c)}</option>`).join("")}</select></div></div>
    <div class="field"><label for="p-cat">${t("category")}</label><select id="p-cat" data-ep="category_id" data-redraw="cat"><option value="">${t("none")}</option>${cats.map(c => `<option value="${c.id}" ${String(p.category_id) === String(c.id) ? "selected" : ""}>${esc(c.name)}</option>`).join("")}</select></div>
    <div class="field"><label for="p-desc">${t("descr")}</label><textarea id="p-desc" data-ep="description" maxlength="1000">${esc(p.description)}</textarea></div>
    ${priceStockHtml(p)}
    ${detailsHtml(p)}
    ${p.id ? `<button class="btn alt" data-act="sToggle">${p.status === "hidden" ? t("show") : t("hide")}</button>` : ""}
    ${p.id && p.status === "active" && T.settings && T.settings.channel ? `<button class="btn alt" data-act="sPost" style="margin-top:8px">📢 ${t("postToChannel")}</button>` : ""}</div>`;
};

/* ---------- price, stock, options and variants ----------
   T.edit.opts: [{name, text}] as typed ("S, M, L"); T.edit.rows: one per combination of the options, matched to the
   saved variants by their option values so a variant keeps its id (carts and orders point at it). */
const MAX_OPTIONS = 2;
const splitValues = text => [...new Set(String(text).split(",").map(x => x.trim()).filter(Boolean))];
const keyOf = values => JSON.stringify(Object.keys(values).sort().map(k => [k, values[k]]));
function parsedOptions(e) { return e.opts.map(o => ({ name: o.name.trim(), values: splitValues(o.text) })).filter(o => o.name && o.values.length); }
function combinations(options) {
  return options.reduce((acc, o) => acc.flatMap(c => o.values.map(v => Object.assign({}, c, { [o.name]: v }))), [{}]);
}
function syncRows(e = T.edit) {
  const current = new Map(e.rows.map(r => [keyOf(r.values), r])), saved = new Map(e.known.map(v => [keyOf(v.values), v]));
  e.rows = combinations(parsedOptions(e)).map(values => {
    const k = keyOf(values), was = current.get(k), v = saved.get(k);
    if (was) return was;
    if (v) return { values, price: String(v.price), compare_at: v.compare_at == null ? "" : String(v.compare_at), stock: String(v.stock), sku: v.sku || "", active: true };
    return { values, price: e.single.price, compare_at: "", stock: "0", sku: "", active: true };
  });
}
const rowLabel = (e, r) => parsedOptions(e).map(o => r.values[o.name]).join(" / ");
function priceStockHtml(e) {
  const toggle = `<label class="opt"><input type="checkbox" data-ep="hasOptions" ${e.hasOptions ? "checked" : ""}>${t("hasOptions")}</label>`;
  if (!e.hasOptions)
    return `<h2>${t("priceStock")}</h2>${toggle}
    <div class="field" style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px"><div><label for="p-price" class="muted small">${t("price")}</label><input id="p-price" type="text" inputmode="decimal" data-ep="single.price" value="${esc(e.single.price)}"></div>
      <div><label for="p-stock" class="muted small">${t("stockLabel")}</label><input id="p-stock" type="text" inputmode="numeric" data-ep="single.stock" value="${esc(e.single.stock)}"></div>
      <div><label for="p-sku" class="muted small">${t("sku")}</label><input id="p-sku" type="text" data-ep="single.sku" value="${esc(e.single.sku)}" maxlength="40"></div></div>
    <div class="field"><label for="p-was" class="muted small">${t("oldPrice")}</label><input id="p-was" type="text" inputmode="decimal" data-ep="single.compare_at" value="${esc(e.single.compare_at)}" placeholder="${t("oldPriceHint")}"></div>`;
  const opts = e.opts.map((o, i) => `<div class="field" style="display:grid;grid-template-columns:1fr 2fr auto;gap:8px;align-items:end">
      <input type="text" aria-label="${t("optName")}" placeholder="${t("optName")}" data-ep="opts.${i}.name" data-redraw="sync" value="${esc(o.name)}" maxlength="30">
      <input type="text" aria-label="${t("optValues")}" placeholder="${t("optValues")}" data-ep="opts.${i}.text" data-redraw="sync" value="${esc(o.text)}">
      <button class="ghost small" data-act="sOptDel" data-id="${i}" aria-label="${t("removeOption")}">✕</button></div>`).join("");
  const rows = e.rows.map((r, i) => `<tr style="opacity:${r.active ? 1 : .5}"><td>${esc(rowLabel(e, r))}</td>
      <td><input type="text" inputmode="decimal" aria-label="${t("price")}" data-ep="rows.${i}.price" value="${esc(r.price)}" style="width:100%"></td>
      <td><input type="text" inputmode="decimal" aria-label="${t("oldPrice")}" data-ep="rows.${i}.compare_at" value="${esc(r.compare_at)}" style="width:100%"></td>
      <td><input type="text" inputmode="numeric" aria-label="${t("stockLabel")}" data-ep="rows.${i}.stock" value="${esc(r.stock)}" style="width:100%"></td>
      <td><input type="text" aria-label="${t("sku")}" data-ep="rows.${i}.sku" value="${esc(r.sku)}" maxlength="40" style="width:100%"></td>
      <td><input type="checkbox" aria-label="${t("available")}" data-ep="rows.${i}.active" ${r.active ? "checked" : ""}></td></tr>`).join("");
  return `<h2>${t("priceStock")}</h2>${toggle}${opts}
    ${e.opts.length < MAX_OPTIONS ? `<button class="ghost small" data-act="sOptAdd">${t("addOption")}</button>` : ""}
    ${e.rows.length ? `<p class="muted small">${t("variantsHint")}</p><div style="overflow-x:auto"><table class="specs" id="vtable"><tr><td></td><td class="small">${t("price")}</td><td class="small">${t("oldPrice")}</td><td class="small">${t("stockLabel")}</td><td class="small">${t("sku")}</td><td class="small">${t("available")}</td></tr>${rows}</table></div>` : ""}`;
}
function detailsHtml(e) {
  return `<h2>${t("detailsTitle")}</h2><p class="muted small">${t("detailsHint")}</p>
    ${e.attrs.map((a, i) => `<div class="field" style="display:grid;grid-template-columns:1fr 1.4fr auto;gap:8px">
      <input type="text" aria-label="${t("detailName")}" placeholder="${t("detailName")}" data-ep="attrs.${i}.k" value="${esc(a.k)}" maxlength="30">
      <input type="text" aria-label="${t("detailValue")}" placeholder="${t("detailValue")}" data-ep="attrs.${i}.v" value="${esc(a.v)}" maxlength="100">
      <button class="ghost small" data-act="sAttrDel" data-id="${i}" aria-label="${t("del")}">✕</button></div>`).join("")}
    <button class="ghost small" data-act="sAttrAdd">${t("addDetail")}</button>`;
}
/* the chosen category's suggested details appear as empty rows; ones already present are kept */
function addTemplate(e) {
  const c = ((T.settings && T.settings.categories) || []).find(x => String(x.id) === String(e.category_id));
  for (const k of (c && c.attributes) || []) if (!e.attrs.some(a => a.k.trim().toLowerCase() === k.toLowerCase())) e.attrs.push({ k, v: "" });
}
/* the editor's state for a saved product (as /api/seller/products returns it), or for a new one */
function editorFrom(p) {
  const single = (p && p.variants.find(v => !Object.keys(v.values).length)) || (p && p.variants[0]);
  const e = {
    id: p ? p.id : null, title: p ? p.title : "", description: p ? p.description : "", status: p ? p.status : "active",
    category_id: p && p.category_id != null ? p.category_id : "", photos: p ? p.photos : [], brand: p ? p.brand : "", condition: p ? p.condition : "new",
    attrs: p ? Object.entries(p.attributes).map(([k, v]) => ({ k, v })) : [],
    hasOptions: !!(p && p.options.length),
    single: single ? { price: String(single.price), compare_at: single.compare_at == null ? "" : String(single.compare_at), stock: String(single.stock), sku: single.sku || "" } : { price: "", compare_at: "", stock: "1", sku: "" },
    opts: p ? p.options.map(o => ({ name: o.name, text: o.values.join(", ") })) : [],
    known: p ? p.variants : [], rows: [],
  };
  if (p) e.rows = p.variants.filter(v => Object.keys(v.values).length).map(v => ({ values: v.values, price: String(v.price), compare_at: v.compare_at == null ? "" : String(v.compare_at), stock: String(v.stock), sku: v.sku || "", active: v.active }));
  syncRows(e);
  addTemplate(e);
  return e;
}
const num = x => String(x).replace(",", ".").trim();
function bodyOf(e) {
  const options = e.hasOptions ? parsedOptions(e) : [];
  const variants = e.hasOptions
    ? e.rows.map(r => ({ values: r.values, price: num(r.price), compare_at: num(r.compare_at || ""), stock: String(r.stock).trim() === "" ? "x" : r.stock, sku: r.sku, active: r.active }))
    : [{ values: {}, price: num(e.single.price), compare_at: num(e.single.compare_at || ""), stock: String(e.single.stock).trim() === "" ? "x" : e.single.stock, sku: e.single.sku, active: true }];
  return { title: e.title, description: e.description, category_id: e.category_id === "" ? null : Number(e.category_id), brand: e.brand,
           condition: e.condition, attributes: Object.fromEntries(e.attrs.filter(a => a.k.trim()).map(a => [a.k.trim(), a.v])), options, variants };
}

/* ---------- photos: saved ones (ids) first, then the ones waiting to be uploaded ---------- */
const MAX_PHOTOS = 8;
function photosHtml(p) {
  const tileCss = "position:relative;width:96px;flex:none";
  const btn = (act, id, label, txt) => `<button class="ghost small" data-act="${act}" data-id="${id}" aria-label="${label}" style="padding:2px 6px">${txt}</button>`;
  const saved = p.photos.map((id, i) => `<div style="${tileCss}"><div class="pimg"><img alt="" src="/api/photos/${id}"></div>
      <div style="display:flex;gap:4px;margin-top:4px">${i ? btn("sCover", id, t("makeCover"), "★") : `<span class="chip">★</span>`}${btn("sPhotoDel", id, t("removePhoto"), "✕")}</div></div>`);
  const queued = T.queue.map((q, i) => `<div style="${tileCss};opacity:.8"><div class="pimg"><img alt="" src="${q.url}"></div>
      <div style="display:flex;gap:4px;margin-top:4px">${!saved.length && !i ? `<span class="chip">★</span>` : ""}${btn("sQueueDel", i, t("removePhoto"), "✕")}</div></div>`);
  const tiles = [...saved, ...queued];
  const room = MAX_PHOTOS - tiles.length;
  return `<div style="display:flex;gap:10px;overflow-x:auto;padding:8px 0">${tiles.length ? tiles.join("") : `<div class="pimg awning" ${awn(1)} style="${tileCss}"><b style="font-size:32px;color:var(--bg)">${initial(p.title || "?")}</b></div>`}</div>
    <p class="muted small" style="margin:0 0 8px">${t("photosHint", { n: MAX_PHOTOS })}</p>
    <input id="pfile" type="file" accept="image/jpeg,image/png" multiple hidden>${room > 0 ? `<button class="ghost" data-act="sPick">${t("addPhotos")}</button>` : ""}`;
}
function clearQueue() { T.queue.forEach(q => { try { URL.revokeObjectURL(q.url); } catch (e) { /* nothing to free */ } }); T.queue = []; }
/* a photo change answers with the whole product; keep the seller's unsaved typing and take only the new photo list */
function takePhotos(product) { T.edit.photos = product.photos; T.products = null; draw(); }

/* ---------- helpers ---------- */
async function shrink(file) {
  try {
    const bmp = await createImageBitmap(file), k = Math.min(1, 1280 / Math.max(bmp.width, bmp.height));
    const c = document.createElement("canvas"); c.width = Math.max(1, Math.round(bmp.width * k)); c.height = Math.max(1, Math.round(bmp.height * k));
    c.getContext("2d").drawImage(bmp, 0, 0, c.width, c.height);
    return (await new Promise(r => c.toBlob(r, "image/jpeg", 0.85))) || file;
  } catch (e) { return file; }   // no canvas support: send the original
}
async function ensureSettings() { if (!T.settings) { try { applySettings(await api("/api/seller/settings")); } catch (e) { /* the editor still works without categories */ } } }
async function newProduct() { await ensureSettings(); T.edit = editorFrom(null); clearQueue(); go("sprod"); }
async function saveProduct() {
  const p = T.edit;
  if (T.busy) return;
  if (!p.title.trim()) { toast(t("s_title")); return; }
  T.busy = true; draw();
  try {
    const res = p.id ? await api(`/api/seller/products/${p.id}`, { method: "PATCH", body: bodyOf(p) }) : await api("/api/seller/products", { method: "POST", body: bodyOf(p) });
    p.id = res.product.id;   // a failed upload below must not create the product a second time on retry
    while (T.queue.length) {  // one request per photo; each finished one leaves the queue
      const form = new FormData(); form.append("file", await shrink(T.queue[0].file), "product.jpg");
      await api(`/api/seller/products/${p.id}/photos`, { method: "POST", form });
      URL.revokeObjectURL(T.queue[0].url); T.queue.shift();
    }
    T.busy = false; T.products = null; T.ov = null; buzz();
    back(); toast(t("saved")); loadProducts(false);
  } catch (e) { T.busy = false; draw(); fail2(e); }
}
async function afterOrderChange() { T.ov = null; await loadOrders(false); api("/api/seller/overview").then(d => { T.ov = d; if (S.view === "seller") draw(); }).catch(() => {}); }

/* ---------- actions ---------- */
Object.assign(A, {
  sTab: el => loadTab(el.dataset.v),
  sGo: el => { if (el.dataset.f) T.ofilter = el.dataset.f; loadTab(el.dataset.tab); },
  sFilter: el => { T.ofilter = el.dataset.f; loadOrders(false); },
  sOrdersMore: () => { T.opage += 1; loadOrders(true); },
  sProdMore: () => { T.ppage += 1; loadProducts(true); },
  sNext: async el => { try { await api(`/api/seller/orders/${el.dataset.id}/status`, { method: "POST", body: { status: el.dataset.s } }); buzz(); } catch (e) { fail2(e); } await afterOrderChange(); },
  sCancel: async el => { if (!(await ask(t("cancelAsk")))) return; try { await api(`/api/seller/orders/${el.dataset.id}/status`, { method: "POST", body: { status: "cancelled" } }); } catch (e) { fail2(e); } await afterOrderChange(); },
  sPay: async el => { try { await api(`/api/seller/payments/${el.dataset.id}/decide`, { method: "POST", body: { received: el.dataset.v === "1" } }); buzz(); } catch (e) { fail2(e); } await afterOrderChange(); },
  sShot: async el => {
    try {
      const r = await fetch(`/api/seller/payments/${el.dataset.id}/screenshot`, { headers: { "X-Telegram-Init-Data": W.initData || "" } });
      if (!r.ok) throw new Error("download_failed");
      const url = URL.createObjectURL(await r.blob());
      const box = document.createElement("div");
      box.setAttribute("style", "position:fixed;inset:0;background:rgba(0,0,0,.85);z-index:20;display:grid;place-items:center;padding:12px");
      box.innerHTML = `<img alt="" src="${url}" style="max-width:100%;max-height:100%;border-radius:8px">`;
      box.addEventListener("click", () => { box.remove(); URL.revokeObjectURL(url); });
      document.body.appendChild(box);
    } catch (e) { toast(t("e_generic")); }
  },
  sMap: el => { const u = `https://www.google.com/maps?q=${el.dataset.lat},${el.dataset.lng}`; if (W.openLink) W.openLink(u); else window.open(u, "_blank"); },
  sEdit: async el => {
    const p = T.products.find(x => x.id === Number(el.dataset.id));
    if (!p) return;
    await ensureSettings();
    T.edit = editorFrom(p);
    clearQueue(); go("sprod");
  },
  sOptAdd: () => { if (T.edit.opts.length < MAX_OPTIONS) T.edit.opts.push({ name: "", text: "" }); draw(); },
  sOptDel: el => { T.edit.opts.splice(Number(el.dataset.id), 1); if (!T.edit.opts.length) T.edit.hasOptions = false; syncRows(); draw(); },
  sAttrAdd: () => { T.edit.attrs.push({ k: "", v: "" }); draw(); },
  sAttrDel: el => { T.edit.attrs.splice(Number(el.dataset.id), 1); draw(); },
  sPick: () => { const f = document.getElementById("pfile"); if (f) f.click(); },
  sQueueDel: el => { const [q] = T.queue.splice(Number(el.dataset.id), 1); if (q) URL.revokeObjectURL(q.url); draw(); },
  sPhotoDel: async el => {
    try { takePhotos((await api(`/api/seller/products/${T.edit.id}/photos/${el.dataset.id}`, { method: "DELETE" })).product); } catch (e) { fail2(e); }
  },
  sCover: async el => {
    const id = Number(el.dataset.id), ids = [id, ...T.edit.photos.filter(x => x !== id)];
    try { takePhotos((await api(`/api/seller/products/${T.edit.id}/photos/order`, { method: "POST", body: { ids } })).product); } catch (e) { fail2(e); }
  },
  sToggle: async () => {
    const p = T.edit, status = p.status === "hidden" ? "active" : "hidden";
    try { const r = await api(`/api/seller/products/${p.id}`, { method: "PATCH", body: { status } }); p.status = r.product.status; T.products = null; draw(); loadProducts(false); } catch (e) { fail2(e); }
  },
  sPost: async () => {
    try { await api(`/api/seller/products/${T.edit.id}/post`, { method: "POST", body: {} }); buzz(); toast(t("posted")); } catch (e) { fail2(e); }
  },
  sUnlink: async () => { if (!(await ask(t("channelUnlinkAsk")))) return; try { applySettings(await api("/api/seller/channel", { method: "DELETE" })); draw(); } catch (e) { fail2(e); } },
  sCourier: async el => {
    try {
      const r = await api(`/api/seller/orders/${el.dataset.id}/courier`, { method: "POST", body: {} });
      try { await navigator.clipboard.writeText(r.url); toast(t("courierCopied")); } catch (e) { toast(r.url); }
    } catch (e) { fail2(e); }
  },
  sPinHere: () => {
    if (!navigator.geolocation) return toast(t("e_generic"));
    navigator.geolocation.getCurrentPosition(p => { T.sf.pin = `${p.coords.latitude.toFixed(5)}, ${p.coords.longitude.toFixed(5)}`; draw(); },
      () => toast(t("pinFailed")), { timeout: 12000, enableHighAccuracy: true });
  },
  sKmSave: async () => {
    const f = T.sf, parts = (f.pin || "").split(",").map(x => x.trim()).filter(Boolean);
    if (parts.length && parts.length !== 2) return toast(t("s_pickup"));
    const body = { pickup: parts.length ? { lat: parts[0], lng: parts[1] } : null, km_base_fee: num(f.kmBase || ""), km_fee: num(f.kmFee || ""), km_max: (f.kmMax || "").trim() };
    try { applySettings(await api("/api/seller/shop", { method: "PATCH", body })); toast(t("saved")); draw(); } catch (e) { fail2(e); }
  },
  sExport: async () => { try { await api("/api/seller/export", { method: "POST", body: {} }); toast(t("exportSent")); } catch (e) { fail2(e); } },
  sLowSave: async () => { try { applySettings(await api("/api/seller/shop", { method: "PATCH", body: { low_stock_at: (T.sf.low || "").trim() } })); toast(t("saved")); draw(); } catch (e) { fail2(e); } },
  sCodeAdd: async () => {
    const f = T.sf, body = { code: f.ccode || "", kind: f.ckind === "fixed" ? "fixed" : "percent", value: num(f.cvalue || ""), min_subtotal: num(f.cmin || "") || 0, max_uses: (f.cuses || "").trim() || null, days: (f.cdays || "").trim() || null };
    try { applySettings(await api("/api/seller/codes", { method: "POST", body })); Object.assign(T.sf, { ccode: "", cvalue: "", cmin: "", cuses: "", cdays: "" }); toast(t("saved")); draw(); } catch (e) { fail2(e); }
  },
  sCodeToggle: async el => { try { applySettings(await api(`/api/seller/codes/${el.dataset.id}/toggle`, { method: "POST", body: {} })); draw(); } catch (e) { fail2(e); } },
  sFreeSave: async () => { try { applySettings(await api("/api/seller/shop", { method: "PATCH", body: { free_delivery_over: num(T.sf.free || "") } })); toast(t("saved")); draw(); } catch (e) { fail2(e); } },
  sInvite: async () => { try { T.invite = await api("/api/seller/staff/invite", { method: "POST", body: {} }); draw(); } catch (e) { fail2(e); } },
  sInviteCopy: async () => { try { await navigator.clipboard.writeText(T.invite.link); toast(t("copied")); } catch (e) { toast(T.invite.link); } },
  sStaffDel: async el => { if (!(await ask(t("staffRemoveAsk")))) return; try { applySettings(await api(`/api/seller/staff/${el.dataset.id}`, { method: "DELETE" })); toast(t("saved")); draw(); } catch (e) { fail2(e); } },
  sSaveProfile: async () => {
    const f = T.sf, links = Object.fromEntries(LINK_KINDS.map(k => [k, f["l_" + k]]));
    try { applySettings(await api("/api/seller/shop", { method: "PATCH", body: { address: f.address, hours: f.hours, policy: f.policy, links } })); toast(t("saved")); draw(); } catch (e) { fail2(e); }
  },
  sImgPick: el => { const f = document.getElementById("img-" + el.dataset.kind); if (f) f.click(); },
  sImgDel: async el => { try { applySettings(await api(`/api/seller/shop/${el.dataset.kind}`, { method: "DELETE" })); draw(); } catch (e) { fail2(e); } },
  sSaveInfo: async () => { const f = T.sf; try { applySettings(await api("/api/seller/shop", { method: "PATCH", body: { name: f.name, description: f.description, city: f.city, phone: f.phone } })); T.ov = null; toast(t("saved")); draw(); } catch (e) { fail2(e); } },
  sCod: async () => { try { T.settings = await api("/api/seller/shop", { method: "PATCH", body: { accept_cod: !T.settings.shop.accept_cod } }); draw(); } catch (e) { fail2(e); } },
  sZoneAdd: async () => { const f = T.sf; try { T.settings = await api("/api/seller/zones", { method: "POST", body: { name: f.zname, fee: f.zfee === "" ? 0 : f.zfee.replace(",", ".") } }); f.zname = ""; f.zfee = ""; draw(); } catch (e) { fail2(e); } },
  sZoneDel: async el => { try { T.settings = await api(`/api/seller/zones/${el.dataset.id}`, { method: "DELETE" }); draw(); } catch (e) { fail2(e); } },
  sAcctAdd: async () => { const f = T.sf; try { T.settings = await api("/api/seller/accounts", { method: "POST", body: { provider: f.aprov, number: f.anum, holder: f.aholder, label: f.alabel } }); f.anum = ""; f.aholder = ""; f.alabel = ""; draw(); } catch (e) { fail2(e); } },
  sAcctDel: async el => { try { T.settings = await api(`/api/seller/accounts/${el.dataset.id}`, { method: "DELETE" }); draw(); } catch (e) { fail2(e); } },
  sCopy: async () => {
    let link = T.settings && T.settings.share_link;
    if (!link) { try { T.settings = await api("/api/seller/settings"); link = T.settings.share_link || ""; } catch (e) { fail2(e); return; } }
    try { await navigator.clipboard.writeText(link); toast(t("copied")); } catch (e) { toast(link); }
  }
});

const root = document.getElementById("app");
function bindField(el) {
  if (!el.dataset || !el.dataset.sf) return;
  const scope = el.dataset.scope === "edit" ? T.edit : T.sf;
  if (scope) scope[el.dataset.sf] = el.value;
  if (el.dataset.rerender) draw();
}
/* data-ep="rows.2.price": a path into the product editor's state */
function bindEditor(el) {
  if (!el.dataset || !el.dataset.ep || !T.edit) return false;
  const path = el.dataset.ep.split("."), last = path.pop();
  const target = path.reduce((o, k) => o && o[/^\d+$/.test(k) ? Number(k) : k], T.edit);
  if (!target) return false;
  target[last] = el.type === "checkbox" ? el.checked : el.value;
  return true;
}
root.addEventListener("input", e => {
  if (e.target.type !== "checkbox") bindEditor(e.target);
  bindField(e.target);
  if (e.target.id === "spq") { T.pq = e.target.value; clearTimeout(T.pqt); T.pqt = setTimeout(() => loadProducts(false), 300); }
});
root.addEventListener("change", async e => {
  const pick = /^img-(logo|cover)$/.exec(e.target.id || "");
  if (pick && e.target.files && e.target.files[0]) {
    const form = new FormData(); form.append("file", await shrink(e.target.files[0]), "image.jpg");
    e.target.value = "";
    toast(t("uploading"));
    try { applySettings(await api(`/api/seller/shop/${pick[1]}`, { method: "POST", form })); draw(); } catch (err) { fail2(err); }
    return;
  }
  if (bindEditor(e.target)) {
    const el = e.target, ed = T.edit;
    if (el.dataset.ep === "hasOptions") { if (ed.hasOptions && !ed.opts.length) ed.opts.push({ name: "", text: "" }); syncRows(); draw(); }
    else if (el.dataset.redraw === "sync") { syncRows(); draw(); }
    else if (el.dataset.redraw === "cat") { addTemplate(ed); draw(); }
    else if (el.type === "checkbox") draw();
  }
  bindField(e.target);
  if (e.target.id === "pfile" && e.target.files && e.target.files.length) {
    const room = MAX_PHOTOS - T.edit.photos.length - T.queue.length, files = [...e.target.files];
    if (files.length > room) toast(t("tooManyPhotos", { n: MAX_PHOTOS }));
    for (const file of files.slice(0, Math.max(0, room))) T.queue.push({ file, url: URL.createObjectURL(file) });
    e.target.value = "";   // picking the same file again still fires "change"
    draw();
  }
});
})();