(() => {
  "use strict";
  const {get, navigate, config} = window.preview;
  const go = key => navigate(config.slots[key]);
  const byId = id => document.getElementById(id);
  const value = id => get(id).value.trim();
  const show = (id,text) => { get(id).textContent = text; };
  const on = (id,fn) => get(id).addEventListener("click",fn);
  const money = n => "$" + n;
  const count = (n,word) => n + " " + word + (n === 1 ? "" : "s");
  const listings = config.listings;
  const sellers = new Set(listings.map(item => item.seller));
  listings.at(-1).flagged = true;
  const accounts = new Map();
  let user = null, selected = null, editing = null, serial = 0;
  const role = name => user?.role === name;
  const mine = () => listings.filter(item => user && item.owner === user);
  function card(item,open) {
    const node = document.createElement("article");
    if (item.photo) {
      const image = document.createElement("img");
      image.src = item.photo; image.alt = item.title; image.className = "af-photo"; node.append(image);
    }
    for (const text of [item.category + " · " + item.city,item.title,money(item.price)]) {
      const block = document.createElement(node.childElementCount ? "strong" : "small");
      block.textContent = text; node.append(block);
    }
    const button = document.createElement("button");
    button.type = "button"; button.textContent = open ? "View listing" : "Select listing";
    if (open) button.dataset.testid = "listing-card-" + item.slug;
    button.onclick = () => {
      if (open) {
        selected = item;
        byId("item-title").textContent = item.title;
        byId("item-description").textContent = item.description || item.category;
        for (const key of ["price","city","condition","seller"]) {
          show("listing-detail-" + key,key === "price" ? money(item.price) : key === "seller" ? "Seller: " + item.seller : item[key]);
        }
        show("inquiry-success-message",""); go("detail");
      } else { editing = item; dashboard(); }
    };
    node.append(button);
    return node;
  }
  function search(reset = false) {
    const keys = ["search-input","category-filter","city-filter","max-price-input"];
    if (reset) keys.forEach(id => get(id).value = "");
    const [query,category,city,price] = keys.map(value);
    const matches = listings.filter(item =>
      (!category || item.category === category) && (!city || item.city === city) &&
      (!price || item.price <= Number(price)) &&
      [item.title,item.description || "",item.category].join(" ").toLowerCase().includes(query.toLowerCase()));
    show("home-feed-summary", user ? count(listings.length,"listing") : "Browse as guest");
    show("search-results-summary", reset ? count(matches.length,"listing") :
      count(matches.length,"result") + (matches.length === 1 ? ": " + matches[0].title : ""));
    byId("catalog").replaceChildren(...matches.map(item => card(item,true)));
  }
  function dashboard() {
    const rows = mine();
    if (!rows.includes(editing)) editing = rows[0];
    byId("owned").replaceChildren(...rows.map(item => card(item,false)));
    show("dashboard-ads-count",count(rows.length,"ad"));
    show("listing-price-value",editing ? money(editing.price) : "");
    show("favorite-count",count(rows.filter(item => item.favorite).length,"favorite"));
    byId("seller-info").textContent = role("Seller") ? "" : "Sign in as a seller to post an ad.";
  }
  function admin() {
    const allowed = role("Admin");
    show("admin-total-users",allowed ? count(sellers.size + accounts.size,"user") : "");
    show("admin-active-listings",allowed ? count(listings.length,"listing") : "");
    const flagged = listings.find(item => item.flagged);
    byId("moderation").textContent = !allowed ? "Sign in as an admin to moderate." :
      flagged ? "Flagged for review: " + flagged.title : "No flagged listings";
    get("flagged-listing-remove-btn").disabled = !allowed || !flagged;
  }
  function session(account) {
    user = account; editing = null; selected = null;
    show("user-role-badge",user?.role || "Guest");
    byId("account-info").textContent = user ? "Signed in as " + user.name : "Signed out";
    show("dashboard-messages-summary",""); show("inquiry-success-message","");
    for (const id of ["login-password-input","register-password-input","inquiry-message-input"]) get(id).value = "";
    dashboard(); admin(); search(true);
    if (user) go("catalog"); else go("account");
  }
  on("register-link", () => {go("account"); get("register-name-input").focus();});
  on("register-submit-btn", () => {
    const email = value("register-email-input").toLowerCase(), name = value("register-name-input");
    const password = value("register-password-input"), role = value("register-role-select");
    if (!email || !name || !password || !role || accounts.has(email)) {
      byId("account-info").textContent = "Complete the form with an unused email."; return;
    }
    const profile = {name,role,password,messages:[]};
    accounts.set(email,profile); session(profile);
  });
  on("logout-btn", () => session(null));
  on("login-submit-btn", () => {
    const account = accounts.get(value("login-email-input").toLowerCase());
    if (account && account.password === value("login-password-input")) session(account);
    else byId("account-info").textContent = "Check your demo email and password.";
  });
  on("reset-filters-btn", () => search(true));
  for (const key of ["search-btn","apply-filters-btn"]) on(key,() => search());
  for (const key of ["search-input","category-filter","city-filter","max-price-input"])
    get(key).addEventListener("input", () => search());
  on("send-inquiry-btn", () => {
    const message = value("inquiry-message-input");
    if (!role("Buyer") || !listings.includes(selected) || !message) {
      show("inquiry-success-message","Sign in as a buyer, choose an item and enter your message."); return;
    }
    const inbox = selected.owner?.messages || (selected.messages ||= []);
    inbox.push(user.name + ": " + message);
    get("inquiry-message-input").value = "";
    show("inquiry-success-message","Inquiry sent to seller");
  });
  on("dashboard-link", () => {dashboard(); go("seller");});
  on("messages-tab", () => show("dashboard-messages-summary", user?.messages.join(" · ") || "No messages yet"));
  const fields = {title:"listing-title-input",price:"listing-price-input",condition:"listing-condition-select",
                  city:"listing-city-select",description:"listing-description-input",category:"listing-category"};
  function edit(item) {
    editing = item;
    for (const [key,id] of Object.entries(fields)) get(id).value = item?.[key] ?? "";
    get("listing-image-upload").value = "";
    get("listing-title-input").focus();
  }
  on("new-listing-btn", () => edit(null));
  on("edit-listing-btn", () => edit(editing));
  on("save-listing-btn", () => {
    const values = Object.fromEntries(Object.entries(fields).map(([k,id]) => [k,value(id)]));
    const status = byId("seller-info");
    if (!role("Seller") || !values.title || !values.price || !Number.isFinite(+values.price) || +values.price < 0) {
      status.textContent = "A seller profile, title and valid price are required."; return;
    }
    if (!editing) {
      editing = {owner:user,seller:user.name,slug:"new-" + (++serial)};
      listings.unshift(editing);
    }
    Object.assign(editing,values,{price:+values.price,category:values.category || "Other"});
    const file = get("listing-image-upload").files[0];
    if (file && /^image\/(png|jpeg|webp)$/i.test(file.type) && file.size < 3000000) {
      const reader = new FileReader(), row = editing;
      reader.onload = () => { row.photo = reader.result; dashboard(); search(); };
      reader.readAsDataURL(file);
    }
    dashboard(); search(true); status.textContent = "Listing saved";
  });
  on("favorite-toggle-btn", () => {if (editing) editing.favorite = !editing.favorite; dashboard();});
  on("admin-dashboard-link", () => {admin(); go("admin");});
  on("flagged-listing-remove-btn", () => {
    const index = listings.findIndex(item => item.flagged);
    if (role("Admin") && index >= 0) {listings.splice(index,1); admin(); search(true);}
  });
  dashboard(); admin(); search(true);
})();
