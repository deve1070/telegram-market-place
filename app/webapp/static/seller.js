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
  sst_placed: "New", sst_accepted: "Accepted", sst_packed: "Packed", sst_shipped: "On the way", sst_delivered: "Delivered", sst_handed_over: "Delivered, waiting for the buyer", sst_problem: "Buyer says it didn't arrive", sst_cancelled: "Cancelled", sst_awaiting_payment: "Waiting for payment",
  do_accepted: "Accept order", do_packed: "Mark as packed", do_shipped: "Mark as shipped", do_handed_over: "Mark as delivered", problems: "Buyer says not received", cancel: "Cancel order", cancelAsk: "Cancel this order? The buyer is told and the stock goes back.",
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
  detailsTitle: "Details", detailsHint: "Shown to buyers as a table. Leave a value empty to skip it.", addDetail: "Add detail", detailName: "Name", detailValue: "Value",
  "sst_refused": "Refused",
  "refusedBtn": "Buyer refused it",
  "refusedAsk": "Did the buyer refuse the order or not answer? The stock goes back, and this buyer will have to pay first in your shop.",
  "refusedNote": "This buyer now has to pay first in your shop.",
  "allowCod": "Allow cash on delivery again",
  "codAllowed": "This buyer can pay on delivery again.",
  "codAlreadyAllowed": "This buyer can already pay on delivery.",
  "bcTitle": "Message your customers",
  "bcHint": "Goes to the {n} buyers who received an order from you. This week: {used} of {limit}.",
  "bcSent": "reached {n}",
  "bcSending": "sending…",
  "bcLimit": "You've used this week's messages. You can send again when the oldest one is 7 days old.",
  "bcNone": "No one to message yet: messages go to buyers who received an order from you.",
  "bcText": "Message",
  "bcTextHint": "e.g. New shoes arrived! 10% off this week with code NEW10",
  "bcProduct": "Show a product (optional)",
  "bcSend": "Send to {n} customers",
  "bcAsk": "Send this message to {n} customers?",
  "bcQueued": "Sending now. The bot tells you when everyone has it.",
  "s_plan_broadcasts": "Messages to your customers are part of the Basic and Pro plans. Upgrade in the bot: 💎 My plan.",
  "s_bc_text": "Write a message first (up to 700 characters).",
  "s_bc_product": "That product isn't available.",
  "s_bc_no_recipients": "No one to message yet.",
  "friendTitle": "Invite a friend",
  "friendHint": "Buyers whose order arrived can invite friends with their own link. The friend gets this off their first order; the buyer gets the same off the next one once the friend's order arrives. Empty = off.",
  "friendValue": "Reward, e.g. 10",
  "s_friend_reward": "Enter a reward: 1 to 50%, or an amount above 0.",
  "codePartner": "Creator's name (optional)",
  "codeCommission": "Creator's commission % (optional)",
  "partnerStats": "{o} orders delivered · {s} sales · earned {e} · owed {w}",
  "partnerPaid": "I paid them",
  "partnerPaidAsk": "Record that you paid the creator {a}?",
  "partnerPage": "Copy creator's page",
  "partnerCopied": "Link copied. Send it to the creator: it shows them the same numbers.",
  "s_code_partner": "The creator's name can be at most 60 characters.",
  "s_code_commission": "Commission needs a creator's name and must be above 0, at most 50%.",
  "saleEnds": "Sale ends (optional)",
  "saleEndsHint": "Needs an old price. At this time (Ethiopian time) the old price becomes the price again, and your channel post updates.",
  "s_sale_ends_at": "The sale end must be in the next 30 days, and the product needs an old price.",
  "dealsTitle": "Quantity deals",
  "dealsHint": "Up to 3 steps, for example 2 items −5%, 3 items −10%. More items must give more off. A discount code then applies to what remains. Leave all empty to switch off.",
  "dealQty": "Items (from)",
  "dealPercent": "% off",
  "s_deals": "Each step needs 2 to 999 items and 1 to 50%, and more items must give more off.",
  "posterOpen": "Printable QR poster",
  "posterHint": "A page with your shop's QR code. Print it for your stall, counter or delivery bags.",
  "webTitle": "Website",
  "webHint": "List your shop on our website. Buyers find your products on Google and order them in Telegram. Your phone number is not shown.",
  "webOn": "Shown on the website",
  "webOff": "Not shown on the website",
  "webOpen": "Open my page",
  "s_on_website": "The website is not available yet.",
});
Object.assign(TXT.am, {
  sOverview: "አጠቃላይ", sOrders: "ትዕዛዞች", sProducts: "ምርቶች", sSettings: "ቅንብር", newOrders: "አዲስ ትዕዛዞች", toConfirm: "የሚረጋገጡ ክፍያዎች", ordersToday: "የዛሬ ትዕዛዞች", sales30: "የ30 ቀን ሽያጭ",
  f_todo: "የሚሰሩ", f_payment: "ክፍያዎች", f_shipped: "በመንገድ ላይ", f_done: "የተጠናቀቁ", noOrdersS: "እዚህ ትዕዛዝ የለም",
  sst_placed: "አዲስ", sst_accepted: "ተቀባይነት አግኝቷል", sst_packed: "ተጠቅልሏል", sst_shipped: "በመንገድ ላይ", sst_delivered: "ደርሷል", sst_handed_over: "ደርሷል፣ ገዢውን በመጠበቅ ላይ", sst_problem: "ገዢው አልደረሰኝም ብሏል", sst_cancelled: "ተሰርዟል",
  do_accepted: "ትዕዛዙን ተቀበል", do_packed: "ተጠቅልሏል በል", do_shipped: "ተልኳል በል", do_handed_over: "ደርሷል በል", problems: "ገዢው አልደረሰኝም ያለባቸው", call: "ደውል", got: "ገንዘቡ ደርሶኛል", notGot: "አልደረሰኝም", cancel: "ትዕዛዝ ሰርዝ",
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
  addPhotos: "ፎቶ ጨምር", photosHint: "እስከ {n} ፎቶ። የመጀመሪያው ዋና ፎቶ ነው።", makeCover: "ዋና ፎቶ አድርግ", removePhoto: "ፎቶ አስወግድ", tooManyPhotos: "አንድ ምርት ከ{n} በላይ ፎቶ ሊኖረው አይችልም።",
  "sst_refused": "አልተቀበለም",
  "refusedBtn": "ገዢው አልተቀበለም",
  "refusedAsk": "ገዢው ትዕዛዙን አልተቀበለም ወይም አልመለሰም? ክምችቱ ይመለሳል፣ ይህ ገዢም በሱቅዎ መጀመሪያ መክፈል ይኖርበታል።",
  "refusedNote": "ይህ ገዢ አሁን በሱቅዎ መጀመሪያ መክፈል አለበት።",
  "allowCod": "ሲደርስ ክፍያን እንደገና ፍቀድ",
  "codAllowed": "ይህ ገዢ እንደገና ሲደርስ መክፈል ይችላል።",
  "codAlreadyAllowed": "ይህ ገዢ አስቀድሞ ሲደርስ መክፈል ይችላል።",
  "bcTitle": "ለደንበኞችዎ መልእክት",
  "bcHint": "ትዕዛዝ ለደረሳቸው {n} ገዢዎች ይላካል። በዚህ ሳምንት፦ ከ{limit} {used}።",
  "bcSent": "{n} ደርሷል",
  "bcSending": "እየተላከ…",
  "bcLimit": "የዚህን ሳምንት መልእክቶች ተጠቅመዋል። የመጀመሪያው 7 ቀን ሲሞላው እንደገና መላክ ይችላሉ።",
  "bcNone": "እስካሁን መልእክት የሚላክለት የለም፦ መልእክቶች ትዕዛዝ ለደረሳቸው ገዢዎች ይላካሉ።",
  "bcText": "መልእክት",
  "bcTextHint": "ለምሳሌ አዳዲስ ጫማዎች ገብተዋል! በዚህ ሳምንት በኮድ NEW10 10% ቅናሽ",
  "bcProduct": "ምርት አሳይ (አማራጭ)",
  "bcSend": "ለ{n} ደንበኞች ላክ",
  "bcAsk": "ይህን መልእክት ለ{n} ደንበኞች ይላኩ?",
  "bcQueued": "አሁን እየተላከ ነው። ሁሉም ሲደርሳቸው ቦቱ ይነግርዎታል።",
  "s_plan_broadcasts": "ለደንበኞች መልእክት የBasic እና Pro ፕላኖች አካል ነው። በቦቱ ያሳድጉ፦ 💎 ፕላኔ።",
  "s_bc_text": "መጀመሪያ መልእክት ይጻፉ (እስከ 700 ፊደላት)።",
  "s_bc_product": "ያ ምርት አይገኝም።",
  "s_bc_no_recipients": "እስካሁን መልእክት የሚላክለት የለም።",
  "friendTitle": "ጓደኛ ይጋብዙ",
  "friendHint": "ትዕዛዛቸው የደረሰ ገዢዎች በራሳቸው ሊንክ ጓደኞችን መጋበዝ ይችላሉ። ጓደኛው በመጀመሪያ ትዕዛዙ ይህን ቅናሽ ያገኛል፤ የጓደኛው ትዕዛዝ ሲደርስ ገዢውም በሚቀጥለው ትዕዛዝ ተመሳሳይ ቅናሽ ያገኛል። ባዶ = ጠፍቷል።",
  "friendValue": "ሽልማት፣ ለምሳሌ 10",
  "s_friend_reward": "ሽልማት ያስገቡ፦ ከ1 እስከ 50%፣ ወይም ከ0 በላይ መጠን።",
  "codePartner": "የፈጣሪው ስም (አማራጭ)",
  "codeCommission": "የፈጣሪው ኮሚሽን % (አማራጭ)",
  "partnerStats": "{o} ትዕዛዞች ደርሰዋል · {s} ሽያጭ · የተገኘ {e} · የሚከፈል {w}",
  "partnerPaid": "ከፍያለሁ",
  "partnerPaidAsk": "ለፈጣሪው {a} እንደከፈሉ ይመዝግቡ?",
  "partnerPage": "የፈጣሪውን ገጽ ቅዳ",
  "partnerCopied": "ሊንኩ ተቀድቷል። ለፈጣሪው ይላኩ፦ ተመሳሳይ ቁጥሮችን ያሳያቸዋል።",
  "s_code_partner": "የፈጣሪው ስም ቢበዛ 60 ፊደላት ሊሆን ይችላል።",
  "s_code_commission": "ኮሚሽን የፈጣሪ ስም ይፈልጋል፣ ከ0 በላይ እና ቢበዛ 50% መሆን አለበት።",
  "saleEnds": "ቅናሹ የሚያበቃው (አማራጭ)",
  "saleEndsHint": "የቀድሞ ዋጋ ያስፈልጋል። በዚህ ሰዓት (በኢትዮጵያ ሰዓት) የቀድሞው ዋጋ እንደገና ዋጋ ይሆናል፣ የቻናል ልጥፍዎም ይዘመናል።",
  "s_sale_ends_at": "የቅናሹ ማብቂያ በሚቀጥሉት 30 ቀናት ውስጥ መሆን አለበት፣ ምርቱም የቀድሞ ዋጋ ያስፈልገዋል።",
  "dealsTitle": "የብዛት ቅናሾች",
  "dealsHint": "እስከ 3 ደረጃዎች፣ ለምሳሌ 2 ዕቃዎች −5%፣ 3 ዕቃዎች −10%። ብዙ ዕቃ ብዙ ቅናሽ መስጠት አለበት። የቅናሽ ኮድ ከዚያ በቀረው ላይ ይሠራል። ለማጥፋት ሁሉንም ባዶ ይተዉ።",
  "dealQty": "ዕቃዎች (ከ)",
  "dealPercent": "% ቅናሽ",
  "s_deals": "እያንዳንዱ ደረጃ ከ2 እስከ 999 ዕቃዎች እና ከ1 እስከ 50% ያስፈልገዋል፣ ብዙ ዕቃም ብዙ ቅናሽ መስጠት አለበት።",
  "posterOpen": "የሚታተም QR ፖስተር",
  "posterHint": "የሱቅዎ QR ኮድ ያለበት ገጽ። ለመደብርዎ፣ ለጠረጴዛዎ ወይም ለማድረሻ ቦርሳዎች ያትሙት።",
  "webTitle": "ድረ-ገጽ",
  "webHint": "ሱቅዎን በድረ-ገጻችን ላይ ያሳዩ። ገዢዎች ምርቶችዎን በጉግል አግኝተው በቴሌግራም ያዝዛሉ። ስልክ ቁጥርዎ አይታይም።",
  "webOn": "በድረ-ገጹ ላይ ይታያል",
  "webOff": "በድረ-ገጹ ላይ አይታይም",
  "webOpen": "ገጼን ክፈት",
  "s_on_website": "ድረ-ገጹ ገና አልተዘጋጀም።",
});
// Afaan Oromoo and Tigrinya: drafts that need review by a native speaker (see app/i18n.py)
Object.assign(TXT.om, {
  "sOverview": "Waliigala",
  "sOrders": "Ajajoota",
  "sProducts": "Oomishaalee",
  "sSettings": "Qindaa'ina",
  "newOrders": "Ajajoota haaraa",
  "toConfirm": "Kaffaltii mirkaneessuu",
  "ordersToday": "Ajajoota har'aa",
  "sales30": "Gurgurtaa guyyaa 30",
  "toPack": "Qopheessuu",
  "onTheWay": "Karaa irra",
  "disputes": "Falmii banaa",
  "delivered": "Ajajoota ga'an",
  "plan": "Karoora",
  "planUntil": "hanga {d}",
  "productsUsed": "oomishaalee {u} keessaa {l}",
  "unlimited": "daangaa malee",
  "planHint": "Karoora jijjiiruuf ykn mirkanaa'uuf botii baniitii baafata isaa fayyadami: Karoora koo, Mirkanaa'i.",
  "shareLink": "Geessituu suuqii kee",
  "copy": "Geessituu garagalchi",
  "copied": "Geessituun garagalfameera",
  "f_todo": "Kan hojjetamu",
  "f_payment": "Kaffaltii",
  "f_shipped": "Karaa irra",
  "f_done": "Xumurame",
  "f_all": "Hunda",
  "noOrdersS": "Asitti ajajni hin jiru",
  "sst_placed": "Haaraa",
  "sst_accepted": "Fudhatame",
  "sst_packed": "Qophaa'e",
  "sst_shipped": "Karaa irra",
  "sst_delivered": "Ga'eera",
  "sst_handed_over": "Ga'eera, bitataa eegaa",
  "sst_problem": "Bitataan hin geenye jedha",
  "sst_cancelled": "Haqame",
  "sst_awaiting_payment": "Kaffaltii eegaa",
  "do_accepted": "Ajaja fudhadhu",
  "do_packed": "Qophaa'e jedhi",
  "do_shipped": "Ergame jedhi",
  "do_handed_over": "Ga'eera jedhi",
  "problems": "Bitataan hin geenye jedhe",
  "cancel": "Ajaja haqi",
  "cancelAsk": "Ajaja kana haqxaa? Bitaan ni beeksifama, kuusaanis deebi'a.",
  "call": "Bilbili",
  "map": "Kaartaa bani",
  "payCod": "Yeroo ga'u kaffali",
  "payPaid": "Kaffalameera",
  "payReviewS": "Kaffaltii kana mirkaneessi",
  "payAwait": "Bitaan akka kaffalu eegaa",
  "payDisputed": "Falmii kaffaltii",
  "reference": "Lakkoofsa",
  "showShot": "Suuraa agarsiisi",
  "got": "Maallaqni ga'eera",
  "notGot": "Hin geenye",
  "confirmPayHint": "Deebii kennuu dura appii baankii ykn waalleetii kee ilaali.",
  "addProduct": "Oomisha dabali",
  "editProduct": "Oomisha gulaali",
  "noProductsS": "Ammaaf oomishni hin jiru. Isa jalqabaa dabali.",
  "hiddenTag": "Dhokate",
  "stockN": "{n} kuusaa keessa",
  "price": "Gatii (qarshii)",
  "pname": "Maqaa",
  "descr": "Ibsa",
  "category": "Gosa",
  "none": "Homaa",
  "stockLabel": "Kuusaa",
  "addPhotos": "Suuraa dabali",
  "photosHint": "Hanga suuraa {n}. Inni jalqabaa suuraa fuulaati.",
  "makeCover": "Suuraa fuulaa godhi",
  "removePhoto": "Suuraa haqi",
  "tooManyPhotos": "Oomishni tokko yoo baay'ate suuraa {n} qabaachuu danda'a.",
  "save": "Olkaa'i",
  "saved": "Olkaa'ameera",
  "hide": "Bittoota irraa dhoksi",
  "show": "Bittootatti agarsiisi",
  "uploading": "Suuraa olkaa'aa jira",
  "shopInfo": "Odeeffannoo suuqii",
  "sname": "Maqaa suuqii",
  "city": "Magaalaa",
  "sphone": "Bilbila",
  "codTitle": "Yeroo ga'u maallaqaan",
  "codOn": "Banaa: bittoonni yeroo ajajni ga'u kaffaluu danda'u",
  "codOff": "Cufaa: bittoonni dura kaffaluu qabu",
  "zones": "Naannolee geejjibaa",
  "zonesHint": "Naannoon hin jiru jechuun geejjibni bakka hundaatti bilisa.",
  "zoneName": "Maqaa naannoo",
  "zoneFee": "Kaffaltii (qarshii, 0 = bilisa)",
  "add": "Dabali",
  "accounts": "Herregoota kaffaltii",
  "accountsHint": "Bittoonni kallattiin herregoota kanaan siif kaffalu.",
  "provider": "Baankii ykn waalleetii",
  "number": "Lakkoofsa herregaa",
  "walletNumber": "Lakkoofsa bilbila waalleetii",
  "holder": "Maqaa abbaa herregaa",
  "bankName": "Maqaa baankii",
  "del": "Haqi",
  "s_title": "Maqaa oomishaa galchi.",
  "s_price": "Gatii 0 ol galchi.",
  "s_stock": "Lakkoofsa kuusaa, 0 ykn isaa ol galchi.",
  "s_category": "Gosa sirrii filadhu.",
  "s_plan_limit": "Daangaan oomishaa karoora keetii ga'eera. Dabaluuf botii keessatti ol guddisi (baafata: Karoora koo).",
  "s_need_account": "Dura herrega kaffaltii dabali: bittoonni yeroo hunda karaa kaffaltii qabaachuu qabu.",
  "s_bad_state": "Ajajni kun amma jijjiirameera. Irra deebi'ii fe'iitii yaali.",
  "s_phone": "Lakkoofsa bilbila Itoophiyaa sirrii galchi.",
  "s_number": "Lakkoofsa sirrii galchi.",
  "s_label": "Maqaa baankii galchi.",
  "s_holder": "Maqaa abbaa herregaa galchi.",
  "s_fee": "Kaffaltii 0 ykn isaa ol galchi.",
  "s_name": "Maqaa galchi.",
  "s_city": "Magaalaa galchi.",
  "s_too_large": "Suuraan kun baay'ee guddaa dha (yoo baay'ate MB 5).",
  "s_bad_image": "Maaloo suuraa JPG ykn PNG fayyadami.",
  "s_upload_failed": "Suuraan olkaa'amuu hin dandeenye. Irra deebi'ii yaali.",
  "s_not_a_seller": "Suuqiin kee hojii irra hin jiru.",
  "s_too_many_photos": "Oomishni tokko yoo baay'ate suuraa 8 qabaachuu danda'a.",
  "s_options": "Filannoowwan ilaali: tokkoon tokkoon maqaa fi yoo xiqqaate gatii tokko barbaada, gatiin lama irra deddeebi'uu hin qabu (yoo baay'ate filannoo 2, tokkoon gatii 12).",
  "s_variants": "Oomishaaf gatii fi kuusaa guuti.",
  "s_variant_values": "Sararri gabatee tokko filannoowwan waliin wal hin simu. Gatii filannoo ilaali.",
  "s_variant_duplicate": "Sarara lama walitti qabama walfakkaataa qabu.",
  "s_variant_none_active": "Yoo xiqqaate walitti qabamni tokko argamuu qaba.",
  "s_condition": "Haala filadhu.",
  "s_plan_promotions": "Koodiin hir'isaa fi gatiin hir'ifame karoorota Basic fi Pro keessatti argamu. Botii keessatti ol guddisi: 💎 Karoora koo.",
  "s_plan_insights": "Ajajoota baasuun karoorota Basic fi Pro keessatti argama. Botii keessatti ol guddisi: 💎 Karoora koo.",
  "s_plan_staff": "Daangaan gargaartota karoora keetii ga'eera. Botii keessatti ol guddisi: 💎 Karoora koo.",
  "s_plan_posts": "Maxxansi chaanaalii har'aa karoora keetii dhumeera. Booda yaali, ykn botii keessatti ol guddisi: 💎 Karoora koo.",
  "s_compare_at": "Gatiin durii gatii ol ta'uu qaba (hir'isni yoo hin jirre duwwaa dhiisi).",
  "s_free_delivery_over": "Maallaqa galchi, ykn duwwaa dhiisi.",
  "s_code_code": "Koodiiwwan qubee, lakkoofsa, - ykn _ 3-20 dha.",
  "s_code_value": "Hir'isa 0 ol galchi (yoo baay'ate 90%).",
  "s_code_min": "Ajaja xiqqaa ilaali.",
  "s_code_uses": "Daangaan itti fayyadamaa 1 ykn isaa ol ta'uu qaba.",
  "s_code_days": "Yeroon dhumaa guyyaa 1-365 ta'uu qaba.",
  "s_code_taken": "Maqaa kanaan koodii duraan qabda.",
  "s_value": "Hir'isa galchi.",
  "courierLink": "Geessituu ergamaa",
  "courierCopied": "Geessituun ergamaa garagalfameera. Nama geessuuf ergi.",
  "byKmTitle": "Kaffaltii geejjibaa fageenyaan",
  "byKmHint": "Bittoota bakka isaanii qoodaniif: kaffaltii jalqabaa + kaffaltii km tokkoo (sarara qajeelaa suuqii kee irraa waan ta'eef, gatii km tokkoo fageenya karaa caalaa xiqqoo ol kaa'i), hanga fageenya guddaa. Bittoonni bakka hin qoodne naannoo armaan olii filatu, kanaaf yoo xiqqaate naannoo tokko qabaadhu.",
  "pickupPin": "Bakka suuqii kee (latitude, longitude)",
  "pinHere": "Bakka ani jiru fayyadami",
  "pinFailed": "Bakka kee argachuu hin dandeenye. Barreessi, ykn bakka hayyami.",
  "kmBase": "Kaffaltii jalqabaa",
  "kmFee": "Km tokkoof",
  "kmMax": "Km guddaa",
  "s_pickup": "Bakka akkasitti galchi: latitude, longitude",
  "s_km_base_fee": "Kaffaltii jalqabaa ilaali.",
  "s_km_fee": "Kaffaltii km tokkoo ilaali.",
  "s_km_max": "Fageenyi guddaan km 1-1000 ta'uu qaba.",
  "exportOrders": "Ajajoota baasi (CSV)",
  "exportSent": "Chaatii botii waliin qabdu keessatti ergameera.",
  "lowStockAt": "Akeekkachiisa kuusaa xiqqaa (baay'ina hafe)",
  "s_low_stock_at": "Lakkoofsa 0 hanga 1000 galchi.",
  "oldPrice": "Gatii durii (hir'isa)",
  "oldPriceHint": "Dirqama miti: sarara irra kaa'amee mul'ata",
  "freeOver": "Geejjibni bilisa irraa (qarshii)",
  "freeOverHint": "Duwwaa = yeroo hunda kaffaltii naannoo",
  "codesTitle": "Koodiiwwan hir'isaa",
  "codesHint": "Bittoonni yeroo ajajan koodii galchu. Meeshaalee irraa hir'ifama, geejjiba irraa miti.",
  "codeUses": "al {n} itti fayyadame",
  "codeMin": "xiqqaate {a}",
  "codeUntil": "hanga {d}",
  "codePause": "Dhaabi",
  "codeResume": "Itti fufi",
  "codeName": "Koodii, fkn. EID10",
  "codeValue": "Hir'isa",
  "codeKind": "Dhibbeentaa ykn qarshii",
  "codeMinLabel": "Ajaja xiqqaa (dirqama miti)",
  "codeUsesLabel": "Daangaa itti fayyadamaa (dirqama miti)",
  "codeDaysLabel": "Guyyaa meeqaaf (dirqama miti)",
  "codeCreate": "Koodii uumi",
  "s_no_channel": "Dura chaanaalii kee walqabsiisi (Qindaa'ina → Chaanaalii).",
  "s_hidden_product": "Oomishni kun dhokateera. Dura agarsiisiitii maxxansi.",
  "s_post_failed": "Maxxansi erguu hin dandeenye. Botiin ammas bulchaa chaanaalii keetii ta'uu ilaali.",
  "channelTitle": "Chaanaalii",
  "channelLinkedHint": "Oomishaalee fuula tokkoon tokkoon oomishaa irraa maxxansi. Yeroo oomishni dhumu ykn jijjiiramu maxxansi ofumaan haaromfama.",
  "channelHowTo": "Chaanaalii Telegram kee walqabsiisi: bani → Administrators → Add administrator → @{bot}, Post messages fi Edit messages of others hayyami. Botiin chaatii keessatti mirkaneessa.",
  "channelUnlink": "Chaanaalii addaan baasi",
  "channelUnlinkAsk": "Chaanaalii kana addaan baastaa? Botiin keessaa ba'a, maxxansaaleen isaas haaromfamuu dhaabu.",
  "postToChannel": "Chaanaalitti maxxansi",
  "posted": "Chaanaalii keetti maxxanfameera",
  "s_owner_only": "Kana kan godhu abbaa suuqii qofa.",
  "staffTitle": "Hojjettoota",
  "staffHint": "Gargaartonni ajajoota, oomishaalee fi mirkaneessa kaffaltii hojjechuu danda'u. Herregoonni kaffaltii, karoorri, hojjettoonni fi qindaa'inni kun siin waliin hafu.",
  "inviteStaff": "Gargaaraa affeeri",
  "inviteLink": "Geessituu kana gargaaraa keetiif ergi. Al tokko, sa'aatii {h}f hojjeta:",
  "staffRemoveAsk": "Gargaaraa kana suuqii kee irraa haqxaa?",
  "s_links": "Geessituuwwan ilaali: maqaa fayyadamaa marsariitii sanaa (fkn. @my_shop), ykn geessituu fuula kee achii kenni.",
  "profile": "Seenaa suuqii",
  "profileHint": "Bittoonni kana fuula suuqii kee fi botii irratti argu.",
  "logo": "Loogoo",
  "cover": "Suuraa fuulaa",
  "addPic": "Suuraa filadhu",
  "changePic": "Suuraa jijjiiri",
  "shopAddress": "Teessoo suuqii",
  "hours": "Sa'aatii hojii",
  "hoursHint": "fkn. Wiixata–Sanbata 9:00–19:00",
  "policy": "Geejjibaa fi deebisuu",
  "policyHint": "fkn. Finfinnee keessatti sa'aatii 24 keessatti geessina. Guyyaa 3 keessatti deebisuun ni danda'ama.",
  "linksHint": "Fuulawwan kee bakka biraa: tokkoon tokkoon marsariitii irratti maqaa fayyadamaa kee barreessi.",
  "s_attributes": "Oomishni tokko yoo baay'ate bal'ina 20 qabaachuu danda'a.",
  "brand": "Birandii",
  "condition": "Haala",
  "priceStock": "Gatii fi kuusaa",
  "sku": "Koodii (dirqama miti)",
  "available": "Ni argama",
  "hasOptions": "Oomishni kun filannoo qaba (fkn. saayizii ykn halluu)",
  "optName": "Maqaa filannoo, fkn. Saayizii",
  "optValues": "Gatiiwwan qoodduun addaan baafaman, fkn. S, M, L",
  "addOption": "Filannoo dabali",
  "removeOption": "Filannoo haqi",
  "variantsHint": "Walitti qabama tokkoof sarara tokko, tokkoon gatii fi kuusaa mataa isaa qaba. Kanneen hin qabne mallattoo irraa kaasi.",
  "detailsTitle": "Bal'ina",
  "detailsHint": "Bittootatti akka gabateetti mul'ata. Dhiisuuf gatii duwwaa dhiisi.",
  "addDetail": "Bal'ina dabali",
  "detailName": "Maqaa",
  "detailValue": "Gatii",
  "sst_refused": "Didame",
  "refusedBtn": "Bitaan dide",
  "refusedAsk": "Bitaan ajaja dideera moo deebii hin kennine? Kuusaan ni deebi'a, bitaan kunis suuqii kee keessatti dura kaffaluu qaba.",
  "refusedNote": "Bitaan kun amma suuqii kee keessatti dura kaffaluu qaba.",
  "allowCod": "Yeroo ga'u kaffaluu irra deebi'ii hayyami",
  "codAllowed": "Bitaan kun irra deebi'ee yeroo ga'u kaffaluu danda'a.",
  "codAlreadyAllowed": "Bitaan kun duraanuu yeroo ga'u kaffaluu danda'a.",
  "bcTitle": "Maamiltoota keetiif ergaa",
  "bcHint": "Bittoota {n} ajajni irraa ga'eef ergama. Torban kana: {limit} keessaa {used}.",
  "bcSent": "{n} ga'e",
  "bcSending": "ergamaa jira…",
  "bcLimit": "Ergaa torban kanaa fayyadamteetta. Inni jalqabaa guyyaa 7 yeroo guutu irra deebitee erguu dandeessa.",
  "bcNone": "Ammaaf namni ergaan itti ergamu hin jiru: ergaan bittoota ajajni irraa ga'eef ergama.",
  "bcText": "Ergaa",
  "bcTextHint": "fkn. Kophee haaraan dhufeera! Torban kana koodii NEW10n 10% hir'isa",
  "bcProduct": "Oomisha agarsiisi (dirqama miti)",
  "bcSend": "Maamiltoota {n}f ergi",
  "bcAsk": "Ergaa kana maamiltoota {n}f ergitaa?",
  "bcQueued": "Amma ergamaa jira. Yeroo hundi argatan botiin sitti hima.",
  "s_plan_broadcasts": "Ergaan maamiltootaaf karoorota Basic fi Pro keessatti argama. Botii keessatti ol guddisi: 💎 Karoora koo.",
  "s_bc_text": "Dura ergaa barreessi (hanga qubee 700).",
  "s_bc_product": "Oomishni sun hin argamu.",
  "s_bc_no_recipients": "Ammaaf namni ergaan itti ergamu hin jiru.",
  "friendTitle": "Michuu affeeri",
  "friendHint": "Bittoonni ajajni isaanii ga'e geessituu mataa isaaniitiin michoota affeeruu danda'u. Michuun ajaja isaa jalqabaa irratti hir'isa kana argata; ajajni michuu yeroo ga'u bitaanis ajaja itti aanu irratti hir'isa walfakkaataa argata. Duwwaa = cufaa.",
  "friendValue": "Badhaasa, fkn. 10",
  "s_friend_reward": "Badhaasa galchi: 1 hanga 50%, ykn maallaqa 0 ol.",
  "codePartner": "Maqaa uumaa (dirqama miti)",
  "codeCommission": "Komishinii uumaa % (dirqama miti)",
  "partnerStats": "ajajoota {o} ga'an · gurgurtaa {s} · argame {e} · kan kaffalamu {w}",
  "partnerPaid": "Kaffaleera",
  "partnerPaidAsk": "Uumaaf {a} akka kaffalte galmeessitaa?",
  "partnerPage": "Fuula uumaa garagalchi",
  "partnerCopied": "Geessituun garagalfameera. Uumaaf ergi: lakkoofsota walfakkaatan isaanitti agarsiisa.",
  "s_code_partner": "Maqaan uumaa yoo baay'ate qubee 60 ta'uu danda'a.",
  "s_code_commission": "Komishiniin maqaa uumaa barbaada, 0 ol fi yoo baay'ate 50% ta'uu qaba.",
  "saleEnds": "Hir'isni kan xumuramu (dirqama miti)",
  "saleEndsHint": "Gatii durii barbaada. Yeroo kanatti (sa'aatii Itoophiyaa) gatiin durii deebi'ee gatii ta'a, maxxansi chaanaalii keessanis ni haaromfama.",
  "s_sale_ends_at": "Xumurri hir'isaa guyyoota 30 itti aanan keessa ta'uu qaba, oomishichis gatii durii barbaada.",
  "dealsTitle": "Hir'isa baay'inaa",
  "dealsHint": "Sadarkaa hanga 3, fakkeenyaaf meeshaa 2 −5%, meeshaa 3 −10%. Meeshaan baay'een hir'isa baay'ee kennuu qaba. Koodiin hir'isaa achi booda isa hafe irratti hojjeta. Dhaamsuuf hunda duwwaa dhiisaa.",
  "dealQty": "Meeshaalee (irraa)",
  "dealPercent": "% hir'isa",
  "s_deals": "Sadarkaan tokkoon tokkoon meeshaa 2 hanga 999 fi 1 hanga 50% barbaada, meeshaan baay'een hir'isa baay'ee kennuu qaba.",
  "posterOpen": "Poostara QR maxxanfamu",
  "posterHint": "Fuula koodii QR suuqii keessanii qabu. Iddoo gurgurtaa, minjaala ykn korojoo geejjibaaf maxxansaa.",
  "webTitle": "Marsariitii",
  "webHint": "Suuqii keessan marsariitii keenya irratti agarsiisaa. Bittoonni oomishaalee keessan Google irratti argatanii Telegram irratti ajajatu. Lakkoofsi bilbilaa keessanii hin mul'atu.",
  "webOn": "Marsariitii irratti mul'ata",
  "webOff": "Marsariitii irratti hin mul'atu",
  "webOpen": "Fuula koo bani",
  "s_on_website": "Marsariitiin ammallee hin qophoofne.",
});
Object.assign(TXT.ti, {
  "sOverview": "ሓፈሻዊ",
  "sOrders": "ትእዛዛት",
  "sProducts": "ፍርያት",
  "sSettings": "ቅጥዕታት",
  "newOrders": "ሓደሽቲ ትእዛዛት",
  "toConfirm": "ዝረጋገጹ ክፍሊታት",
  "ordersToday": "ትእዛዛት ሎሚ",
  "sales30": "መሸጣ 30 መዓልቲ",
  "toPack": "ዝጥቕለሉ",
  "onTheWay": "ኣብ መገዲ",
  "disputes": "ክፉታት ክርክራት",
  "delivered": "ዝበጽሑ ትእዛዛት",
  "plan": "ፕላን",
  "planUntil": "ክሳብ {d}",
  "productsUsed": "{u} ካብ {l} ፍርያት",
  "unlimited": "ብዘይ ገደብ",
  "planHint": "ፕላን ንምቕያር ወይ ንምርግጋጽ ቦት ክፈቱ እሞ ዝርዝሩ ተጠቐሙ፦ ፕላነይ፣ ተረጋገጽ።",
  "shareLink": "ሊንክ ድኳንኩም",
  "copy": "ሊንክ ቅዳሕ",
  "copied": "ሊንክ ተቐዲሑ",
  "f_todo": "ዝስራሕ",
  "f_payment": "ክፍሊታት",
  "f_shipped": "ኣብ መገዲ",
  "f_done": "ዝተወድአ",
  "f_all": "ኩሉ",
  "noOrdersS": "ኣብዚ ትእዛዝ የለን",
  "sst_placed": "ሓድሽ",
  "sst_accepted": "ተቐቢሉ",
  "sst_packed": "ተጠቕሊሉ",
  "sst_shipped": "ኣብ መገዲ",
  "sst_delivered": "በጺሑ",
  "sst_handed_over": "በጺሑ፣ ዓዳጊ ይጽበ",
  "sst_problem": "ዓዳጊ ኣይበጽሓንን ይብል",
  "sst_cancelled": "ተሰሪዙ",
  "sst_awaiting_payment": "ክፍሊት ይጽበ",
  "do_accepted": "ትእዛዝ ተቐበል",
  "do_packed": "ተጠቕሊሉ በል",
  "do_shipped": "ተላኢኹ በል",
  "do_handed_over": "በጺሑ በል",
  "problems": "ዓዳጊ ኣይበጽሓንን ዝበሎም",
  "cancel": "ትእዛዝ ሰርዝ",
  "cancelAsk": "ነዚ ትእዛዝ ክትሰርዙዎ? ዓዳጊ ክሕበር እዩ፣ መኽዘን ድማ ይምለስ።",
  "call": "ደውል",
  "map": "ካርታ ክፈት",
  "payCod": "ምስ በጽሐ ክፈል",
  "payPaid": "ተኸፊሉ",
  "payReviewS": "ነዚ ክፍሊት ኣረጋግጽ",
  "payAwait": "ዓዳጊ ክኸፍል ይጽበ",
  "payDisputed": "ክርክር ክፍሊት",
  "reference": "ቁጽሪ",
  "showShot": "ስእሊ ኣርኢ",
  "got": "ገንዘብ በጺሑ",
  "notGot": "ኣይበጽሐን",
  "confirmPayHint": "ቅድሚ ምምላስኩም ኣፕ ባንኪ ወይ ዋሌትኩም ርኣዩ።",
  "addProduct": "ፍርያት ወስኽ",
  "editProduct": "ፍርያት ኣመዓራሪ",
  "noProductsS": "ክሳብ ሕጂ ፍርያት የለን። ቀዳማይኩም ወስኹ።",
  "hiddenTag": "ተሓቢኡ",
  "stockN": "{n} ኣብ መኽዘን",
  "price": "ዋጋ (ብር)",
  "pname": "ሽም",
  "descr": "መግለጺ",
  "category": "ዓይነት",
  "none": "የለን",
  "stockLabel": "መኽዘን",
  "addPhotos": "ስእልታት ወስኽ",
  "photosHint": "ክሳብ {n} ስእልታት። እቲ ቀዳማይ ስእሊ ገጽ እዩ።",
  "makeCover": "ስእሊ ገጽ ግበሮ",
  "removePhoto": "ስእሊ ኣልይ",
  "tooManyPhotos": "ሓደ ፍርያት እንተበዝሐ {n} ስእልታት ክህልዎ ይኽእል።",
  "save": "ዓቅብ",
  "saved": "ተዓቂቡ",
  "hide": "ካብ ዓደግቲ ሕባእ",
  "show": "ንዓደግቲ ኣርኢ",
  "uploading": "ስእሊ ይሰቅል ኣሎ",
  "shopInfo": "ሓበሬታ ድኳን",
  "sname": "ሽም ድኳን",
  "city": "ከተማ",
  "sphone": "ስልኪ",
  "codTitle": "ምስ በጽሐ ብጥረ ገንዘብ",
  "codOn": "ክፉት፦ ዓደግቲ ትእዛዝ ምስ በጽሐ ክኸፍሉ ይኽእሉ",
  "codOff": "ዕጹው፦ ዓደግቲ መጀመርታ ክኸፍሉ ኣለዎም",
  "zones": "ቦታታት ምብጻሕ",
  "zonesHint": "ቦታ እንተዘይብሉ ምብጻሕ ኣብ ኩሉ ነጻ እዩ።",
  "zoneName": "ሽም ቦታ",
  "zoneFee": "ክፍሊት (ብር፣ 0 = ነጻ)",
  "add": "ወስኽ",
  "accounts": "ሕሳባት ክፍሊት",
  "accountsHint": "ዓደግቲ ብቐጥታ ናብዞም ሕሳባት ይኸፍሉኹም።",
  "provider": "ባንኪ ወይ ዋሌት",
  "number": "ቁጽሪ ሕሳብ",
  "walletNumber": "ቁጽሪ ስልኪ ዋሌት",
  "holder": "ሽም ወናኒ ሕሳብ",
  "bankName": "ሽም ባንኪ",
  "del": "ደምስስ",
  "s_title": "ሽም ፍርያት ኣእትዉ።",
  "s_price": "ካብ 0 ንላዕሊ ዋጋ ኣእትዉ።",
  "s_stock": "ቁጽሪ መኽዘን፣ 0 ወይ ልዕሊኡ ኣእትዉ።",
  "s_category": "ቅኑዕ ዓይነት ምረጹ።",
  "s_plan_limit": "ገደብ ፍርያት ፕላንኩም በጺሑ። ንምውሳኽ ኣብ ቦት ኣልዕሉ (ዝርዝር፦ ፕላነይ)።",
  "s_need_account": "መጀመርታ ሕሳብ ክፍሊት ወስኹ፦ ዓደግቲ ኩሉ ግዜ መገዲ ክፍሊት ክህልዎም ኣለዎ።",
  "s_bad_state": "እዚ ትእዛዝ ሕጂ ተቐይሩ። እንደገና ጽዓኑ እሞ ፈትኑ።",
  "s_phone": "ቅኑዕ ቁጽሪ ስልኪ ኢትዮጵያ ኣእትዉ።",
  "s_number": "ቅኑዕ ቁጽሪ ኣእትዉ።",
  "s_label": "ሽም ባንኪ ኣእትዉ።",
  "s_holder": "ሽም ወናኒ ሕሳብ ኣእትዉ።",
  "s_fee": "0 ወይ ልዕሊኡ ክፍሊት ኣእትዉ።",
  "s_name": "ሽም ኣእትዉ።",
  "s_city": "ከተማ ኣእትዉ።",
  "s_too_large": "እዚ ስእሊ ኣዝዩ ዓቢ እዩ (እንተበዝሐ 5 MB)።",
  "s_bad_image": "በጃኹም ስእሊ JPG ወይ PNG ተጠቐሙ።",
  "s_upload_failed": "ስእሊ ክሰቅል ኣይከኣለን። እንደገና ፈትኑ።",
  "s_not_a_seller": "ድኳንኩም ኣይሰርሕን ኣሎ።",
  "s_too_many_photos": "ሓደ ፍርያት እንተበዝሐ 8 ስእልታት ክህልዎ ይኽእል።",
  "s_options": "ምርጫታት ርኣዩ፦ ነፍሲ ወከፍ ሽምን እንተወሓደ ሓደ ዋጋን የድልዮ፣ ዋጋ ክደጋገም የብሉን (እንተበዝሐ 2 ምርጫታት፣ ነፍሲ ወከፍ 12 ዋጋታት)።",
  "s_variants": "ንፍርያት ዋጋን መኽዘንን ምልኡ።",
  "s_variant_values": "ሓደ መስመር ሰንጠረዥ ምስ ምርጫታት ኣይሰማማዕን። ዋጋታት ምርጫ ርኣዩ።",
  "s_variant_duplicate": "ክልተ መስመራት ሓደ ዓይነት ውህደት ኣለዎም።",
  "s_variant_none_active": "እንተወሓደ ሓደ ውህደት ክርከብ ኣለዎ።",
  "s_condition": "ኩነታት ምረጹ።",
  "s_plan_promotions": "ኮዳት ቅናሽን ዋጋታት ቅናሽን ኣካል ፕላናት Basic ከምኡ'ውን Pro እዮም። ኣብ ቦት ኣልዕሉ፦ 💎 ፕላነይ።",
  "s_plan_insights": "ትእዛዛት ምውጻእ ኣካል ፕላናት Basic ከምኡ'ውን Pro እዩ። ኣብ ቦት ኣልዕሉ፦ 💎 ፕላነይ።",
  "s_plan_staff": "ገደብ ሓገዝቲ ፕላንኩም በጺሑ። ኣብ ቦት ኣልዕሉ፦ 💎 ፕላነይ።",
  "s_plan_posts": "ናይ ሎሚ ልጥፋት ቻነል ፕላንኩም ተወዲኦም። ደሓር ፈትኑ፣ ወይ ኣብ ቦት ኣልዕሉ፦ 💎 ፕላነይ።",
  "s_compare_at": "ናይ ቀደም ዋጋ ካብ ዋጋ ክበልጽ ኣለዎ (ቅናሽ እንተዘየለ ባዶ ግደፉዎ)።",
  "s_free_delivery_over": "መጠን ኣእትዉ፣ ወይ ባዶ ግደፉዎ።",
  "s_code_code": "ኮዳት 3-20 ፊደላት፣ ቁጽርታት፣ - ወይ _ እዮም።",
  "s_code_value": "ካብ 0 ንላዕሊ ቅናሽ ኣእትዉ (እንተበዝሐ 90%)።",
  "s_code_min": "ዝተሓተ ትእዛዝ ርኣዩ።",
  "s_code_uses": "ገደብ ኣጠቓቕማ 1 ወይ ልዕሊኡ ክኸውን ኣለዎ።",
  "s_code_days": "ግዜ ምውዳእ 1-365 መዓልቲ ክኸውን ኣለዎ።",
  "s_code_taken": "በዚ ሽም ኮድ ቀዲሙ ኣለኩም።",
  "s_value": "ቅናሽ ኣእትዉ።",
  "courierLink": "ሊንክ መልእኽተኛ",
  "courierCopied": "ሊንክ መልእኽተኛ ተቐዲሑ። ነቲ ዘብጽሕ ሰብ ስደዱዎ።",
  "byKmTitle": "ክፍሊት ምብጻሕ ብርሕቀት",
  "byKmHint": "ቦታኦም ንዘካፍሉ ዓደግቲ፦ መበገሲ ክፍሊት + ክፍሊት ብኪ.ሜ (ካብ ድኳንኩም ቀጥታ መስመር ስለ ዝኾነ ዋጋ ብኪ.ሜ ካብ ርሕቀት መገዲ ቅሩብ ልዕል ኣብሉ)፣ ክሳብ ዝለዓለ ርሕቀት። ቦታ ዘየካፍሉ ዓደግቲ ኣብ ላዕሊ ቦታ ይመርጹ፣ ስለዚ እንተወሓደ ሓደ ቦታ ይሃልወኩም።",
  "pickupPin": "ቦታ ድኳንኩም (latitude, longitude)",
  "pinHere": "ዘለኹዎ ቦታ ተጠቐም",
  "pinFailed": "ቦታኹም ክርከብ ኣይከኣለን። ጽሓፉዎ፣ ወይ ቦታ ፍቐዱ።",
  "kmBase": "መበገሲ ክፍሊት",
  "kmFee": "ብኪ.ሜ",
  "kmMax": "ዝለዓለ ኪ.ሜ",
  "s_pickup": "ቦታ ከምዚ ኣእትዉ፦ latitude, longitude",
  "s_km_base_fee": "መበገሲ ክፍሊት ርኣዩ።",
  "s_km_fee": "ክፍሊት ብኪ.ሜ ርኣዩ።",
  "s_km_max": "ዝለዓለ ርሕቀት 1-1000 ኪ.ሜ ክኸውን ኣለዎ።",
  "exportOrders": "ትእዛዛት ኣውጽእ (CSV)",
  "exportSent": "ኣብ ቻትኩም ምስ ቦት ተላኢኹ።",
  "lowStockAt": "መጠንቀቕታ ውሑድ መኽዘን (ዝተረፈ ብዝሒ)",
  "s_low_stock_at": "ካብ 0 ክሳብ 1000 ቁጽሪ ኣእትዉ።",
  "oldPrice": "ናይ ቀደም ዋጋ (ቅናሽ)",
  "oldPriceHint": "ግዴታ ኣይኮነን፦ ተሰሪዙ ይርአ",
  "freeOver": "ምብጻሕ ነጻ ካብ (ብር)",
  "freeOverHint": "ባዶ = ኩሉ ግዜ ክፍሊት ቦታ",
  "codesTitle": "ኮዳት ቅናሽ",
  "codesHint": "ዓደግቲ ኣብ ምእዛዝ ኮድ የእትዉ። ካብ ኣቑሑ እዩ ዝጐድል፣ ካብ ምብጻሕ ኣይኮነን።",
  "codeUses": "{n} ግዜ ተጠቒሙ",
  "codeMin": "ዝተሓተ {a}",
  "codeUntil": "ክሳብ {d}",
  "codePause": "ደው ኣብል",
  "codeResume": "ቀጽል",
  "codeName": "ኮድ፣ ንኣብነት EID10",
  "codeValue": "ቅናሽ",
  "codeKind": "ብሚእታዊ ወይ ብብር",
  "codeMinLabel": "ዝተሓተ ትእዛዝ (ግዴታ ኣይኮነን)",
  "codeUsesLabel": "ገደብ ኣጠቓቕማ (ግዴታ ኣይኮነን)",
  "codeDaysLabel": "ንክንደይ መዓልቲ (ግዴታ ኣይኮነን)",
  "codeCreate": "ኮድ ፍጠር",
  "s_no_channel": "መጀመርታ ቻነልኩም ኣተኣሳስሩ (ቅጥዕታት → ቻነል)።",
  "s_hidden_product": "እዚ ፍርያት ተሓቢኡ ኣሎ። መጀመርታ ኣርእዩዎ፣ ድሕሪኡ ለጥፉዎ።",
  "s_post_failed": "ልጥፍ ክለኣኽ ኣይከኣለን። ቦት ሕጂ'ውን ኣመሓዳሪ ቻነልኩም ምዃኑ ርኣዩ።",
  "channelTitle": "ቻነል",
  "channelLinkedHint": "ፍርያት ካብ ገጽ ነፍሲ ወከፍ ፍርያት ለጥፉ። ፍርያት ምስ ተወድአ ወይ ምስ ተቐየረ ልጥፋት ባዕሎም ይሕደሱ።",
  "channelHowTo": "ቻነል ቴሌግራምኩም ኣተኣሳስሩ፦ ክፈቱዎ → Administrators → Add administrator → @{bot}፣ Post messages ከምኡ'ውን Edit messages of others ፍቐዱ። ቦት ኣብ ቻት የረጋግጽ።",
  "channelUnlink": "ቻነል ፍለ",
  "channelUnlinkAsk": "ነዚ ቻነል ክትፈልዩዎ? ቦት ካብኡ ይወጽእ፣ ልጥፋቱ ድማ ምሕዳስ የቋርጹ።",
  "postToChannel": "ናብ ቻነል ለጥፍ",
  "posted": "ናብ ቻነልኩም ተለጢፉ",
  "s_owner_only": "እዚ ክገብር ዝኽእል ወናኒ ድኳን ጥራይ እዩ።",
  "staffTitle": "ሰራሕተኛታት",
  "staffHint": "ሓገዝቲ ትእዛዛት፣ ፍርያትን ምርግጋጽ ክፍሊትን ክሰርሑ ይኽእሉ። ሕሳባት ክፍሊት፣ ፕላን፣ ሰራሕተኛታትን እዞም ቅጥዕታትን ምሳኹም ይጸንሑ።",
  "inviteStaff": "ሓጋዚ ዕደም",
  "inviteLink": "ነዚ ሊንክ ንሓጋዚኹም ስደዱ። ሓንሳብ፣ ን{h} ሰዓት ይሰርሕ፦",
  "staffRemoveAsk": "ነዚ ሓጋዚ ካብ ድኳንኩም ከተእልዩዎ?",
  "s_links": "ሊንክታት ርኣዩ፦ ናይቲ መርበብ ሽም ተጠቃሚኹም (ንኣብነት @my_shop)፣ ወይ ናብ ገጽኩም ዘሎ ሊንክ ሃቡ።",
  "profile": "መግለጺ ድኳን",
  "profileHint": "ዓደግቲ እዚ ኣብ ገጽ ድኳንኩምን ኣብ ቦትን ይርእዩዎ።",
  "logo": "ሎጎ",
  "cover": "ስእሊ ሽፋን",
  "addPic": "ስእሊ ምረጽ",
  "changePic": "ስእሊ ቀይር",
  "shopAddress": "ኣድራሻ ድኳን",
  "hours": "ሰዓታት ስራሕ",
  "hoursHint": "ንኣብነት ሰኑይ–ቀዳም 9:00–19:00",
  "policy": "ምብጻሕን ምምላስን",
  "policyHint": "ንኣብነት ኣብ ኣዲስ ኣበባ ኣብ ውሽጢ 24 ሰዓት ነብጽሕ። ኣብ ውሽጢ 3 መዓልቲ ምምላስ ይከኣል።",
  "linksHint": "ኣብ ካልእ ዘለዉ ገጻትኩም፦ ኣብ ነፍሲ ወከፍ መርበብ ሽም ተጠቃሚኹም ጽሓፉ።",
  "s_attributes": "ሓደ ፍርያት እንተበዝሐ 20 ዝርዝራት ክህልዎ ይኽእል።",
  "brand": "ብራንድ",
  "condition": "ኩነታት",
  "priceStock": "ዋጋን መኽዘንን",
  "sku": "ኮድ (ግዴታ ኣይኮነን)",
  "available": "ይርከብ",
  "hasOptions": "እዚ ፍርያት ምርጫታት ኣለዎ (ንኣብነት ዓቐን ወይ ሕብሪ)",
  "optName": "ሽም ምርጫ፣ ንኣብነት ዓቐን",
  "optValues": "ብኮማ ዝተፈለዩ ዋጋታት፣ ንኣብነት S, M, L",
  "addOption": "ምርጫ ወስኽ",
  "removeOption": "ምርጫ ኣልይ",
  "variantsHint": "ንነፍሲ ወከፍ ውህደት ሓደ መስመር፣ ነፍሲ ወከፍ ብናቱ ዋጋን መኽዘንን። ዘይብልኩም ምልክት ኣልዩ።",
  "detailsTitle": "ዝርዝር",
  "detailsHint": "ንዓደግቲ ከም ሰንጠረዥ ይርአ። ንምሕላፍ ዋጋ ባዶ ግደፉ።",
  "addDetail": "ዝርዝር ወስኽ",
  "detailName": "ሽም",
  "detailValue": "ዋጋ",
  "sst_refused": "ተነጺጉ",
  "refusedBtn": "ዓዳጊ ነጺጉዎ",
  "refusedAsk": "ዓዳጊ ትእዛዝ ነጺጉ ድዩ ወይስ ኣይመለሰን? መኽዘን ይምለስ፣ እዚ ዓዳጊ ድማ ኣብ ድኳንኩም መጀመርታ ክኸፍል ኣለዎ።",
  "refusedNote": "እዚ ዓዳጊ ሕጂ ኣብ ድኳንኩም መጀመርታ ክኸፍል ኣለዎ።",
  "allowCod": "ምስ በጽሐ ክፍሊት እንደገና ፍቐድ",
  "codAllowed": "እዚ ዓዳጊ እንደገና ምስ በጽሐ ክኸፍል ይኽእል።",
  "codAlreadyAllowed": "እዚ ዓዳጊ ድሮ ምስ በጽሐ ክኸፍል ይኽእል።",
  "bcTitle": "ንዓማዊልኩም መልእኽቲ",
  "bcHint": "ትእዛዝ ንዝበጽሖም {n} ዓደግቲ ይለኣኽ። ኣብዚ ሰሙን፦ ካብ {limit} {used}።",
  "bcSent": "{n} በጺሑ",
  "bcSending": "ይለኣኽ ኣሎ…",
  "bcLimit": "ናይዚ ሰሙን መልእኽትታት ተጠቒምኩም። እቲ ቀዳማይ 7 መዓልቲ ምስ መልአ እንደገና ክትሰዱ ትኽእሉ።",
  "bcNone": "ክሳብ ሕጂ መልእኽቲ ዝለኣኸሉ የለን፦ መልእኽትታት ትእዛዝ ንዝበጽሖም ዓደግቲ ይለኣኹ።",
  "bcText": "መልእኽቲ",
  "bcTextHint": "ንኣብነት ሓደሽቲ ጫማታት ኣትዮም! ኣብዚ ሰሙን ብኮድ NEW10 10% ቅናሽ",
  "bcProduct": "ፍርያት ኣርኢ (ግዴታ ኣይኮነን)",
  "bcSend": "ን{n} ዓማዊል ስደድ",
  "bcAsk": "ነዚ መልእኽቲ ን{n} ዓማዊል ክትሰዱዎ?",
  "bcQueued": "ሕጂ ይለኣኽ ኣሎ። ኩሎም ምስ በጽሖም ቦት ክሕብረኩም እዩ።",
  "s_plan_broadcasts": "መልእኽቲ ንዓማዊል ኣካል ፕላናት Basic ከምኡ'ውን Pro እዩ። ኣብ ቦት ኣልዕሉ፦ 💎 ፕላነይ።",
  "s_bc_text": "መጀመርታ መልእኽቲ ጽሓፉ (ክሳብ 700 ፊደላት)።",
  "s_bc_product": "እቲ ፍርያት ኣይርከብን።",
  "s_bc_no_recipients": "ክሳብ ሕጂ መልእኽቲ ዝለኣኸሉ የለን።",
  "friendTitle": "ዓርኪ ዕደሙ",
  "friendHint": "ትእዛዞም ዝበጽሖም ዓደግቲ ብናቶም ሊንክ ኣዕሩኽ ክዕድሙ ይኽእሉ። ዓርኪ ኣብ ቀዳማይ ትእዛዙ እዚ ቅናሽ ይረክብ፤ ትእዛዝ ዓርኪ ምስ በጽሐ ዓዳጊ'ውን ኣብ ዝቕጽል ትእዛዝ ተመሳሳሊ ቅናሽ ይረክብ። ባዶ = ዕጹው።",
  "friendValue": "ሽልማት፣ ንኣብነት 10",
  "s_friend_reward": "ሽልማት ኣእትዉ፦ ካብ 1 ክሳብ 50%፣ ወይ ካብ 0 ንላዕሊ መጠን።",
  "codePartner": "ሽም ፈጣሪ (ግዴታ ኣይኮነን)",
  "codeCommission": "ኮሚሽን ፈጣሪ % (ግዴታ ኣይኮነን)",
  "partnerStats": "{o} ትእዛዛት በጺሖም · {s} መሸጣ · ዝተረኽበ {e} · ዝኽፈል {w}",
  "partnerPaid": "ከፊለዮም",
  "partnerPaidAsk": "ንፈጣሪ {a} ከም ዝኸፈልኩም ክትምዝግቡ?",
  "partnerPage": "ገጽ ፈጣሪ ቅዳሕ",
  "partnerCopied": "ሊንክ ተቐዲሑ። ንፈጣሪ ስደዱዎ፦ ተመሳሳሊ ቁጽርታት የርእዮም።",
  "s_code_partner": "ሽም ፈጣሪ እንተበዝሐ 60 ፊደላት ክኸውን ይኽእል።",
  "s_code_commission": "ኮሚሽን ሽም ፈጣሪ የድልዮ፣ ካብ 0 ንላዕሊ ከምኡ'ውን እንተበዝሐ 50% ክኸውን ኣለዎ።",
  "saleEnds": "ቅናሽ ዝውዳእ (ግዴታ ኣይኮነን)",
  "saleEndsHint": "ናይ ቀደም ዋጋ የድሊ። በዚ ሰዓት (ሰዓት ኢትዮጵያ) ናይ ቀደም ዋጋ ደጊሙ ዋጋ ይኸውን፣ ናይ ቻነል ልጥፍኹም'ውን ይሕደስ።",
  "s_sale_ends_at": "መወዳእታ ቅናሽ ኣብ ዝመጽእ 30 መዓልቲ ክኸውን ኣለዎ፣ እቲ ፍርያት'ውን ናይ ቀደም ዋጋ የድልዮ።",
  "dealsTitle": "ቅናሻት ብዝሒ",
  "dealsHint": "ክሳብ 3 ደረጃታት፣ ንኣብነት 2 ኣቑሑ −5%፣ 3 ኣቑሑ −10%። ብዙሕ ኣቑሑ ብዙሕ ቅናሽ ክህብ ኣለዎ። ኮድ ቅናሽ ድሕሪኡ ኣብቲ ዝተረፈ ይሰርሕ። ንምጥፋእ ኩሉ ባዶ ግደፉ።",
  "dealQty": "ኣቑሑ (ካብ)",
  "dealPercent": "% ቅናሽ",
  "s_deals": "ነፍሲ ወከፍ ደረጃ ካብ 2 ክሳብ 999 ኣቑሑን ካብ 1 ክሳብ 50%ን የድልዮ፣ ብዙሕ ኣቑሑ ድማ ብዙሕ ቅናሽ ክህብ ኣለዎ።",
  "posterOpen": "ዝሕተም QR ፖስተር",
  "posterHint": "ናይ ድኳንኩም QR ኮድ ዘለዎ ገጽ። ንመሸጣ ቦታኹም፣ ጠረጴዛ ወይ ከረጺት መብጽሒ ሕተምዎ።",
  "webTitle": "መርበብ ሓበሬታ",
  "webHint": "ድኳንኩም ኣብ መርበብ ሓበሬታና ኣርእዩ። ገዛእቲ ፍርያትኩም ብጉግል ረኺቦም ብቴሌግራም ይእዝዙ። ቁጽሪ ስልክኹም ኣይርአን።",
  "webOn": "ኣብ መርበብ ሓበሬታ ይርአ",
  "webOff": "ኣብ መርበብ ሓበሬታ ኣይርአን",
  "webOpen": "ገጸይ ክፈት",
  "s_on_website": "መርበብ ሓበሬታ ገና ኣይተዳለወን።",
});
Object.assign(TXT.am, {
  "toPack": "የሚጠቀለሉ",
  "onTheWay": "በመንገድ ላይ",
  "disputes": "ክፍት ክርክሮች",
  "delivered": "የደረሱ ትዕዛዞች",
  "plan": "ፕላን",
  "planUntil": "እስከ {d}",
  "productsUsed": "{u} ከ{l} ምርቶች",
  "unlimited": "ገደብ የለሽ",
  "planHint": "ፕላንዎን ለመቀየር ወይም ለመረጋገጥ ቦቱን ከፍተው ማውጫውን ይጠቀሙ፦ ፕላኔ፣ ተረጋገጥ።",
  "shareLink": "የሱቅዎ ሊንክ",
  "f_all": "ሁሉም",
  "sst_awaiting_payment": "ክፍያ በመጠበቅ ላይ",
  "cancelAsk": "ይህን ትዕዛዝ ይሰርዙ? ገዢው ይነገረዋል፣ ክምችቱም ይመለሳል።",
  "map": "ካርታ ክፈት",
  "payCod": "ሲደርስ ይከፈላል",
  "payPaid": "ተከፍሏል",
  "payReviewS": "ይህን ክፍያ ያረጋግጡ",
  "payAwait": "ገዢው እንዲከፍል በመጠበቅ ላይ",
  "payDisputed": "የክፍያ ክርክር",
  "reference": "ቁጥር",
  "showShot": "ስክሪንሾቱን አሳይ",
  "confirmPayHint": "ከመመለስዎ በፊት የባንክ ወይም የዋሌት አፕዎን ይመልከቱ።",
  "editProduct": "ምርት አስተካክል",
  "noProductsS": "እስካሁን ምርት የለም። የመጀመሪያዎን ይጨምሩ።",
  "hiddenTag": "ተደብቋል",
  "stockN": "{n} በክምችት",
  "none": "ምንም",
  "hide": "ከገዢዎች ደብቅ",
  "show": "ለገዢዎች አሳይ",
  "uploading": "ፎቶ እየተጫነ ነው",
  "shopInfo": "የሱቅ መረጃ",
  "sname": "የሱቅ ስም",
  "city": "ከተማ",
  "sphone": "ስልክ",
  "codOn": "በርቷል፦ ገዢዎች ትዕዛዙ ሲደርስ መክፈል ይችላሉ",
  "codOff": "ጠፍቷል፦ ገዢዎች መጀመሪያ መክፈል አለባቸው",
  "zonesHint": "ዞን ከሌለ መላኪያ በሁሉም ቦታ ነፃ ነው።",
  "zoneName": "የዞን ስም",
  "zoneFee": "ክፍያ (ብር፣ 0 = ነፃ)",
  "accountsHint": "ገዢዎች በቀጥታ ወደነዚህ አካውንቶች ይከፍሉዎታል።",
  "provider": "ባንክ ወይም ዋሌት",
  "number": "የአካውንት ቁጥር",
  "walletNumber": "የዋሌት ስልክ ቁጥር",
  "holder": "የአካውንቱ ባለቤት ስም",
  "bankName": "የባንክ ስም",
  "s_title": "የምርቱን ስም ያስገቡ።",
  "s_price": "ከ0 በላይ ዋጋ ያስገቡ።",
  "s_stock": "የክምችት ቁጥር፣ 0 ወይም ከዚያ በላይ ያስገቡ።",
  "s_category": "ትክክለኛ ምድብ ይምረጡ።",
  "s_plan_limit": "የፕላንዎ የምርት ገደብ ደርሷል። ተጨማሪ ለመጨመር በቦቱ ያሳድጉ (ማውጫ፦ ፕላኔ)።",
  "s_need_account": "መጀመሪያ የክፍያ አካውንት ይጨምሩ፦ ገዢዎች ሁልጊዜ የመክፈያ መንገድ ሊኖራቸው ይገባል።",
  "s_bad_state": "ይህ ትዕዛዝ አሁን ተቀይሯል። እንደገና ጭነው ይሞክሩ።",
  "s_phone": "ትክክለኛ የኢትዮጵያ ስልክ ቁጥር ያስገቡ።",
  "s_number": "ትክክለኛ ቁጥር ያስገቡ።",
  "s_label": "የባንኩን ስም ያስገቡ።",
  "s_holder": "የአካውንቱን ባለቤት ስም ያስገቡ።",
  "s_fee": "0 ወይም ከዚያ በላይ ክፍያ ያስገቡ።",
  "s_name": "ስም ያስገቡ።",
  "s_city": "ከተማውን ያስገቡ።",
  "s_too_large": "ፎቶው በጣም ትልቅ ነው (ቢበዛ 5 MB)።",
  "s_bad_image": "እባክዎ የJPG ወይም PNG ፎቶ ይጠቀሙ።",
  "s_upload_failed": "ፎቶው ሊጫን አልቻለም። እንደገና ይሞክሩ።",
  "s_not_a_seller": "ሱቅዎ ንቁ አይደለም።",
  "s_too_many_photos": "አንድ ምርት ቢበዛ 8 ፎቶዎች ሊኖሩት ይችላሉ።",
  "s_options": "አማራጮቹን ያረጋግጡ፦ እያንዳንዱ ስምና ቢያንስ አንድ እሴት ይፈልጋል፣ እሴት መደገም የለበትም (ቢበዛ 2 አማራጮች፣ እያንዳንዱ 12 እሴቶች)።",
  "s_variants": "ለምርቱ ዋጋና ክምችት ይሙሉ።",
  "s_variant_values": "የሰንጠረዡ አንድ ረድፍ ከአማራጮቹ ጋር አይዛመድም። የአማራጭ እሴቶቹን ያረጋግጡ።",
  "s_variant_duplicate": "ሁለት ረድፎች አንድ አይነት ጥምረት አላቸው።",
  "s_variant_none_active": "ቢያንስ አንድ ጥምረት መገኘት አለበት።",
  "s_condition": "ሁኔታውን ይምረጡ።",
  "s_plan_promotions": "የቅናሽ ኮዶችና የቅናሽ ዋጋዎች የBasic እና Pro ፕላኖች አካል ናቸው። በቦቱ ያሳድጉ፦ 💎 ፕላኔ።",
  "s_plan_insights": "ትዕዛዞችን ማውጣት የBasic እና Pro ፕላኖች አካል ነው። በቦቱ ያሳድጉ፦ 💎 ፕላኔ።",
  "s_plan_staff": "የፕላንዎ የረዳቶች ገደብ ደርሷል። በቦቱ ያሳድጉ፦ 💎 ፕላኔ።",
  "s_plan_posts": "የፕላንዎ የዛሬ የቻናል ልጥፎች አልቀዋል። በኋላ ይሞክሩ፣ ወይም በቦቱ ያሳድጉ፦ 💎 ፕላኔ።",
  "s_compare_at": "የቀድሞው ዋጋ ከዋጋው መብለጥ አለበት (ቅናሽ ከሌለ ባዶ ይተዉት)።",
  "s_free_delivery_over": "መጠን ያስገቡ፣ ወይም ባዶ ይተዉት።",
  "s_code_code": "ኮዶች ከ3-20 ፊደሎች፣ ቁጥሮች፣ - ወይም _ ናቸው።",
  "s_code_value": "ከ0 በላይ ቅናሽ ያስገቡ (ቢበዛ 90%)።",
  "s_code_min": "ዝቅተኛውን ትዕዛዝ ያረጋግጡ።",
  "s_code_uses": "የአጠቃቀም ገደቡ 1 ወይም ከዚያ በላይ መሆን አለበት።",
  "s_code_days": "ማብቂያው ከ1-365 ቀናት መሆን አለበት።",
  "s_code_taken": "በዚህ ስም ኮድ አስቀድመው አለዎት።",
  "s_value": "ቅናሹን ያስገቡ።",
  "s_pickup": "ሎኬሽኑን እንዲህ ያስገቡ፦ latitude, longitude",
  "s_km_base_fee": "መነሻ ክፍያውን ያረጋግጡ።",
  "s_km_fee": "የኪ.ሜ ክፍያውን ያረጋግጡ።",
  "s_km_max": "ከፍተኛው ርቀት ከ1-1000 ኪ.ሜ መሆን አለበት።",
  "s_low_stock_at": "ከ0 እስከ 1000 ቁጥር ያስገቡ።",
  "s_no_channel": "መጀመሪያ ቻናልዎን ያገናኙ (ቅንብር → ቻናል)።",
  "s_hidden_product": "ይህ ምርት ተደብቋል። መጀመሪያ ያሳዩት፣ ከዚያ ይለጥፉት።",
  "s_post_failed": "ልጥፉ መላክ አልተቻለም። ቦቱ አሁንም የቻናልዎ አስተዳዳሪ መሆኑን ያረጋግጡ።",
  "s_owner_only": "ይህን ማድረግ የሚችለው የሱቁ ባለቤት ብቻ ነው።",
  "s_links": "ሊንኮቹን ያረጋግጡ፦ በዚያ ገጽ ያለዎትን የተጠቃሚ ስም (ለምሳሌ @my_shop)፣ ወይም ወደ ገጽዎ ያለውን ሊንክ ይስጡ።",
  "s_attributes": "አንድ ምርት ቢበዛ 20 ዝርዝሮች ሊኖሩት ይችላሉ።",
});
/* shop couriers */
Object.assign(TXT.en, {
  "couriersTitle": "Couriers",
  "couriersHint": "When an order is packed, each courier gets an offer in Telegram. The first to accept delivers it. {n} of {max}.",
  "inviteCourier": "Invite a courier",
  "courierInviteLink": "Send this link to your courier. It works once, for {h} hours:",
  "courierRemoveAsk": "Remove this courier? They stop getting your offers.",
  "courierPaused": "paused",
  "findCourier": "Find a courier",
  "offerAgain": "Offer it again",
  "courierOffered": "Offered to {n} courier(s). The chat tells you who takes it.",
  "courierBy": "{name} is delivering",
  "courierWaiting": "Offered to your couriers, waiting for one to accept",
  "s_courier_full": "You already have 10 couriers. Remove one to add another.",
  "s_courier_not_now": "This order can't be offered now: it already has a courier, or it is on its way or closed.",
  "s_courier_none_free": "None of your couriers is taking offers right now (all paused).",
  "s_courier_no_list": "You have no couriers yet. Add them in Settings → Couriers.",
  "s_courier_not_found": "This courier is no longer on your list."
});
Object.assign(TXT.am, {
  "couriersTitle": "አድራሾች",
  "couriersHint": "ትዕዛዝ ሲታሸግ እያንዳንዱ አድራሽ በቴሌግራም ጥያቄ ይደርሰዋል። መጀመሪያ የተቀበለው ያደርሳል። {max} ውስጥ {n}።",
  "inviteCourier": "አድራሽ ጋብዝ",
  "courierInviteLink": "ይህን ሊንክ ለአድራሽዎ ይላኩ። አንድ ጊዜ፣ ለ{h} ሰዓት ይሰራል፦",
  "courierRemoveAsk": "ይህን አድራሽ ያስወግዱ? ጥያቄዎችዎ አይደርሱትም።",
  "courierPaused": "ቆሟል",
  "findCourier": "አድራሽ ፈልግ",
  "offerAgain": "እንደገና አቅርብ",
  "courierOffered": "ለ{n} አድራሽ(ዎች) ቀርቧል። ማን እንደወሰደው በቻቱ ይነገርዎታል።",
  "courierBy": "{name} እያደረሰ ነው",
  "courierWaiting": "ለአድራሾችዎ ቀርቧል፣ አንዱ እስኪቀበል በመጠበቅ ላይ",
  "s_courier_full": "አስቀድመው 10 አድራሾች አሉዎት። ሌላ ለመጨመር አንዱን ያስወግዱ።",
  "s_courier_not_now": "ይህ ትዕዛዝ አሁን ሊቀርብ አይችልም፦ አድራሽ አለው፣ በመንገድ ላይ ነው ወይም ተዘግቷል።",
  "s_courier_none_free": "አሁን ከአድራሾችዎ ጥያቄ የሚቀበል የለም (ሁሉም ቆመዋል)።",
  "s_courier_no_list": "እስካሁን አድራሽ የለዎትም። በቅንብር → አድራሾች ይጨምሩ።",
  "s_courier_not_found": "ይህ አድራሽ ከእንግዲህ በዝርዝርዎ ውስጥ የለም።"
});
Object.assign(TXT.om, {
  "couriersTitle": "Geejjibdoota",
  "couriersHint": "Ajajni yeroo qophaa'u, geejjibaan hundi Telegram irratti gaaffii argata. Inni dura fudhate geessa. {max} keessaa {n}.",
  "inviteCourier": "Geejjibaa affeeri",
  "courierInviteLink": "Liinkii kana geejjibaa keessaniif ergaa. Al tokko, sa'aatii {h}f hojjeta:",
  "courierRemoveAsk": "Geejjibaa kana haqxu? Gaaffiiwwan keessan isa hin ga'an.",
  "courierPaused": "dhaabbate",
  "findCourier": "Geejjibaa barbaadi",
  "offerAgain": "Irra deebi'ii dhiyeessi",
  "courierOffered": "Geejjibdoota {n}f dhiyaateera. Eenyu akka fudhate chaatiin isinitti hima.",
  "courierBy": "{name} geessaa jira",
  "courierWaiting": "Geejjibdoota keessaniif dhiyaateera, tokko akka fudhatu eegaa jira",
  "s_courier_full": "Duraan geejjibdoota 10 qabdu. Kan biraa dabaluuf tokko haqaa.",
  "s_courier_not_now": "Ajaja kana amma dhiyeessuun hin danda'amu: geejjibaa qaba, karaa irra jira ykn cufameera.",
  "s_courier_none_free": "Amma geejjibdoota keessan keessaa gaaffii fudhatu hin jiru (hundi dhaabbataniiru).",
  "s_courier_no_list": "Ammaaf geejjibaa hin qabdan. Qindaa'ina → Geejjibdoota keessatti dabalaa.",
  "s_courier_not_found": "Geejjibaan kun kana booda tarree keessan keessa hin jiru."
});
Object.assign(TXT.ti, {
  "couriersTitle": "ኣብጻሕቲ",
  "couriersHint": "ትእዛዝ ምስ ተኣሰረ ነፍሲ ወከፍ ኣብጻሒ ብቴሌግራም ሕቶ ይበጽሖ። ቀዳማይ ዝተቐበለ የብጽሖ። {max} ውሽጢ {n}።",
  "inviteCourier": "ኣብጻሒ ዕደም",
  "courierInviteLink": "ነዚ ሊንክ ናብ ኣብጻሒኹም ስደዱ። ሓንሳእ፣ ን{h} ሰዓት ይሰርሕ፦",
  "courierRemoveAsk": "ነዚ ኣብጻሒ ከተውጽእዎ? ሕቶታትኩም ኣይበጽሕዎን።",
  "courierPaused": "ደው ኢሉ",
  "findCourier": "ኣብጻሒ ድለ",
  "offerAgain": "እንደገና ኣቕርብ",
  "courierOffered": "ን{n} ኣብጻሒ(ታት) ቀሪቡ። መን ከም ዝወሰዶ ብቻት ክንገረኩም እዩ።",
  "courierBy": "{name} የብጽሕ ኣሎ",
  "courierWaiting": "ንኣብጻሕትኹም ቀሪቡ፣ ሓደ ክሳብ ዝቕበል ይጽበ ኣሎ",
  "s_courier_full": "ድሮ 10 ኣብጻሕቲ ኣለዉኹም። ካልእ ንምውሳኽ ሓደ ኣውጽኡ።",
  "s_courier_not_now": "እዚ ትእዛዝ ሕጂ ክቐርብ ኣይክእልን፦ ኣብጻሒ ኣለዎ፣ ኣብ መገዲ እዩ ወይ ተዓጽዩ።",
  "s_courier_none_free": "ሕጂ ካብ ኣብጻሕትኹም ሕቶ ዝቕበል የለን (ኩሎም ደው ኢሎም)።",
  "s_courier_no_list": "ክሳብ ሕጂ ኣብጻሒ የብልኩምን። ኣብ ቅጥዕታት → ኣብጻሕቲ ወስኹ።",
  "s_courier_not_found": "እዚ ኣብጻሒ ደጊም ኣብ ዝርዝርኩም የለን።"
});
const STATUS_COLOR = { placed: "var(--clay)", shipped: "var(--saffron)", handed_over: "var(--saffron)", problem: "var(--clay)", delivered: "var(--leaf)", refused: "var(--clay)" };
const serr = e => { const k = "s_" + (e && e.message); const known = (TXT[X.lang] && TXT[X.lang][k]) || TXT.en[k]; return known ? t(k) : t("e_generic"); };
const fail2 = e => { if (e && e.status === 401) return fail(e); toast(serr(e)); };

