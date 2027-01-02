// The widget (widget.js), run by node with a stand-in page and a stand-in LiveKit client: which call it asks for,
// what it says, and which cart requests it answers, for a shop (TalkToOrder.start) and a front desk
// (FrontDesk.start, spec 026 FR-005). Run by tests/test_widget_js.py (node --experimental-vm-modules).
import fs from "node:fs";
import vm from "node:vm";
const [widgetJs] = process.argv.slice(2);
const source = fs.readFileSync(widgetJs, "utf8");
const results = [];
const check = (name, ok) => { results.push(ok); console.log((ok ? "ok   " : "FAIL ") + name); };

function page() {
  const made = [];
  function element(tag) {
    const node = { tag, className: "", hidden: false, children: [], dataset: {}, attributes: {}, _text: "", handlers: {},
      get textContent() { return this._text; }, set textContent(v) { this._text = String(v); this.children = []; },
      append(...c) { this.children.push(...c); }, setAttribute(k, v) { this.attributes[k] = v; },
      addEventListener(name, f) { this.handlers[name] = f; }, querySelector() { return null; }, play: async () => {} };
    made.push(node);
    return node;
  }
  const seen = { bodies: [], rpc: [], connected: [], mic: [] };
  class Room {
    constructor() { this.localParticipant = { identity: "me", setMicrophoneEnabled: async (on) => { seen.mic.push(on); } }; }
    registerRpcMethod(name) { seen.rpc.push(name); }
    registerTextStreamHandler() {}
    on() {}
    async connect(url, token) { seen.connected.push([url, token]); }
    async disconnect() {}
  }
  const ctx = {
    console, setTimeout, clearTimeout, JSON, URL, Array, Error,
    CSS: { escape: (s) => s },
    navigator: { mediaDevices: { getUserMedia: async () => ({}) } },
    location: { origin: "https://clinic.example.com" },
    document: { currentScript: { src: "https://our.server.pk/shop-files/widget.js" }, createElement: element,
                head: element("head"), body: element("body") },
    fetch: async (url, init) => { seen.bodies.push([url, JSON.parse(init.body)]); return { ok: true, json: async () => ({ url: "wss://lk", token: "t" }) }; },
  };
  ctx.window = ctx;
  vm.createContext(ctx);
  const script = new vm.Script(source, { importModuleDynamically: async () => {
    const module = new vm.SyntheticModule(["Room", "RoomEvent"], function () {
      this.setExport("Room", Room);
      this.setExport("RoomEvent", { TrackSubscribed: "t", Disconnected: "d" });
    }, { context: ctx });
    await module.link(() => {});
    await module.evaluate();
    return module;
  } });
  script.runInContext(ctx);
  const buttons = () => made.filter((n) => n.tag === "button" && /tto-button/.test(n.className));
  return { ctx, seen, buttons, roots: () => ctx.document.body.children.length };
}

async function press(p) {
  await p.buttons()[0].handlers.click();
  await new Promise((r) => setTimeout(r, 20));
}

// a front desk
const desk = page();
desk.ctx.FrontDesk.start({ business: "pearl_dental" });
check("a front desk's button says Talk to reception", desk.buttons()[0].textContent === "Talk to reception");
await press(desk);
check("it asks our server for a front-desk call for its business", JSON.stringify(desk.seen.bodies) ===
      JSON.stringify([["https://our.server.pk/api/livekit/join", { job_id: "front_desk", choice_id: "pearl_dental" }]]));
check("it answers no cart requests", desk.seen.rpc.length === 0);
check("it joins the call with the pass and opens the microphone", desk.seen.connected.length === 1 && desk.seen.mic[0] === true);
desk.ctx.TalkToOrder.start({ shop: "demo_pizza", onOrder: async () => ({ status: "added" }) });
check("a second start on the page is ignored", desk.roots() === 1);
check("a front desk needs its business", (() => { try { page().ctx.FrontDesk.start({}); return false; } catch (e) { return /business/.test(e.message); } })());

// a shop, as before
const shop = page();
shop.ctx.TalkToOrder.start({ shop: "demo_pizza", onOrder: async () => ({ status: "added" }) });
check("a shop's button says Talk to order", shop.buttons()[0].textContent === "Talk to order");
await press(shop);
check("it asks for a talk-to-order call for its shop", shop.seen.bodies[0][1].job_id === "talk_to_order"
      && shop.seen.bodies[0][1].choice_id === "demo_pizza");
check("it answers the cart's two requests", JSON.stringify(shop.seen.rpc) === JSON.stringify(["order-agent.add_to_cart", "order-agent.cart_items"]));
check("a shop needs its shop and onOrder", (() => { try { page().ctx.TalkToOrder.start({ shop: "x" }); return false; } catch (e) { return /onOrder/.test(e.message); } })());

process.exit(results.every(Boolean) ? 0 : 1);
