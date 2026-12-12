"use strict";
const view = document.querySelector("#view");
const notice = document.querySelector("#notice");
const nav = document.querySelector("nav");
const tabs = ["overview", "disks", "actions", "settings"];
let state, language, texts, packs, draft, draftOptions, message, working = false, recovering = false;
let tab = tabs.includes(location.hash.slice(1)) ? location.hash.slice(1) : "overview";
const tr = key => texts?.[key] ?? key;
const keyOf = disk => JSON.stringify([disk.device, disk.uuid]);
function el(tag, value, cls) {
  const node = document.createElement(tag);
  if (value !== undefined) node.textContent = value;
  if (cls) node.className = cls;
  return node;
}
function box(cls, ...children) {
  const node = el("div", undefined, cls);
  node.append(...children);
  return node;
}
function button(key, action, cls) {
  const node = el("button", tr(key), cls);
  node.type = "button";
  node.onclick = action;
  return node;
}
function status(key) {
  message = key;
  notice.hidden = !key;
  notice.textContent = key ? tr(key) : "";
}
function choose(next) {
  tab = next;
  history.replaceState(null, "", "#" + next);
  draft = null;
  draftOptions = null;
  status(null);
  draw();
}
function size(bytes) {
  return new Intl.NumberFormat(language, {maximumFractionDigits: 2}).format(bytes / 1e9) + " GB";
}
function historyTable(events) {
  if (!events.length) return el("p", tr("empty"), "empty");
  const table = el("table", undefined, "history"), head = table.createTHead().insertRow(), body = table.createTBody();
  for (const key of ["time", "volume", "action", "result"]) head.append(el("th", tr(key)));
  for (const evt of events) {
    const row = body.insertRow(), date = new Date(evt.ts * 1000), stamp = el("time",
      date.toLocaleString(language, {month:"short", day:"numeric", hour:"2-digit", minute:"2-digit"}));
    stamp.dateTime = date.toISOString();
    row.insertCell().append(stamp);
    row.insertCell().textContent = evt.label;
    row.insertCell().textContent = tr("mode_" + evt.action);
    row.insertCell().textContent = tr(evt.result);
  }
  return box("scroll", table);
}
function overview() {
  const selected = state.disks.filter(d => d.selected), events = state.events;
  const hero = box("block hero", el("h2", tr(state.settings.auto ? "autoOn" : "autoOff")), el("p", tr("intro"), "muted"));
  const metric = (key, value) => box("metric", el("small", tr(key)), el("strong", value));
  const stats = box("metrics", metric("managed", selected.length), metric("online", state.disks.filter(d => d.online).length),
    metric("last", tr(events[0]?.result || "never")));
  const list = box("block", box("top", el("h3", tr("managed")), button("manage", () => choose("disks"))));
  if (!selected.length) list.append(el("p", tr("none"), "empty"));
  for (const d of selected) list.append(box("row", box("grow", el("b", d.label || d.uuid), el("small", d.uuid)),
    el("span", tr(d.online ? "linked" : "offline"), "tag")));
  return [hero, stats, list, box("block", box("top", el("h3", tr("recent")), button("all", () => choose("actions"))), historyTable(events.slice(0, 5)))];
}
function diskPage() {
  if (!draft) draft = new Set(state.disks.filter(x => x.selected).map(keyOf));
  const list = box("block", el("p", tr("diskHelp"), "note"));
  if (!state.disks.length) list.append(el("p", tr("noUsb"), "empty"));
  const save = button("saveDisks", () => transact("selection", Array.from(draft, k => JSON.parse(k))), "primary");
  const changed = () => state.disks.some(d => draft.has(keyOf(d)) !== d.selected);
  for (const d of state.disks) {
    const row = el("label", undefined, "row"), check = el("input");
    check.type = "checkbox"; check.checked = draft.has(keyOf(d));
    check.onchange = () => {
      if (check.checked) draft.add(keyOf(d)); else draft.delete(keyOf(d));
      save.disabled = !changed() || working;
    };
    row.append(check, box("grow", el("b", d.label || d.uuid), el("small", [d.model, d.uuid].filter(Boolean).join(" · "))),
      el("span", d.online ? size(d.size) : tr("offline"), "tag"));
    list.append(row);
  }
  save.disabled = !changed() || working;
  list.append(el("p", tr("changed"), "note"), save);
  return [el("h2", tr("disks")), list];
}
function manual() {
  const rows = state.disks.filter(d => d.selected && d.online);
  const panel = box("block", el("h3", tr("manual")), el("p", tr("manualHelp"), "note"));
  if (!rows.length) panel.append(el("p", tr("noVolume"), "empty"), button("manage", () => choose("disks")));
  else {
    const select = el("select"); select.setAttribute("aria-label", tr("select"));
    for (const d of rows) {
      const o = el("option", (d.label || d.uuid) + " · " + d.uuid);
      o.value = keyOf(d); select.append(o);
    }
    const run = name => {
      const [device, uuid] = JSON.parse(select.value);
      const submit = () => transact("action", {device, uuid, action:name});
      if (name === "check") {submit(); return;}
      const yes = button("repair", submit, "primary");
      panel.replaceChildren(el("h3", tr("confirm")), el("p", uuid, "note"),
        box("buttons", button("cancel", draw), yes));
      yes.focus();
    };
    panel.append(box("buttons", select, button("check", () => run("check")), button("repair", () => run("repair"), "primary")));
  }
  return [el("h2", tr("actions")), panel, box("block", box("top", el("h3", tr("history")), button("refresh", () => refresh(true))), historyTable(state.events))];
}
function preferences() {
  draftOptions ??= {...state.settings};
  const automatic = el("input"); automatic.type = "checkbox"; automatic.checked = draftOptions.auto;
  automatic.onchange = () => draftOptions.auto = automatic.checked;
  const autoLabel = el("label", undefined, "row"); autoLabel.append(automatic, el("b", tr("toggle")));
  const langLabel = el("label", undefined, "field"), select = el("select");
  for (const [value,name] of [["auto",tr("browser")],["en","English"],["cs","Čeština"]]) {
    const o = el("option", name); o.value = value; select.append(o);
  }
  select.value = draftOptions.language;
  select.onchange = () => draftOptions.language = select.value;
  langLabel.append(el("b", tr("language")), select);
  return [el("h2", tr("settings")), box("block", autoLabel, el("p", tr("autoHelp"), "note"), langLabel,
    button("saveSettings", () => transact("settings", draftOptions), "primary"))];
}
function draw() {
  language = state.settings.language === "auto" ? (navigator.language.startsWith("cs") ? "cs" : "en") : state.settings.language;
  texts = packs[language]; document.documentElement.lang = language;
  document.title = tr("brand"); document.querySelector("h1").textContent = tr("brand");
  nav.replaceChildren(...tabs.map(name => {
    const b = button(name, () => choose(name)); if (name === tab) b.setAttribute("aria-current","page"); return b;
  }));
  const pages = {overview, disks:diskPage, actions:manual, settings:preferences};
  view.replaceChildren(...pages[tab]());
  if (working) view.querySelectorAll("input,button,select").forEach(control => control.disabled = true);
  status(message);
}
async function refresh(force = false) {
  try {
    const res = await fetch("api/state", {cache:"no-store"});
    if (!res.ok) throw Error();
    const next = await res.json(), was = state;
    state = next;
    if (recovering && !next.restarting) {recovering = false; working = false; draft = null; status("saved"); force = true;}
    if (message === "connection") {status(null); force = true;}
    const inventoryChanged = was && JSON.stringify(was.disks) !== JSON.stringify(next.disks);
    if (inventoryChanged && draft) {
      const available = new Set(next.disks.map(keyOf));
      draft = new Set([...draft].filter(key => available.has(key)));
    }
    if (!was || force || (tab === "disks" && inventoryChanged) ||
        (tab === "overview" && JSON.stringify(was) !== JSON.stringify(next))) draw();
  } catch {
    status(recovering ? "restart" : "connection");
  }
}
async function transact(path, data) {
  if (working) return;
  working = true; status(path === "action" ? "running" : "saving"); draw();
  try {
    const res = await fetch("api/" + path, {method:"POST",
      headers:{"Content-Type":"application/json","X-NTFS-UI":"1"}, body:JSON.stringify(data)});
    if (!res.ok) {status(res.status === 409 ? "busy" : "error"); return;}
    const result = await res.json();
    if (result.restarting) {recovering = true; status("restart"); return;}
    draft = null; draftOptions = null; status(result.result || "saved");
  } catch { status("error"); }
  finally { if (!recovering) { working = false; await refresh(true); } }
}
async function init() {
  const langs = ["en","cs"];
  packs = Object.fromEntries(await Promise.all(langs.map(async k => [k, await (await fetch("asset/shared/locales/" + k + ".json")).json()])));
  texts = packs[navigator.language.startsWith("cs") ? "cs" : "en"];
  await refresh(true);
  setInterval(() => { if (!document.hidden && (!working || recovering)) refresh(); }, 4000);
}
init().catch(() => { notice.hidden = false; notice.textContent = "Unable to load the interface."; });
