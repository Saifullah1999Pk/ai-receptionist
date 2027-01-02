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

// spec 025: a front desk's editor
check("ranges read", same(core.parseRanges(" 10:00-14:00 ,16:00 - 20:00 "), ["10:00-14:00", "16:00-20:00"]));
check("no ranges is an empty list", same(core.parseRanges("  "), []));
check("a wrong range refused with what was typed", (() => { try { core.parseRanges("10-14"); return false; } catch (e) { return /10-14/.test(e.message); } })());
check("ranges written back", core.formatRanges(["10:00-14:00", "16:00-20:00"]) === "10:00-14:00, 16:00-20:00"
      && core.formatRanges("09:00-17:00") === "09:00-17:00" && core.formatRanges(undefined) === "");

const deskView = {
  job: "front_desk", currency: "PKR", timezone: "Asia/Karachi", limits: { max_call_minutes: 6, answer_seconds: 10 },
  details: { name: "Pearl Dental", address: "12 Mall Road", phone: "042 111 000 222", provider_word: "dentist",
             hours: { mon: "09:00-17:00" } },
  providers: [{ id: "dr-hina-aslam", name: "Dr Hina Aslam", also: ["dr hina"], role: "dentist", fee: 3000,
                hours: { mon: ["10:00-13:00", "14:00-16:00"] } }],
  services: [{ id: "check-up", name: "Check-up", minutes: 30, providers: ["dr-hina-aslam"] },
             { id: "scaling", name: "Scaling", minutes: 45, providers: ["dr-hina-aslam"], fee: 5000 }],
  booking: { notice_minutes: 60, days_ahead: 14 },
  emergency: { number: "1122", words: ["chest pain", "bleeding heavily"] },
};
const desk = core.deskStateFromView(deskView);
check("the desk's state: every day has a box", Object.keys(desk.details.hours).length === 7 && desk.details.hours.mon === "09:00-17:00"
      && desk.details.hours.sun === "" && desk.providers[0].hours.mon === "10:00-13:00, 14:00-16:00");
check("saved providers and services keep their ids", desk.providers[0].id === "dr-hina-aslam" && desk.providers[0].saved
      && desk.services[1].fee === "5000" && desk.services[0].fee === "" && desk.details.staff_whatsapp === "");
const ownerEdit = core.deskToEdit(desk, false);
check("the owner's edit holds no admin-only part", !("emergency" in ownerEdit) && !("currency" in ownerEdit)
      && !("timezone" in ownerEdit) && !("limits" in ownerEdit));
check("hours go only for open days, a provider's as a list", same(ownerEdit.details.hours, { mon: "09:00-17:00" })
      && same(ownerEdit.providers[0].hours, { mon: ["10:00-13:00", "14:00-16:00"] }));
check("an empty fee is no fee; numbers go as numbers", !("fee" in ownerEdit.services[0]) && ownerEdit.services[1].fee === 5000
      && ownerEdit.providers[0].fee === 3000 && ownerEdit.services[0].minutes === 30 && ownerEdit.booking.days_ahead === 14);
check("an empty staff number goes empty", ownerEdit.details.staff_whatsapp === "");

desk.providers[0].name = "Dr Hina Aslam Khan";  // renamed: keeps its id
const added = core.newProvider(desk);
Object.assign(added, { name: "Dr Hina Aslam", role: "dentist", fee: "2500" });
added.hours.tue = "10:00-12:00";
desk.providers.push(added);
const service = core.newService();
Object.assign(service, { name: "Whitening", minutes: "60", providers: [added.key] });
desk.services.push(service);
const edit2 = core.deskToEdit(desk, false);
check("a new provider gets an id from its name, unused in the business", edit2.providers[0].id === "dr-hina-aslam"
      && edit2.providers[1].id === "dr-hina-aslam-2");
check("a service ticked for a new provider names that id", same(edit2.services[2].providers, ["dr-hina-aslam-2"])
      && !("id" in edit2.services[2]));
desk.details.hours.tue = "09:00-12:00, 13:00-17:00";
check("the desk has one range a day", (() => { try { core.deskToEdit(desk, false); return false; } catch (e) { return /one/.test(e.message); } })());
desk.details.hours.tue = "";
const adminDesk = core.deskToEdit(desk, true);
check("the admin's edit holds the emergency line, currency, time zone and limits", adminDesk.emergency.number === "1122"
      && same(adminDesk.emergency.words, ["chest pain", "bleeding heavily"]) && adminDesk.currency === "PKR"
      && adminDesk.limits.answer_seconds === 10);
desk.providers[0].fee = "abc";
check("a wrong fee refused with whose it is", (() => { try { core.deskToEdit(desk, false); return false; } catch (e) { return /Dr Hina Aslam Khan/.test(e.message); } })());

process.exit(results.every(Boolean) ? 0 : 1);
