// The admin page's own logic (admin.js), run by node without a page: ids from names, sizes, the form to an Edit
// (spec 021, data-model.md Edit and Item.id). Run by tests/test_admin_page_js.py.
import fs from "node:fs";
import vm from "node:vm";
const [adminJs] = process.argv.slice(2);
const ctx = { console };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(adminJs, "utf8"), ctx);
const core = ctx.AdminCore;
const results = [];
const check = (name, ok) => { results.push(ok); console.log((ok ? "ok   " : "FAIL ") + name); };
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

check("an id from a name", core.slug("Green Tea") === "green-tea" && core.slug("  Chai (Large) ") === "chai-large"
      && core.slug("!!!") === "item");
check("sizes read", same(core.parseSizes("small=700, medium = 1200,large=1700"), { small: 700, medium: 1200, large: 1700 }));
check("sizes with a bad price refused", (() => { try { core.parseSizes("small=abc"); return false; } catch (e) { return /small/.test(e.message); } })());
check("sizes written back", core.formatSizes({ small: 700, large: 1700 }) === "small=700, large=1700");
check("other words", same(core.parseWords(" coke, cola ,, pepsi "), ["coke", "cola", "pepsi"]));

const view = {
  details: { name: "Corner Cafe", fees: { delivery: 100, tax: "included" }, minimum_order: 500, delivery_minutes: 40,
             delivery_areas: ["Old Town"], opening_hours: { from: "10:00", to: "22:00" }, payment: "Cash" },
  sections: [{ name: "Drinks", items: [{ id: "green-tea", name: "Green Tea", price: 150, also: ["tea"] },
                                       { id: "lassi", name: "Lassi", sizes: { small: 200, large: 320 } }] }],
  toppings: [{ id: "honey", name: "Honey", price: 50 }],
  currency: "PKR", timezone: "Asia/Karachi", limits: { max_quantity_per_item: 20 },
};
const state = core.stateFromView(view);
check("a saved item keeps its id and is marked saved", state.sections[0].items[0].id === "green-tea" && state.sections[0].items[0].saved);
state.sections[0].items[0].name = "Jasmine Tea";
state.sections[0].items[0].price = "180";
state.sections[0].items.push(core.newItem());
Object.assign(state.sections[0].items[2], { name: "Chai", price: "120" });
const edit = core.toEdit(state, false);
check("an edit keeps the old id, leaves a new one to the server", edit.sections[0].items[0].id === "green-tea"
      && !("id" in edit.sections[0].items[2]) && edit.sections[0].items[0].price === 180);
check("prices by size go as sizes, not a price", same(edit.sections[0].items[1].sizes, { small: 200, large: 320 })
      && !("price" in edit.sections[0].items[1]));
check("the owner's edit holds no admin-only part", !("currency" in edit) && !("timezone" in edit) && !("limits" in edit));
const adminEdit = core.toEdit(state, true);
check("the admin's edit holds the currency, time zone and limits", adminEdit.currency === "PKR" && adminEdit.limits.max_quantity_per_item === 20);
check("details and areas", edit.details.delivery_areas[0] === "Old Town" && edit.details.opening_hours.from === "10:00"
      && edit.details.fees.tax === "included" && edit.details.minimum_order === 500);
state.details.tax = "16";
check("a tax amount goes as a number", core.toEdit(state, false).details.fees.tax === 16);
check("toppings", core.toEdit(state, false).toppings[0].id === "honey" && core.toEdit(state, false).toppings[0].price === 50);
const blank = core.newItem();
check("a blank price is left out, for the server to refuse with its reason", !("price" in core.itemToEdit(blank)));

// spec 024: a shop's websites, one per line
check("websites from the box", same(core.sitesFromText(" https://a.example.com \n\nhttp://localhost:8000\r\n"),
      ["https://a.example.com", "http://localhost:8000"]));
check("no websites is an empty list", same(core.sitesFromText("  \n "), []));

process.exit(results.every(Boolean) ? 0 : 1);
