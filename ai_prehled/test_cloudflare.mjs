import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import test from "node:test";
import vm from "node:vm";

function dashboard(language) {
  const elements = new Map();
  function element() {
    return {
      style: {}, children: [], textContent: "",
      append(...nodes) { this.children.push(...nodes); },
      replaceChildren(...nodes) { this.children = nodes; }
    };
  }
  const document = {
    documentElement: {}, createElement: element, querySelectorAll: () => [], addEventListener() {},
    getElementById(id) {
      if (!elements.has(id)) elements.set(id, element());
      return elements.get(id);
    }
  };
  const context = vm.createContext({document, navigator: {language}, Option: class {},
    window: {addEventListener() {}}, setInterval() {}, fetch: () => new Promise(() => {}), URLSearchParams});
  for (const file of ["language.js", "model-quotas.js", "dashboard.js"]) {
    vm.runInContext(readFileSync(new URL(file, import.meta.url), "utf8"), context);
  }
  return context;
}

function texts(node) { return [node.textContent, ...node.children.flatMap(texts)]; }

test("daily UTC reset is displayed in Prague across both clock changes", () => {
  const app = dashboard("en");
  for (const [now, expected] of [
    ["2026-03-28T23:59:59Z", "29/03/2026, 01:00"],
    ["2026-03-29T00:00:00Z", "30/03/2026, 02:00"],
    ["2026-10-24T23:59:59Z", "25/10/2026, 02:00"],
    ["2026-10-25T00:00:00Z", "26/10/2026, 01:00"]
  ]) {
    assert.ok(texts(app.workersAllocation([], new Date(now))).includes("Next daily reset "+expected+" · Europe/Prague"));
  }
});

test("reported Neurons and reset take precedence over the published fallback", () => {
  const app = dashboard("en"), now = new Date("2026-12-01T04:30:00Z");
  const render = quotas => texts(app.workersAllocation(quotas, now)).join("\n");
  assert.match(render([]), /10,000 Neurons per day \(Free and Paid plans\)/);
  assert.match(render([]), /Cloudflare has not reported Neuron usage/);
  const reported = render([{kind: "daily_neurons", pct: 0, reset: "2026-12-02T00:01:00Z"}]);
  assert.doesNotMatch(reported, /not reported|Next daily reset/);
  const tokens = render([{kind: "tokens/model-with-neuron", pct: 50, reset: Date.parse("2026-12-02T00:00:00Z")/1000}]);
  assert.match(tokens, /Cloudflare has not reported Neuron usage/);
  assert.doesNotMatch(tokens, /Next daily reset/);
  const minute = render([{kind: "neurons_per_minute", pct: 10, reset: "2026-12-01T04:31:00Z"}]);
  assert.match(minute, /Cloudflare has not reported Neuron usage/);
  assert.match(minute, /Next daily reset/);
  assert.match(render([{kind: "daily_neurons", reset: "2026-11-30T00:00:00Z"}]), /Next daily reset/);
});

test("Cloudflare account links and Czech copy appear on the account card", () => {
  const app = dashboard("cs");
  app.accounts({accounts:[{id:"example", provider:"cloudflare-ai", name:"Example", active:true, quota:[], usage:{input:400}}]});
  const [card] = app.document.getElementById("accounts").children;
  const text = texts(card).join("\n");
  assert.match(text, /10\s000 Neurons denně \(tarify Free i Paid\)/);
  assert.match(text, /Cloudflare neposkytl údaj o čerpání v jednotkách Neurons/);
  assert.doesNotMatch(text, /Využití limitu a obnova nejsou k dispozici/);
  const urls = card.children.flatMap(node => [node, ...node.children]).map(node => node.href);
  assert.ok(urls.includes("https://developers.cloudflare.com/workers-ai/platform/pricing/"));
  assert.ok(urls.includes("https://dash.cloudflare.com/?to=/:account/ai/workers-ai"));
});