/* ---------- state ---------- */
S.sel = { tab: "overview", ov: null, orders: null, ofilter: "todo", omore: false, opage: 0, products: null, quota: null, pq: "", pmore: false, ppage: 0,
  settings: null, edit: null, queue: [], busy: false, invite: null, cinvite: null,   // queue: photos picked but not uploaded yet [{file, url}]
  sf: { aprov: "telebirr", anum: "", aholder: "", alabel: "", zname: "", zfee: "", name: "", description: "", city: "", phone: "" } };
const T = S.sel;
const LOCALE = { en: "en-GB", am: "am-ET", om: "om-ET", ti: "ti-ET" };
const when = iso => new Date(iso).toLocaleString(LOCALE[X.lang] || "en-GB", { dateStyle: "short", timeStyle: "short" });

/* ---------- loading ---------- */
async function loadOverview() {
  try { T.ov = await api("/api/seller/overview"); } catch (e) { fail2(e); }
  if (isOwner()) try { T.bc = await api("/api/seller/broadcasts"); } catch (e) { fail2(e); }
  if (S.view === "seller") draw();
}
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
    kmMax: d.shop.km_max == null ? "" : String(d.shop.km_max),
    frValue: d.shop.friend_reward ? String(d.shop.friend_reward.value) : "", frKind: d.shop.friend_reward ? d.shop.friend_reward.kind : "percent" });
  for (let i = 0; i < 3; i++) { const x = d.shop.deals[i]; T.sf["dq" + i] = x ? String(x.min_qty) : ""; T.sf["dp" + i] = x ? String(x.percent) : ""; }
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
  if (todo.problems) alerts.push(`<button class="btn danger" data-act="sGo" data-tab="orders" data-f="todo">⚠️ ${t("problems")}: ${todo.problems}</button>`);
  if (todo.payments) alerts.push(`<button class="btn" data-act="sGo" data-tab="orders" data-f="payment">${t("toConfirm")}: ${todo.payments}</button>`);
  if (todo.disputes) alerts.push(`<p class="muted small" style="margin:0">${t("disputes")}: ${todo.disputes}</p>`);
  const planLine = `${esc(d.plan.name)}${d.plan.until ? ", " + t("planUntil", { d: new Date(d.plan.until).toLocaleDateString(LOCALE[X.lang] || "en-GB") }) : ""}`;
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
    <button class="btn alt" data-act="sExport" style="margin-top:8px">📄 ${t("exportOrders")}</button>${broadcastHtml()}`;
}
/* messages to past buyers (owner only) */
function broadcastHtml() {
  const b = T.bc, f = T.sf;
  if (!isOwner() || !b) return "";
  const head = `<h2 style="margin-top:22px">📣 ${t("bcTitle")}</h2><p class="muted small">${t("bcHint", { n: b.recipients, used: b.used, limit: b.limit })}</p>`;
  const recent = b.recent.length ? `<div class="sum">${b.recent.map(r => `<div><span>${when(r.created_at)} · ${esc(r.text.slice(0, 40))}${r.text.length > 40 ? "…" : ""}</span>
    <span>${r.status === "done" ? t("bcSent", { n: r.sent }) : t("bcSending")}</span></div>`).join("")}</div>` : "";
  let form;
  if (!b.limit) form = `<p class="muted small">${t("s_plan_broadcasts")}</p>`;
  else if (b.used >= b.limit) form = `<p class="muted small">${t("bcLimit")}</p>`;
  else if (!b.recipients) form = `<p class="muted small">${t("bcNone")}</p>`;
  else form = `<div class="field"><label for="sbc-text">${t("bcText")}</label><textarea id="sbc-text" data-sf="bcText" data-scope="sf" maxlength="${b.max_length}" placeholder="${t("bcTextHint")}">${esc(f.bcText || "")}</textarea></div>
    <div class="field"><label for="sbc-prod">${t("bcProduct")}</label><select id="sbc-prod" data-sf="bcProduct" data-scope="sf"><option value="">${t("none")}</option>
      ${b.products.map(p => `<option value="${p.id}" ${String(f.bcProduct) === String(p.id) ? "selected" : ""}>${esc(p.title)}</option>`).join("")}</select></div>
    <button class="btn" data-act="sBcast">${t("bcSend", { n: b.recipients })}</button>`;
  return head + form + recent;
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
  const courierLine = o.courier ? `<p class="small" style="margin:0">🛵 ${t("courierBy", { name: esc(o.courier) })}</p>`
    : o.courier_waiting ? `<p class="muted small" style="margin:0">🛵 ${t("courierWaiting")}</p>` : "";
  const findBtn = o.can_find_courier ? `<button class="btn alt" data-act="sFindCourier" data-id="${o.id}">🛵 ${t(o.courier_waiting ? "offerAgain" : "findCourier")}</button>` : "";
  const refuse = o.can_refuse ? `<button class="btn danger" data-act="sRefused" data-id="${o.id}">${t("refusedBtn")}</button>` : "";
  const allowCod = o.status === "refused" ? `<p class="muted small" style="margin:0">${t("refusedNote")}</p><button class="btn alt" data-act="sAllowCod" data-id="${o.id}">${t("allowCod")}</button>` : "";
  return `<div class="order"><div class="band awning" ${awn(o.id)}></div><div class="in">
    <div class="top"><b>#${esc(o.code)}</b><span class="status" style="color:${STATUS_COLOR[o.status] || "inherit"}">${t("sst_" + o.status)}</span></div>
    <div class="muted small">${when(o.created_at)}</div>
    <div style="margin:8px 0">${items}</div>
    <div class="price">${money(o.total)}</div><div class="small muted">${o.delivery_zone ? esc(o.delivery_zone) + ", " : ""}${esc(o.payment_label || t("cod"))}${payState ? ", " + payState : ""}</div>
    <div style="margin-top:10px"><div>${esc(o.buyer)}</div><div class="small">${esc(o.address)}</div>
      <div style="display:flex;gap:8px;margin-top:8px;flex-wrap:wrap"><a class="ghost small" style="text-decoration:none;color:inherit" href="tel:${phone}">${t("call")} ${phone}</a>${loc}</div></div>
    ${pp}<div style="display:grid;gap:8px;margin-top:12px">${courierLine}${next}${findBtn}${courierBtn}${cancel}${refuse}${allowCod}</div></div></div>`;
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

/* one discount code; a creator's code also shows its orders, sales and commission, and the creator's page */
function codeLine(c) {
  const head = `<div>${c.active ? "✅" : "⏸"} <b>${esc(c.code)}</b> −${c.kind === "percent" ? c.value + "%" : moneyText(c.value)}${c.partner ? ` · 👤 ${esc(c.partner)}` : ""}</div>
    <div class="muted small">${t("codeUses", { n: c.used })}${c.max_uses ? " / " + c.max_uses : ""}${c.min_subtotal ? ", " + t("codeMin", { a: moneyText(c.min_subtotal) }) : ""}${c.expires_at ? ", " + t("codeUntil", { d: new Date(c.expires_at).toLocaleDateString() }) : ""}</div>`;
  const s = c.stats;
  const partner = s ? `<div class="small" style="margin-top:4px">${t("partnerStats", { o: s.orders, s: moneyText(s.sales), e: moneyText(s.earned), w: moneyText(s.owed) })}</div>
    <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px">${s.owed > 0 ? `<button class="ghost small" data-act="sCodePaid" data-id="${c.id}" data-owed="${esc(moneyText(s.owed))}">${t("partnerPaid")}</button>` : ""}
    ${c.partner_url ? `<button class="ghost small" data-act="sCodePage" data-url="${esc(c.partner_url)}">${t("partnerPage")}</button>` : ""}</div>` : "";
  return `<div class="line"><div class="grow">${head}${partner}</div><button class="ghost small" data-act="sCodeToggle" data-id="${c.id}">${c.active ? t("codePause") : t("codeResume")}</button></div>`;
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
    ${d.discount_codes.map(codeLine).join("")}
    <div class="field" style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
      <input type="text" aria-label="${t("codeName")}" placeholder="${t("codeName")}" data-sf="ccode" data-scope="sf" value="${esc(f.ccode || "")}" maxlength="20" autocapitalize="characters">
      <div style="display:grid;grid-template-columns:1fr auto;gap:6px"><input type="text" inputmode="decimal" aria-label="${t("codeValue")}" placeholder="${t("codeValue")}" data-sf="cvalue" data-scope="sf" value="${esc(f.cvalue || "")}">
        <select aria-label="${t("codeKind")}" data-sf="ckind" data-scope="sf"><option value="percent" ${f.ckind !== "fixed" ? "selected" : ""}>%</option><option value="fixed" ${f.ckind === "fixed" ? "selected" : ""}>ETB</option></select></div>
      <input type="text" inputmode="decimal" aria-label="${t("codeMinLabel")}" placeholder="${t("codeMinLabel")}" data-sf="cmin" data-scope="sf" value="${esc(f.cmin || "")}">
      <input type="text" inputmode="numeric" aria-label="${t("codeUsesLabel")}" placeholder="${t("codeUsesLabel")}" data-sf="cuses" data-scope="sf" value="${esc(f.cuses || "")}">
      <input type="text" inputmode="numeric" aria-label="${t("codeDaysLabel")}" placeholder="${t("codeDaysLabel")}" data-sf="cdays" data-scope="sf" value="${esc(f.cdays || "")}">
      <input type="text" aria-label="${t("codePartner")}" placeholder="${t("codePartner")}" data-sf="cpartner" data-scope="sf" value="${esc(f.cpartner || "")}" maxlength="60">
      <input type="text" inputmode="decimal" aria-label="${t("codeCommission")}" placeholder="${t("codeCommission")}" data-sf="ccomm" data-scope="sf" value="${esc(f.ccomm || "")}"></div>
    <button class="btn alt" data-act="sCodeAdd">${t("codeCreate")}</button>
    <h2>🎁 ${t("friendTitle")}</h2><p class="muted small">${t("friendHint")}</p>
    <div class="field" style="display:grid;grid-template-columns:1fr auto auto;gap:8px">
      <input type="text" inputmode="decimal" aria-label="${t("friendValue")}" placeholder="${t("friendValue")}" data-sf="frValue" data-scope="sf" value="${esc(f.frValue)}">
      <select aria-label="${t("codeKind")}" data-sf="frKind" data-scope="sf"><option value="percent" ${f.frKind !== "fixed" ? "selected" : ""}>%</option><option value="fixed" ${f.frKind === "fixed" ? "selected" : ""}>ETB</option></select>
      <button class="btn alt" data-act="sFriendSave">${t("save")}</button></div>
    <h2>🛍 ${t("dealsTitle")}</h2><p class="muted small">${t("dealsHint")}</p>
    ${[0, 1, 2].map(i => `<div class="field" style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
      <input type="text" inputmode="numeric" aria-label="${t("dealQty")}" placeholder="${t("dealQty")}" data-sf="dq${i}" data-scope="sf" value="${esc(f["dq" + i])}">
      <input type="text" inputmode="numeric" aria-label="${t("dealPercent")}" placeholder="${t("dealPercent")}" data-sf="dp${i}" data-scope="sf" value="${esc(f["dp" + i])}"></div>`).join("")}
    <button class="btn alt" data-act="sDealsSave">${t("save")}</button>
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
    <h2>${t("couriersTitle")}</h2><p class="muted small">${t("couriersHint", { n: d.couriers.length, max: d.courier_max })}</p>
    ${d.couriers.map(c => `<div class="line"><div class="grow">🛵 ${esc(c.name)}${c.available ? "" : ` <span class="muted small">(${t("courierPaused")})</span>`}</div><button class="ghost small" data-act="sCourierDel" data-id="${c.id}">${t("del")}</button></div>`).join("")}
    ${T.cinvite ? `<p class="small" style="word-break:break-all">${t("courierInviteLink", { h: T.cinvite.hours })}<br>${esc(T.cinvite.link)}</p><button class="btn alt" data-act="sCInviteCopy">${t("copy")}</button>` : `<button class="btn alt" data-act="sCInvite">${t("inviteCourier")}</button>`}
    ${d.share_link ? `<h2>${t("shareLink")}</h2><p class="small" style="word-break:break-all">${esc(d.share_link)}</p><button class="btn alt" data-act="sCopy">${t("copy")}</button>
      <button class="btn alt" data-act="sPoster" style="margin-top:8px">🖨 ${t("posterOpen")}</button><p class="muted small">${t("posterHint")}</p>` : ""}
    ${d.website && d.role === "owner" ? `<h2>${t("webTitle")}</h2><p class="muted small">${t("webHint")}</p>
      <button class="opt" data-act="sWeb" style="width:100%;background:none;text-align:left" aria-pressed="${d.website.on}"><input type="checkbox" tabindex="-1" ${d.website.on ? "checked" : ""} style="pointer-events:none">${d.website.on ? t("webOn") : t("webOff")}</button>
      ${d.website.url ? `<button class="btn alt" data-act="sWebOpen" style="margin-top:8px">🌐 ${t("webOpen")}</button>` : ""}` : ""}`;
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
    <div class="field"><label for="p-was" class="muted small">${t("oldPrice")}</label><input id="p-was" type="text" inputmode="decimal" data-ep="single.compare_at" value="${esc(e.single.compare_at)}" placeholder="${t("oldPriceHint")}"></div>${saleEndHtml(e)}`;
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
    ${e.rows.length ? `<p class="muted small">${t("variantsHint")}</p><div style="overflow-x:auto"><table class="specs" id="vtable"><tr><td></td><td class="small">${t("price")}</td><td class="small">${t("oldPrice")}</td><td class="small">${t("stockLabel")}</td><td class="small">${t("sku")}</td><td class="small">${t("available")}</td></tr>${rows}</table></div>${saleEndHtml(e)}` : ""}`;
}
/* a flash sale: when it ends, the old prices become the prices again (local time) */
const saleEndHtml = e => `<div class="field"><label for="p-ends" class="muted small">${t("saleEnds")}</label>
  <input id="p-ends" type="datetime-local" data-ep="saleEnds" value="${esc(e.saleEnds || "")}"><p class="muted small" style="margin:4px 0 0">${t("saleEndsHint")}</p></div>`;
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
    known: p ? p.variants : [], rows: [], saleEnds: p && p.sale_ends_at ? p.sale_ends_at : "",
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
           condition: e.condition, attributes: Object.fromEntries(e.attrs.filter(a => a.k.trim()).map(a => [a.k.trim(), a.v])), options, variants,
           sale_ends_at: e.saleEnds || null };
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
  sRefused: async el => {
    if (!(await ask(t("refusedAsk")))) return;
    try { await api(`/api/seller/orders/${el.dataset.id}/refused`, { method: "POST", body: {} }); } catch (e) { fail2(e); }
    await afterOrderChange();
  },
  sAllowCod: async el => {
    try { const r = await api(`/api/seller/orders/${el.dataset.id}/allow-cod`, { method: "POST", body: {} }); toast(t(r.lifted ? "codAllowed" : "codAlreadyAllowed")); } catch (e) { fail2(e); }
  },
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
  sBcast: async () => {
    const text = (T.sf.bcText || "").trim();
    if (!text) return toast(t("s_bc_text"));
    if (!(await ask(t("bcAsk", { n: T.bc.recipients })))) return;
    try {
      T.bc = await api("/api/seller/broadcasts", { method: "POST", body: { text, product_id: T.sf.bcProduct || null } });
      T.sf.bcText = ""; T.sf.bcProduct = ""; buzz(); toast(t("bcQueued")); draw();
    } catch (e) { fail2(e); }
  },
  sExport: async () => { try { await api("/api/seller/export", { method: "POST", body: {} }); toast(t("exportSent")); } catch (e) { fail2(e); } },
  sLowSave: async () => { try { applySettings(await api("/api/seller/shop", { method: "PATCH", body: { low_stock_at: (T.sf.low || "").trim() } })); toast(t("saved")); draw(); } catch (e) { fail2(e); } },
  sCodeAdd: async () => {
    const f = T.sf, body = { code: f.ccode || "", kind: f.ckind === "fixed" ? "fixed" : "percent", value: num(f.cvalue || ""), min_subtotal: num(f.cmin || "") || 0, max_uses: (f.cuses || "").trim() || null, days: (f.cdays || "").trim() || null,
      partner: (f.cpartner || "").trim(), commission: (f.ccomm || "").trim() ? num(f.ccomm) : null };
    try { applySettings(await api("/api/seller/codes", { method: "POST", body })); Object.assign(T.sf, { ccode: "", cvalue: "", cmin: "", cuses: "", cdays: "", cpartner: "", ccomm: "" }); toast(t("saved")); draw(); } catch (e) { fail2(e); }
  },
  sCodePaid: async el => {
    if (!(await ask(t("partnerPaidAsk", { a: el.dataset.owed })))) return;
    try { applySettings(await api(`/api/seller/codes/${el.dataset.id}/paid`, { method: "POST", body: {} })); toast(t("saved")); draw(); } catch (e) { fail2(e); }
  },
  sCodePage: async el => { try { await navigator.clipboard.writeText(el.dataset.url); toast(t("partnerCopied")); } catch (e) { toast(el.dataset.url); } },
  sCodeToggle: async el => { try { applySettings(await api(`/api/seller/codes/${el.dataset.id}/toggle`, { method: "POST", body: {} })); draw(); } catch (e) { fail2(e); } },
  sFriendSave: async () => {
    const v = (T.sf.frValue || "").trim(), body = { friend_reward: v ? { kind: T.sf.frKind || "percent", value: num(v) } : null };
    try { applySettings(await api("/api/seller/shop", { method: "PATCH", body })); toast(t("saved")); draw(); } catch (e) { fail2(e); }
  },
  sDealsSave: async () => {
    const f = T.sf, rows = [0, 1, 2].filter(i => (f["dq" + i] || "").trim() || (f["dp" + i] || "").trim())
      .map(i => ({ min_qty: f["dq" + i].trim(), percent: (f["dp" + i] || "").trim() }));
    try { applySettings(await api("/api/seller/shop", { method: "PATCH", body: { deals: rows } })); toast(t("saved")); draw(); } catch (e) { fail2(e); }
  },
  sWeb: async () => { try { T.settings = await api("/api/seller/shop", { method: "PATCH", body: { on_website: !T.settings.website.on } }); draw(); } catch (e) { fail2(e); } },
  sWebOpen: () => { const u = T.settings.website.url; if (W.openLink) W.openLink(u); else window.open(u, "_blank"); },
  sPoster: () => { const u = T.settings.poster_url; if (W.openLink) W.openLink(u); else window.open(u, "_blank"); },
  sFreeSave: async () => { try { applySettings(await api("/api/seller/shop", { method: "PATCH", body: { free_delivery_over: num(T.sf.free || "") } })); toast(t("saved")); draw(); } catch (e) { fail2(e); } },
  sInvite: async () => { try { T.invite = await api("/api/seller/staff/invite", { method: "POST", body: {} }); draw(); } catch (e) { fail2(e); } },
  sInviteCopy: async () => { try { await navigator.clipboard.writeText(T.invite.link); toast(t("copied")); } catch (e) { toast(T.invite.link); } },
  sFindCourier: async el => {
    try { const r = await api(`/api/seller/orders/${el.dataset.id}/find-courier`, { method: "POST", body: {} }); buzz(); toast(t("courierOffered", { n: r.offered })); } catch (e) { fail2(e); }
    await afterOrderChange();
  },
  sCInvite: async () => { try { T.cinvite = await api("/api/seller/couriers/invite", { method: "POST", body: {} }); draw(); } catch (e) { fail2(e); } },
  sCInviteCopy: async () => { try { await navigator.clipboard.writeText(T.cinvite.link); toast(t("copied")); } catch (e) { toast(T.cinvite.link); } },
  sCourierDel: async el => { if (!(await ask(t("courierRemoveAsk")))) return; try { applySettings(await api(`/api/seller/couriers/${el.dataset.id}`, { method: "DELETE" })); toast(t("saved")); draw(); } catch (e) { fail2(e); } },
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