// The admin panel (spec 021, contracts/admin-api.md). A plain script, no build step.
//
// AdminCore holds the page's own logic with no page (node checks it: tests/js/admin_check.mjs); the rest builds the
// page. Every piece of text from the server or a form goes onto the page with textContent, never as HTML. The server
// checks everything again: this page only makes it easier to get right.

(function () {
  "use strict";

  // --- the logic, with no page

  function slug(name) {
    const text = String(name || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
    return text || "item";
  }

  function parseWords(text) {
    return String(text || "").split(",").map((w) => w.trim()).filter(Boolean);
  }

  function number(text, what) {
    const value = Number(String(text).trim());
    if (String(text).trim() === "" || !Number.isFinite(value)) throw new Error(`${what}: ${JSON.stringify(text)} is not a number`);
    return value;
  }

  // "small=700, medium=1200" -> {small: 700, medium: 1200}
  function parseSizes(text) {
    const sizes = {};
    for (const part of String(text || "").split(",").map((p) => p.trim()).filter(Boolean)) {
      const [name, price] = part.split("=").map((p) => (p || "").trim());
      if (!name) throw new Error(`a size needs a name: ${JSON.stringify(part)}`);
      sizes[name] = number(price ?? "", `the price of ${name}`);
    }
    return sizes;
  }

  function formatSizes(sizes) {
    return Object.entries(sizes || {}).map(([k, v]) => `${k}=${v}`).join(", ");
  }

  function newItem() {
    return { id: "", saved: false, name: "", also: "", description: "", bySize: false, price: "", sizes: "", toppings: false };
  }

  function newTopping() {
    return { id: "", saved: false, name: "", also: "", price: "" };
  }

  function itemState(item) {
    const bySize = item.sizes != null;
    return { id: item.id || "", saved: Boolean(item.id), name: item.name || "", also: (item.also || []).join(", "),
             description: item.description || "", bySize, price: bySize ? "" : String(item.price ?? ""),
             sizes: bySize ? formatSizes(item.sizes) : "", toppings: Boolean(item.toppings) };
  }

  function stateFromView(view) {
    const d = view.details || {};
    const fees = d.fees || {};
    const hours = d.opening_hours || {};
    return {
      details: { name: d.name || "", delivery: String(fees.delivery ?? 0),
                 tax: fees.tax === "included" || fees.tax == null ? "included" : String(fees.tax),
                 minimum_order: String(d.minimum_order ?? 0), delivery_minutes: String(d.delivery_minutes ?? 45),
                 delivery_areas: (d.delivery_areas || []).join(", "), from: hours.from || "11:00", to: hours.to || "23:00",
                 payment: d.payment || "" },
      sections: (view.sections || []).map((s) => ({ name: s.name || "", items: (s.items || []).map(itemState) })),
      toppings: (view.toppings || []).map((t) => ({ id: t.id || "", saved: Boolean(t.id), name: t.name || "",
                                                    also: (t.also || []).join(", "), price: String(t.price ?? "") })),
      currency: view.currency || "", timezone: view.timezone || "", limits: { ...(view.limits || {}) },
    };
  }

  function itemToEdit(item) {
    const out = { name: item.name.trim() };
    if (item.id) out.id = item.id.trim();
    const also = parseWords(item.also);
    if (also.length) out.also = also;
    if (item.description.trim()) out.description = item.description.trim();
    if (item.bySize) {
      out.sizes = parseSizes(item.sizes);
    } else if (String(item.price).trim() !== "") {
      out.price = number(item.price, `the price of ${item.name || "an item"}`);
    }
    if (item.toppings) out.toppings = true;
    return out;
  }

  function toEdit(state, admin) {
    const d = state.details;
    const edit = {
      details: {
        name: d.name.trim(),
        fees: { delivery: number(d.delivery, "the delivery fee"),
                tax: d.tax.trim() === "" || d.tax.trim().toLowerCase() === "included" ? "included" : number(d.tax, "the tax") },
        minimum_order: number(d.minimum_order, "the minimum order"),
        delivery_minutes: number(d.delivery_minutes, "the delivery time"),
        delivery_areas: parseWords(d.delivery_areas),
        opening_hours: { from: d.from.trim(), to: d.to.trim() },
        payment: d.payment.trim(),
      },
      sections: state.sections.map((s) => ({ name: s.name.trim(), items: s.items.map(itemToEdit) })),
      toppings: state.toppings.map((t) => {
        const out = { name: t.name.trim(), price: number(t.price, `the price of ${t.name || "a topping"}`) };
        if (t.id) out.id = t.id.trim();
        const also = parseWords(t.also);
        if (also.length) out.also = also;
        return out;
      }),
    };
    if (admin) {
      edit.currency = state.currency.trim();
      edit.timezone = state.timezone.trim();
      edit.limits = Object.fromEntries(Object.entries(state.limits).map(([k, v]) => [k, number(v, k)]));
    }
    return edit;
  }

  // spec 024: a shop's websites, one per line in the box; the server checks each
  function sitesFromText(text) {
    return String(text || "").split(/\r?\n/).map((line) => line.trim()).filter((line) => line);
  }

  const core = { slug, parseWords, parseSizes, formatSizes, newItem, newTopping, stateFromView, itemToEdit, toEdit,
                 sitesFromText };
  if (typeof globalThis !== "undefined") globalThis.AdminCore = core;
  if (typeof document === "undefined" || !document.getElementById("app")) return; // node: the logic only

  // --- the page

  const app = document.getElementById("app");
  const whoLine = document.getElementById("who");
  let me = null; // {user, role, shop}

  function el(tag, props, ...children) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(props || {})) {
      if (key === "text") node.textContent = value;
      else if (key === "on") for (const [event, f] of Object.entries(value)) node.addEventListener(event, f);
      else if (key in node && typeof value !== "string") node[key] = value;
      else node.setAttribute(key, value);
    }
    for (const child of children) if (child != null) node.append(child);
    return node;
  }

  function field(label, input, hint) {
    return el("label", {}, el("span", { text: label }), input, hint ? el("small", { class: "hint", text: hint }) : null);
  }

  function input(value, onChange, type = "text", attrs = {}) {
    return el("input", { type, value: value ?? "", ...attrs, on: { input: (e) => onChange(e.target.value) } });
  }

  function message() {
    return el("p", { class: "message", role: "status" });
  }

  function say(node, text, ok) {
    node.textContent = text;
    node.className = "message " + (ok ? "ok" : "bad");
  }

  async function api(method, path, body) {
    const options = { method, headers: {}, credentials: "same-origin" };
    if (method !== "GET") {
      options.headers["content-type"] = "application/json";
      options.body = JSON.stringify(body ?? {});
    }
    const response = await fetch(path, options);
    let data = null;
    try { data = await response.json(); } catch (e) { data = null; }
    if (response.status === 401 && path !== "/api/admin/login") { me = null; showSignIn("Please sign in again."); }
    return { status: response.status, ok: response.ok, data };
  }

  function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); }

  function showWho() {
    clear(whoLine);
    if (!me) return;
    whoLine.append(document.createTextNode(`${me.user} (${me.role === "admin" ? "admin" : "owner"})`));
    if (me.role === "owner") whoLine.append(el("button", { type: "button", text: "Change password", on: { click: showPassword } }));
    whoLine.append(el("button", { type: "button", text: "Sign out", on: { click: async () => {
      await api("POST", "/api/admin/logout"); me = null; showWho(); showSignIn("Signed out.");
    } } }));
  }

  // sign in
  function showSignIn(note) {
    clear(app);
    let user = "", password = "";
    const status = message();
    if (note) say(status, note, true);
    const form = el("form", { class: "card", on: { submit: async (e) => {
      e.preventDefault();
      const r = await api("POST", "/api/admin/login", { user, password });
      if (r.ok) { me = r.data; showWho(); showShops(); }
      else say(status, (r.data && r.data.message) || "Could not sign in.", false);
    } } },
      el("h2", { text: "Sign in" }),
      field("User name", input("", (v) => { user = v; }, "text", { autocomplete: "username" })),
      field("Password", input("", (v) => { password = v; }, "password", { autocomplete: "current-password" })),
      el("div", { class: "actions" }, el("button", { type: "submit", class: "primary", text: "Sign in" })),
      status);
    app.append(form);
  }

  function showPassword() {
    clear(app);
    let current = "", next = "";
    const status = message();
    app.append(el("form", { class: "card", on: { submit: async (e) => {
      e.preventDefault();
      const r = await api("POST", "/api/admin/password", { current, new: next });
      say(status, r.ok ? "Your password is changed." : (r.data && r.data.message) || "Not changed.", r.ok);
    } } },
      el("h2", { text: "Change your password" }),
      field("Current password", input("", (v) => { current = v; }, "password", { autocomplete: "current-password" })),
      field("New password", input("", (v) => { next = v; }, "password", { autocomplete: "new-password" }), "At least 12 characters."),
      el("div", { class: "actions" }, el("button", { type: "submit", class: "primary", text: "Change it" }),
         el("button", { type: "button", text: "Back to the shops", on: { click: showShops } })),
      status));
  }

  // the shop list
  async function showShops() {
    clear(app);
    const r = await api("GET", "/api/admin/shops");
    if (!r.ok) return;
    const list = el("ul", { class: "shops" });
    for (const shop of r.data) {
      const open = el("button", { type: "button", text: shop.editable ? "Edit" : "View", on: { click: () => showShop(shop.id) } });
      list.append(el("li", {}, el("strong", { text: shop.name }), document.createTextNode(` (${shop.id}) `), open,
                     shop.error ? el("div", { class: "error", text: shop.error }) : null));
    }
    app.append(el("section", { class: "card" }, el("h2", { text: me.role === "admin" ? "Shops" : "Your shop" }), list));
    if (me.role === "admin") app.append(newShopForm());
    if (me.role === "owner" && r.data.length === 1) showShop(r.data[0].id);
  }

  function newShopForm() {
    const shop = { id: "", name: "", currency: "PKR", timezone: "Asia/Karachi" };
    const status = message();
    return el("form", { class: "card", on: { submit: async (e) => {
      e.preventDefault();
      const r = await api("POST", "/api/admin/shops", shop);
      if (r.ok) showShop(r.data.id);
      else say(status, (r.data && r.data.message) || "Not made.", false);
    } } },
      el("h2", { text: "A new shop" }),
      el("div", { class: "row" },
         field("Id", input("", (v) => { shop.id = v; }), "Lowercase letters, digits and _, such as corner_cafe. It cannot change later."),
         field("Name", input("", (v) => { shop.name = v; })),
         field("Currency", input("PKR", (v) => { shop.currency = v; })),
         field("Time zone", input("Asia/Karachi", (v) => { shop.timezone = v; }))),
      el("div", { class: "actions" }, el("button", { type: "submit", class: "primary", text: "Make the shop" })),
      status);
  }

  // one shop
  async function showShop(shopId, note) {
    clear(app);
    const r = await api("GET", `/api/admin/shops/${encodeURIComponent(shopId)}`);
    if (!r.ok) { app.append(el("p", { text: (r.data && r.data.message) || "The shop could not be opened." })); return; }
    const view = r.data;
    const state = stateFromView(view);
    let version = view.version;
    const admin = me.role === "admin";
    const editable = view.editable;
    const status = message();
    const menu = el("div");

    function details() {
      const d = state.details;
      const set = (k) => (v) => { d[k] = v; };
      return el("section", { class: "card" }, el("h2", { text: "The shop" }),
        el("div", { class: "row" },
           field("Name", input(d.name, set("name"))),
           field("Delivery fee", input(d.delivery, set("delivery"), "number", { min: "0" })),
           field("Tax", input(d.tax, set("tax")), "An amount, or included"),
           field("Minimum order", input(d.minimum_order, set("minimum_order"), "number", { min: "0" })),
           field("Delivery time (minutes)", input(d.delivery_minutes, set("delivery_minutes"), "number", { min: "1" })),
           field("Opens", input(d.from, set("from"), "time")),
           field("Closes", input(d.to, set("to"), "time"), "00:00 to 00:00 is open all day")),
        field("Delivery areas", input(d.delivery_areas, set("delivery_areas")), "Separated by commas"),
        field("Payment", input(d.payment, set("payment")), "What customers are told about paying"),
        admin ? el("div", { class: "row" },
          field("Currency", input(state.currency, (v) => { state.currency = v; })),
          field("Time zone", input(state.timezone, (v) => { state.timezone = v; })),
          ...Object.keys(state.limits).map((k) => field(k.replaceAll("_", " "), input(String(state.limits[k]), (v) => { state.limits[k] = v; }, "number")))) : null);
    }

    function itemRow(section, item) {
      const set = (k) => (v) => { item[k] = v; };
      const idInput = input(item.id, (v) => { item.id = v; }, "text", { placeholder: slug(item.name) });
      const idHint = item.saved ? "The website's cart knows the item by this id: change it only with the website." : "Made from the name when left empty.";
      const priceCell = el("td");
      function drawPrice() {
        clear(priceCell);
        priceCell.append(item.bySize ? input(item.sizes, set("sizes"), "text", { placeholder: "small=700, large=1200" })
                                     : input(item.price, set("price"), "number", { min: "0" }));
        priceCell.append(el("label", {}, el("input", { type: "checkbox", checked: item.bySize, on: { change: (e) => { item.bySize = e.target.checked; drawPrice(); } } }),
                            document.createTextNode(" by size")));
      }
      drawPrice();
      return el("tr", {},
        el("td", {}, input(item.name, set("name"))),
        el("td", {}, idInput, el("small", { class: "hint", text: idHint })),
        el("td", {}, input(item.also, set("also"))),
        el("td", {}, input(item.description, set("description"))),
        priceCell,
        el("td", {}, el("input", { type: "checkbox", checked: item.toppings, on: { change: (e) => { item.toppings = e.target.checked; } } })),
        el("td", {}, el("button", { type: "button", text: "Remove", on: { click: () => { section.items.splice(section.items.indexOf(item), 1); drawMenu(); } } })));
    }

    function drawMenu() {
      clear(menu);
      state.sections.forEach((section, n) => {
        const rows = el("tbody");
        section.items.forEach((item) => rows.append(itemRow(section, item)));
        menu.append(el("section", { class: "card" },
          field("Section", input(section.name, (v) => { section.name = v; })),
          el("table", {}, el("thead", {}, el("tr", {}, ...["Item", "Id", "Other words", "Description", "Price", "Toppings", ""].map((t) => el("th", { text: t })))), rows),
          el("div", { class: "actions" },
             el("button", { type: "button", text: "Add an item", on: { click: () => { section.items.push(newItem()); drawMenu(); } } }),
             el("button", { type: "button", text: "Remove this section", on: { click: () => { state.sections.splice(n, 1); drawMenu(); } } }))));
      });
      menu.append(el("div", { class: "actions" }, el("button", { type: "button", text: "Add a section", on: { click: () => {
        state.sections.push({ name: "", items: [newItem()] }); drawMenu(); } } })));
      const toppingRows = el("tbody");
      state.toppings.forEach((t) => toppingRows.append(el("tr", {},
        el("td", {}, input(t.name, (v) => { t.name = v; })),
        el("td", {}, input(t.id, (v) => { t.id = v; }, "text", { placeholder: slug(t.name) })),
        el("td", {}, input(t.also, (v) => { t.also = v; })),
        el("td", {}, input(t.price, (v) => { t.price = v; }, "number", { min: "0" })),
        el("td", {}, el("button", { type: "button", text: "Remove", on: { click: () => { state.toppings.splice(state.toppings.indexOf(t), 1); drawMenu(); } } })))));
      menu.append(el("section", { class: "card" }, el("h2", { text: "Toppings" }),
        el("p", { class: "hint", text: "Extras for items marked Toppings, one price each." }),
        el("table", {}, el("thead", {}, el("tr", {}, ...["Topping", "Id", "Other words", "Price", ""].map((t) => el("th", { text: t })))), toppingRows),
        el("div", { class: "actions" }, el("button", { type: "button", text: "Add a topping", on: { click: () => { state.toppings.push(newTopping()); drawMenu(); } } }))));
    }

    async function save() {
      let edit;
      try { edit = toEdit(state, admin); } catch (e) { say(status, e.message, false); return; }
      const r = await api("POST", `/api/admin/shops/${encodeURIComponent(shopId)}`, { edit, version });
      if (r.ok) { version = r.data.version; showShop(shopId, "Saved. The next call uses it."); }
      else say(status, (r.data && r.data.message) || "Not saved.", false);
    }

    app.append(el("div", { class: "actions" }, el("button", { type: "button", text: "Back to the shops", on: { click: showShops } }),
                  el("a", { href: `/shop/${encodeURIComponent(shopId)}`, target: "_blank", rel: "noopener", text: "Open its test page" })));
    app.append(el("h2", { text: `${view.details.name || shopId} (${shopId})` }));
    if (!editable) app.append(el("p", { class: "hint", text: "A sample shop: shown here, changed only in the repository." }));
    app.append(details());
    app.append(menu);
    drawMenu();
    if (editable) app.append(el("div", { class: "actions" }, el("button", { type: "button", class: "primary", text: "Save", on: { click: save } })), status);
    if (note) say(status, note, true); // after a save the page is drawn again: the message stays (the review)
    if (editable) app.append(await historyCard(shopId, () => version, status));
    if (editable && admin) app.append(await ownersCard(shopId));
    if (editable || admin) app.append(sitesCard(shopId, view.sites || [], admin && editable, editable));
  }

  function sitesCard(shopId, sites, admin, editable) {
    const card = el("section", { class: "card" }, el("h2", { text: "Websites that may use the widget" }),
      el("p", { class: "hint", text: "The shop's own website can start calls with the talk-to-order widget only if it is "
        + "here: the address as the browser shows it, like https://shop.example.com (http only for localhost)." }));
    if (!admin) {
      card.append(sites.length ? el("ul", {}, ...sites.map((site) => el("li", { text: site })))
        : el("p", { text: "None yet: the widget works only on our own pages." }),
      el("p", { class: "hint", text: editable ? "Only the admin changes this list; ask them to add your website."
        : "A sample shop: its list is changed only in the repository (sites.yaml in its folder)." }));
      return card;
    }
    const status = message();
    const box = el("textarea", { rows: "4", "aria-label": "One website per line" });
    box.value = sites.join("\n");
    card.append(field("One website per line", box), el("div", { class: "actions" }, el("button", { type: "button", text: "Save the websites", on: { click: async () => {
      const r = await api("POST", `/api/admin/shops/${encodeURIComponent(shopId)}/sites`, { sites: sitesFromText(box.value) });
      if (r.ok) { box.value = r.data.sites.join("\n"); say(status, "Saved. The next call uses it.", true); }
      else say(status, (r.data && r.data.message) || "Not saved.", false);
    } } })), status);
    return card;
  }

  async function historyCard(shopId, version, status) {
    const card = el("section", { class: "card" }, el("h2", { text: "Earlier versions" }));
    const r = await api("GET", `/api/admin/shops/${encodeURIComponent(shopId)}/history`);
    if (!r.ok || !r.data.length) { card.append(el("p", { class: "hint", text: "None yet: the last 10 are kept." })); return card; }
    const list = el("ul");
    for (const old of r.data) {
      list.append(el("li", {}, document.createTextNode(`${old.saved_at} `), el("button", { type: "button", text: "Bring back", on: { click: async () => {
        const back = await api("POST", `/api/admin/shops/${encodeURIComponent(shopId)}/restore`, { name: old.name, version: version() });
        if (back.ok) showShop(shopId, "Brought back."); else say(status, (back.data && back.data.message) || "Not brought back.", false);
      } } })));
    }
    card.append(list);
    return card;
  }

  async function ownersCard(shopId) {
    const card = el("section", { class: "card" }, el("h2", { text: "Owners' sign-ins" }));
    const status = message();
    const r = await api("GET", `/api/admin/shops/${encodeURIComponent(shopId)}/owners`);
    const list = el("ul");
    for (const user of (r.ok ? r.data : [])) {
      list.append(el("li", {}, document.createTextNode(`${user} `), el("button", { type: "button", text: "Remove", on: { click: async () => {
        const gone = await api("DELETE", `/api/admin/shops/${encodeURIComponent(shopId)}/owners/${encodeURIComponent(user)}`);
        if (gone.ok) showShop(shopId); else say(status, (gone.data && gone.data.message) || "Not removed.", false);
      } } })));
    }
    let user = "";
    card.append(list, el("form", { on: { submit: async (e) => {
      e.preventDefault();
      const made = await api("POST", `/api/admin/shops/${encodeURIComponent(shopId)}/owners`, { user });
      if (!made.ok) { say(status, (made.data && made.data.message) || "Not added.", false); return; }
      clear(status);
      status.className = "message ok";
      status.append(document.createTextNode(`${made.data.user} can sign in once with `), el("span", { class: "secret", text: made.data.password }),
                    document.createTextNode(" — give it to them now: it is not shown again."));
    } } }, field("New owner's user name", input("", (v) => { user = v; })), el("div", { class: "actions" }, el("button", { type: "submit", text: "Add" }))), status);
    return card;
  }

  // start
  (async function start() {
    const r = await api("GET", "/api/admin/me");
    if (r.status === 503) { clear(app); app.append(el("p", { class: "card", text: "The admin panel is not set up on this server." })); return; }
    if (r.ok) { me = r.data; showWho(); showShops(); } else showSignIn();
  })();
})();
