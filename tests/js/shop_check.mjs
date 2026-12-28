// The demo shop page's cart code (shop.js), run by node with a stand-in page: orders through onOrder, with and
// without toppings (spec 015 FR-005, FR-006, FR-019). Run by tests/test_shop_page_js.py.
import fs from "node:fs";
import vm from "node:vm";
const [shopJs, shopJson] = process.argv.slice(2);
const nodes = {};
function node(id) {
  return nodes[id] ??= { id, _text: "", hidden: false, children: [], className: "",
    get textContent() { return this._text; }, set textContent(v) { this._text = v; this.children = []; },
    append(...c) { this.children.push(...c); }, set type(v) {},
    handlers: {}, addEventListener(name, f) { this.handlers[name] = f; }, click() { this.handlers.click?.(); } };
}
const storage = {};
let onOrder, cartItems;
const ctx = {
  location: { pathname: "/shop/demo_pizza" },
  localStorage: { getItem: (k) => storage[k] ?? null, setItem: (k, v) => { storage[k] = v; } },
  document: { getElementById: node, createElement: (tag) => Object.assign(node("x" + Math.random()), { tag }), title: "" },
  fetch: async () => ({ ok: true, json: async () => JSON.parse(fs.readFileSync(shopJson, "utf8")) }),
  window: { TalkToOrder: { start: (o) => { onOrder = o.onOrder; cartItems = o.cartItems; } } },
  console,
};
ctx.window.document = ctx.document;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(shopJs, "utf8"), ctx);
await new Promise((r) => setTimeout(r, 50));
const results = [];
const check = (name, ok) => { results.push(ok); console.log((ok ? "ok   " : "FAIL ") + name); };
// Changed (reason): since FR-020 (2026-12-27) each row also has a Remove button; a row's text is its spans.
const rows = () => node("cart-lines").children.map((r) => r.children.filter((c) => c.tag === "span").map((c) => c.textContent).join(" | "));
let a = await onOrder({ order_id: "o1", items: [
  { id: "margherita", size: "large", quantity: 2, toppings: ["extra-cheese", "olives"] },
  { id: "margherita", size: "large", quantity: 1, toppings: [] },
  { id: "cola-500ml", size: null, quantity: 1 }] });
check("an order with toppings is added", a.status === "added");
check("lines and prices", JSON.stringify(rows()) === JSON.stringify([
  "2 × large Margherita with Extra Cheese, Olives | 4,100 PKR", "1 × large Margherita | 1,700 PKR", "1 × Cola | 150 PKR"]));
check("total", node("cart-total").textContent === "Total: 5,950 PKR");
a = await onOrder({ order_id: "o2", items: [{ id: "margherita", size: "large", quantity: 1, toppings: ["olives", "extra-cheese"] }] });
check("same toppings in another order join the line", a.status === "added" && rows()[0] === "3 × large Margherita with Extra Cheese, Olives | 6,150 PKR");
a = await onOrder({ order_id: "o3", items: [{ id: "margherita", size: "large", quantity: 1, toppings: ["pineapple"] }] });
check("an unknown topping is refused", a.status === "failed" && /Topping/.test(a.reason));
a = await onOrder({ order_id: "o4", items: [{ id: "fries", size: null, quantity: 1, toppings: ["extra-cheese"] }] });
check("a topping on a side is refused", a.status === "failed");
a = await onOrder({ order_id: "o5", items: [{ id: "fries", size: null, quantity: 1, toppings: "extra-cheese" }] });
check("toppings that are not a list are refused", a.status === "failed");
a = await onOrder({ order_id: "o1", items: [{ id: "fries", size: null, quantity: 1 }] });
check("a repeated order id adds nothing", a.status === "added" && rows().length === 3);

// FR-021: what the cart holds, for the agent's read-back, in the order's item format
check("cartItems gives the cart in the order's item format", JSON.stringify(cartItems()) === JSON.stringify([
  { id: "margherita", size: "large", quantity: 3, toppings: ["extra-cheese", "olives"] },
  { id: "margherita", size: "large", quantity: 1, toppings: [] },
  { id: "cola-500ml", size: null, quantity: 1, toppings: [] }]));
// FR-020: Remove on a line, and Empty the cart in plain sight
const removeOf = (i) => node("cart-lines").children[i].children.find((c) => c.tag === "button");
check("each line has a Remove button", node("cart-lines").children.every((r) => r.children.some((c) => c.tag === "button" && c.textContent === "Remove")));
removeOf(1).click();
check("Remove takes that line out", JSON.stringify(rows()) === JSON.stringify([
  "3 × large Margherita with Extra Cheese, Olives | 6,150 PKR", "1 × Cola | 150 PKR"]) && node("cart-total").textContent === "Total: 6,300 PKR");
check("a removed line stays out after a reload", JSON.parse(storage["shop-cart:demo_pizza"]).lines.length === 2);
node("empty-cart").click();
check("Empty the cart empties it", rows().length === 0 && cartItems().length === 0 && !node("cart-empty").hidden);
a = await onOrder({ order_id: "o1", items: [{ id: "fries", size: null, quantity: 1 }] });
check("after emptying, an order id already used still adds nothing", rows().length === 0);
process.exit(results.every(Boolean) ? 0 : 1);
