// Runs a scenario-player page in a stub DOM. It clicks every tab and scrubs each
// view from start to end, so a script error in any view or at any time shows here.
// Usage: node check-harness.cjs <page.html>
const fs = require("fs");
const pagePath = process.argv[2];
if (!pagePath) { console.error("Usage: node check-harness.cjs <page.html>"); process.exit(2); }
const html = fs.readFileSync(pagePath, "utf8");
const m = /<script>([\s\S]*?)<\/script>/.exec(html);
if (!m) { console.error("No inline <script> block found"); process.exit(2); }

function E(tag) {
  return { tag, children: [], attrs: {}, style: {}, dataset: {}, classList: { toggle() {} }, textContent: "", listeners: {},
    setAttribute(k, v) { this.attrs[k] = v; }, appendChild(c) { this.children.push(c); return c; },
    addEventListener(k, f) { this.listeners[k] = f; }, get lastChild() { return this.children[this.children.length - 1]; },
    hidden: false, value: 0 };
}
const ids = {};
["tabs", "v-title", "v-text", "v-rules", "stages", "play", "restart", "scrub", "clock", "speed"].forEach((i) => (ids[i] = E("div")));
["1", "2", "4"].forEach((s) => { const b = E("button"); b.dataset.s = s; ids.speed.appendChild(b); });
global.document = { getElementById: (i) => ids[i] || E("div"), createElement: E, createElementNS: (n, t) => E(t), createTextNode: () => E("#text") };
global.window = { matchMedia: () => ({ matches: false }) };
global.location = { hash: "" };
global.history = { replaceState() {} };
global.performance = { now: () => 0 };
global.requestAnimationFrame = () => 0;

new Function(m[1])();
ids.tabs.children.forEach((b) => {
  b.listeners.click();
  for (let v = 0; v <= 1000; v += 25) ids.scrub.listeners.input({ target: { value: v } });
});
console.log("OK: " + ids.tabs.children.length + " views ran from t=0 to the end with no script error");
