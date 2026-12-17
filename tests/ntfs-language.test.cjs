// Run with node --test and jsdom 26.x. Every HTTP response is local test data.
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const assert = require("node:assert/strict");
const { JSDOM } = require("jsdom");
const read = file => readFileSync(path.join(__dirname, "../ntfs_auto_repair/web", file), "utf8");
const packs = Object.fromEntries(["en", "cs"].map(lang => [lang, JSON.parse(read("shared/locales/" + lang + ".json"))]));
const tick = () => new Promise(resolve => setImmediate(resolve));

test("disk status dictionaries cover the same actions, errors and results", () => {
  assert.deepEqual(Object.keys(packs.cs).sort(), Object.keys(packs.en).sort());
  for (const key of ["check_error","repair_error","error"]) {
    assert.ok(packs.cs[key] && packs.en[key]);
    assert.notEqual(packs.cs[key], packs.en[key]);
  }
});

test("automatic and saved locales survive reload without changing a volume label or issuing a repair", async t => {
  const calls = [];
  const label = "My disk · Záloha <test>";
  const state = {
    settings: { language: "auto", auto: false }, disks: [],
    events: [{ts: 1500000000, action: "check", label, result: "check_error"}]
  };
  async function open(locale) {
    const dom = new JSDOM(read("index.html"), {url:"https://example.org/panel/", runScripts:"outside-only"});
    t.after(() => dom.window.close());
    const w=dom.window;
    Object.defineProperty(w.navigator,"language",{value:locale});
    w.fetch = async (target, options={}) => {
      const language = target.match(/locales\/(cs|en)\.json$/)?.[1];
      let data;
      if (language) data=packs[language];
      else if (target==="api/state") data=state;
      else {
        calls.push(target);
        if (target!=="api/settings") throw Error("Unexpected request");
        state.settings=JSON.parse(options.body);
        data={};
      }
      return {ok:true, json:async()=>structuredClone(data)};
    };
    w.eval(read("app.js"));
    await tick();
    return w.document;
  }
  function check(doc,lang) {
    assert.equal(doc.documentElement.lang,lang);
    assert.ok(doc.body.textContent.includes(packs[lang].check_error));
    assert.ok(doc.body.textContent.includes(label));
    assert.equal(doc.querySelector("test"),null);
  }
  check(await open("en-US"),"en");
  let doc=await open("cs-CZ");
  check(doc,"cs");
  for(const lang of ["en","cs","auto"]) {
    doc.querySelectorAll("nav button")[3].click();
    const select=doc.querySelector("#view select");
    select.value=lang;
    select.dispatchEvent(new doc.defaultView.Event("change"));
    doc.querySelector("#view button.primary").click();
    await tick();
    assert.equal(state.settings.language,lang);
    doc=await open(lang==="en"?"cs-CZ":"en-US");
    check(doc,lang==="cs"?"cs":"en");
  }
  assert.deepEqual(calls,["api/settings","api/settings","api/settings"]);
});
