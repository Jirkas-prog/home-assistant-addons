"use strict";

const $ = selector => document.querySelector(selector);
const view = $("#view"), notice = $("#notice"), dialog = $("#dialog"), find = $("#find");
const tabs = ["overview", "disks", "actions", "startup", "history", "help", "settings"];
const glyphs = {
  overview: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  disks: "M2 14l3-10h14l3 10v5a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2z M2 14h20 M6 17.5h.2 M10 17.5h.2",
  actions: "M21.5 6.5a6.3 6.3 0 0 1-8 7.7l-6.7 6.7a2.6 2.6 0 0 1-3.7-3.7l6.7-6.7a6.3 6.3 0 0 1 7.7-8L13.3 7l3.7 3.7z",
  history: "M3 12a9 9 0 1 1 2.6 6.4 M3 5.5V12h6.5 M12 7v5l3 2",
  startup: "M12 2v9 M6.2 5.1a9 9 0 1 0 11.6 0",
  add: "M12 5v14M5 12h14",
  settings: "M3 5h4m4 0h10M3 12h10m4 0h4M3 19h4m4 0h10M7 3h4v4H7zM13 10h4v4h-4zM7 17h4v4H7z",
  help: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0 M9 9a3 3 0 1 1 4.1 2.8c-1 .4-1.1 1-1.1 2.2M12 17h.01",
  menu: "M3 6h18M3 12h18M3 18h18",
  search: "M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0 M16 16l5 5",
  next: "M9 6l6 6-6 6",
  down: "M6 9l6 6 6-6",
  close: "M6 6l12 12M6 18L18 6",
  refresh: "M20 10a8.3 8.3 0 1 0-.8 7M20 4v6h-6",
  auto: "M12 2l8.4 3v6c0 5-3.7 9-8.4 11-4.7-2-8.4-6-8.4-11V5z M8 11.6l2.8 2.7L16 9",
  paused: "M12 2l8.4 3v6c0 5-3.7 9-8.4 11-4.7-2-8.4-6-8.4-11V5z M10 9v5M14 9v5",
  language: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M2 12h20M12 2c-6 5-6 15 0 20 6-5 6-15 0-20",
  clean: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0 M7.5 12l3 3 6-6",
  error: "M12 3L1.8 21h20.4z M12 9v5 M12 17.4h.01",
  in_use: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0 M8 12h8",
  check: "M3 12V6a3 3 0 0 1 3-3h12a3 3 0 0 1 3 3v6M3 12h9M3 12v5a2 2 0 0 0 2 2h5M7 15.5h.1M13 17l3 3 6-7",
  offline: "M3 3l18 18M6 6H5l-3 9v4a1 1 0 0 0 1 1h14M11 5h8l3 10v1M2 15h13M6 17.5h.01",
};
const icon = name => {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg"), path = document.createElementNS(ns, "path");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  path.setAttribute("d", glyphs[name]);
  svg.append(path);
  return svg;
};
const create = (tag, cls, ...children) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  node.append(...children.filter(item => item != null));
  return node;
};
const box = (cls, ...children) => create("div", cls, ...children);
const span = (cls, ...children) => create("span", cls, ...children);
const small = text => create("small", "", text);
const text = key => packs[language]?.[key] ?? key;
const keyOf = disk => JSON.stringify([disk.by_id || disk.device, disk.uuid.toUpperCase()]);
const nameOf = disk => disk.label || disk.uuid;
const selected = () => state.disks.filter(disk => disk.selected);
const usable = () => selected().filter(disk => disk.online);
const browserLanguage = () => navigator.language.toLowerCase().startsWith("cs") ? "cs" : "en";
const options = () => ({auto:state.settings.auto,language:state.settings.language});
const hash = () => tabs.includes(location.hash.slice(1)) ? location.hash.slice(1) : "overview";
const expanded = new Set();
let tab = hash(), language = browserLanguage(), packs = {}, state, diskDraft, prefsDraft;
let choice, historyFilter = "", historyQuery = "", historyMode = "each", pageSize = 25;
let working = false, recovering = false, disconnected = false, revision = 0, pending = false;
let message = "", settingsQuery = "", linkApproval = null, mirrorApproval = null;
let startupDraft = null, startupChoice = "";
function button(label, fn, cls = "", symbol) {
  const b = create("button", cls, symbol ? icon(symbol) : null, label ? text(label) : null);
  b.type = "button";
  b.onclick = fn;
  return b;
}
function tool(key, fn, symbol = key) {
  const b = button(null, fn, "round", symbol);
  b.setAttribute("aria-label", text(key));
  b.title = text(key);
  return b;
}
function field(name, control) {
  return create("label", "field", span("", text(name)), control);
}
function picker(id, key, values, value, fn) {
  const select = create("select");
  select.id = id;
  select.setAttribute("aria-label", text(key));
  for (const [k,v] of values) select.add(new Option(v,k));
  select.value = value;
  select.onchange = () => fn(select.value);
  return select;
}
function resultType(key) {
  if (["clean","repaired","mirror_repaired","mirror_restored","deep_clean","links_repaired"].includes(key)) return "ok";
  if (key==="deep_running" || key==="links_running") return "running";
  if (["in_use","offline","never"].includes(key)) return "muted";
  if (["dirty","hibernated","mirror_difference","mirror_extended","busy","deep_incomplete","deep_interrupted","links_changed"].includes(key)) return "warn";
  return "bad";
}
function result(key) {
  const tone = resultType(key);
  const symbol = {ok:"clean",muted:"in_use",running:"search"}[tone] || "error";
  return span("result " + tone,icon(symbol),text(key));
}
function stamp(evt) {
  const date = new Date(evt.ts * 1000);
  const t = create("time","",date.toLocaleString(language,{day:"numeric",month:"short",
    year:"numeric",hour:"2-digit",minute:"2-digit"}));
  t.dateTime = date.toISOString();
  t.title = date.toLocaleString(language);
  return t;
}
function capacity(bytes) {
  if (!Number.isFinite(bytes) || bytes<=0) return "—";
  const tb = bytes >= 1e12;
  return new Intl.NumberFormat(language,{maximumFractionDigits:2}).format(bytes/(tb?1e12:1e9))+(tb?"\u00a0TB":"\u00a0GB");
}
function syncStatus() {
  const label = disconnected ? "lost" : state?.busy || working ? "running" : "service";
  $("#online").replaceChildren(span("dot "+(disconnected?"bad":label==="service"?"ok":"warn")),text(label));
  const key = disconnected ? recovering ? "restart" : "connection" : message;
  notice.hidden = !key;
  if (!key) return;
  const wait = working || disconnected || ["sync","deep_started","links_started"].includes(key);
  const actionResult = ["clean","in_use","offline","dirty","repaired","mirror_repaired","mirror_difference",
    "mirror_extended","mirror_unsafe","mirror_restored","mirror_interrupted","identity","check_error","repair_error","access","hibernated"].includes(key);
  const tone = key==="saved"?"ok":["busy","conflict","stale"].includes(key)||disconnected?"warn":key==="error"?"bad":"";
  notice.className = "notice " + tone;
  notice.replaceChildren(actionResult ? result(key) : span("line",icon(wait?"refresh":tone==="ok"?"clean":"error"),text(key)));
  if (!working && !disconnected) notice.append(tool("close",()=>status("")));
}
function status(key) { message = key; syncStatus(); }
function heading(key, description, ...actions) {
  return box("heading", box("grow",create("h1","",text(key)),description?small(text(description)):null),...actions);
}
function section(title, extra) {
  return box("section",create("h2","",text(title)),extra);
}
function connected(disk) {
  return span("connection",span("dot "+(disk.online?"ok":"muted")),text(disk.online?"linked":"offline"));
}
function diskEvents(disk) {
  if (!disk) return [];
  const path=disk.by_id||disk.device;
  // Historical records contain a path and label but no UUID. Do not assign
  // a result to two partitions when an adapter reuses a device path.
  if (state.disks.some(other=>(other.by_id||other.device)===path && other.uuid!==disk.uuid)) return [];
  return state.events.filter(e=>e.device===path && e.label===nameOf(disk));
}
function latest(disk) {
  return diskEvents(disk)[0];
}
function showDisk(disk) {
  expanded.add("disk-"+keyOf(disk));
  choose("disks");
  const row = Array.from(view.querySelectorAll(".disk-detail")).find(el=>el.dataset.disk===keyOf(disk));
  row?.scrollIntoView?.({block:"nearest"});
  row?.querySelector("summary").focus();
}
function diskCard(disk) {
  const last = latest(disk);
  const card = button(null,()=>showDisk(disk),"disk-card");
  card.append(box("line",span("disk-icon",icon(disk.online?"disks":"offline")),
    box("grow",create("strong","",nameOf(disk)),small(disk.model || disk.uuid)),icon("next")),
    box("between",connected(disk),span("size",disk.online?capacity(disk.size):"NTFS")),
    box("last",span("between",small(text("latest")),last?stamp(last):null),last?result(last.result):small(text("never"))));
  return card;
}
function overview() {
  const auto = state.settings.auto, disks = selected();
  const strip = button(null,()=>openSection("settings","auto"),"guard");
  strip.append(span(auto?"ok":"muted",icon(auto?"auto":"paused")),
    box("grow",create("strong","",text(auto?"autoOn":"autoOff")),small(text(auto?"activeInfo":"inactiveInfo"))),
    icon("next"));
  return [heading("overview","overviewInfo",button("manage",()=>choose("disks"),"primary","disks")),
    strip, ...deepSummary(), ...startupSummary(), section("managed",span("count",text("onlineCount")+" "+usable().length+" / "+disks.length)),
    disks.length ? box("cards",...disks.map(diskCard)) : empty("none","noDiskHelp"),
    section("recent",button("all",()=>choose("history"),"link","history")),historyTable(state.events.slice(0,5))];
}
function empty(key, help) {
  return box("empty",icon("disks"),create("strong","",text(key)),help?small(text(help)):null);
}
function fold(id, symbol, title, lead, ...content) {
  const details = create("details","fold",create("summary","",icon(symbol),span("grow",
    create("strong","",title),small(lead)),icon("down")),box("inside",...content));
  details.open = expanded.has(id);
  details.ontoggle = () => {
    if (!details.isConnected) return;
    if (details.open) expanded.add(id); else expanded.delete(id);
  };
  return details;
}
function diskInfo(disk) {
  const fields = create("dl","data");
  const values = [["model",disk.model],["size",disk.online?capacity(disk.size):null],["UUID",disk.uuid],
    ["node",disk.node],["path",disk.by_id || disk.device]];
  for (const [label,value] of values) if (value) fields.append(create("dt","",text(label)),create("dd","",value));
  return fields;
}
function savedSelection() { return new Set(selected().map(keyOf)); }
function different(a,b) { return a.size!==b.size || [...a].some(key=>!b.has(key)); }
function hasChanges() {
  return Boolean(startupDraft || diskDraft && different(diskDraft,savedSelection()) ||
    prefsDraft && (prefsDraft.auto!==state.settings.auto || prefsDraft.language!==state.settings.language));
}
function discardDrafts() {
  diskDraft=prefsDraft=startupDraft=null;
  startupChoice="";
}
function saveBar(type, fn, valid=true) {
  const save = button(type==="selection"?"saveDisks":type==="startup"?"saveRules":"saveSettings",fn,"primary");
  save.id = (type==="selection"?"disks":type)+"-save";
  const cancel = button("reset",()=>{discardDrafts(); draw();},"link");
  const bar = box("save-bar",span("pending",text("pending")),cancel,save);
  function update() {
    const changed = hasChanges();
    cancel.hidden = bar.firstChild.hidden = !changed;
    save.disabled = !changed || !valid || working || disconnected || (type==="selection" && state.busy);
  }
  update();
  return {bar,update};
}
function diskPage() {
  const draft = diskDraft || savedSelection();
  const required = new Set((state.startup?.rules||[]).flatMap(rule=>rule.disks.map(pair=>JSON.stringify(pair))));
  const {bar,update} = saveBar("selection",()=>transact("selection",[...draft].map(k=>JSON.parse(k))));
  const rows = state.disks.map(disk=>{
    const key = keyOf(disk), label = nameOf(disk);
    const check = create("input","switch");
    check.type="checkbox";
    check.setAttribute("aria-label",text("select")+" · "+label+" · "+disk.uuid);
    check.checked=draft.has(key);
    check.disabled=required.has(key);
    if (check.disabled) check.title=text("requiredDisk");
    check.onchange=()=>{
      if (check.checked) draft.add(key); else draft.delete(key);
      diskDraft = different(draft,savedSelection()) ? draft : null;
      update();
    };
    const controls = box("buttons");
    if (disk.online && disk.selected) controls.append(button("openActions",()=>{
      choose("actions",()=>{choice=key;});
    },"secondary","actions"));
    if (diskEvents(disk).length)
      controls.append(button("historyFilter",()=>choose("history",()=>{historyFilter=eventKey(disk);}),"link","history"));
    const last = latest(disk);
    if (check.disabled) controls.append(button("startup",()=>choose("startup"),"link","startup"));
    const details = fold("disk-"+key,"disks",label,
      [disk.model,disk.online?capacity(disk.size):null,disk.uuid].filter(Boolean).join(" · "),
      connected(disk),check.disabled?small(text("requiredDisk")):null,diskInfo(disk),
      last?box("line wrap",stamp(last),result(last.result)):small(text("never")),controls);
    const row = box("disk-detail",details,check);
    row.dataset.disk = key;
    return row;
  });
  return [heading("disks","diskHelp",tool("checkAgain",()=>refresh(true),"refresh")),
    ...(rows.length ? rows : [empty("noUsb")]),
    ...(required.size?[create("p","note",text("requiredDisk"))]:[]),create("p","note",text("changed")),bar];
}
function confirmRepair(disk) {
  linkApproval=mirrorApproval=null;
  const cancel = button("cancel",()=>dialog.close(),"secondary");
  cancel.id = "cancel";
  const yes = button("repair",()=>{
    dialog.close();
    runAction("repair",disk);
  },"danger","actions");
  yes.id = "confirm";
  const title=create("h2","",text("confirm")), warning = create("p","",text("warning"));
  title.id="dialog-title";
  warning.id="warning";
  dialog.replaceChildren(icon("error"),title,box("confirm-volume",create("strong","",nameOf(disk)),small(disk.uuid),
    small(disk.by_id||disk.device)),warning,box("buttons end",cancel,yes));
  dialog.showModal();
  cancel.focus();
}
function currentDisk() {
  const matches=usable().filter(d=>keyOf(d)===choice);
  return matches.length===1 ? matches[0] : null;
}
function sameConnection(disk) {
  const current=currentDisk();
  return current && disk && keyOf(disk)===choice && current.generation===disk.generation;
}
function canRepairLinks(disk,report) {
  const current=state.deep;
  return Boolean(sameConnection(disk) && disk.generation && report?.can_repair===true &&
    current?.can_repair===true && typeof report.token==="string" && report.token.trim() &&
    current.token===report.token && report.generation===disk.generation && current.generation===disk.generation &&
    keyOf(report)===choice && keyOf(current)===choice &&
    !state.busy && !current.running && !state.restarting && !working && !disconnected);
}
function confirmLinks(disk,report) {
  if (!canRepairLinks(disk,report)) return status("stale");
  mirrorApproval=null;
  linkApproval={disk,report};
  const title=create("h2","",text("linksConfirm")), warning=create("p","",text("linksWarning"));
  title.id="dialog-title"; warning.id="warning";
  const backup=create("input"), confirmation=create("input");
  backup.type="checkbox"; backup.id="links-backup";
  confirmation.type="text"; confirmation.id="links-uuid"; confirmation.autocomplete="off";
  confirmation.spellcheck=false;
  const cancel=button("cancel",()=>dialog.close(),"secondary");
  cancel.id="cancel";
  const write=button("repairLinks",()=>{
    if (!dialog.open || linkApproval?.report!==report || !backup.checked || confirmation.value!==disk.uuid) return;
    dialog.close();
    if (!canRepairLinks(disk,report)) return status("stale");
    runAction("repair_links",disk,{backup:true,confirmation:confirmation.value,token:report.token});
  },"danger","actions");
  write.id="confirm-links";
  write.disabled=true;
  backup.onchange=confirmation.oninput=()=>{
    write.disabled=!backup.checked || confirmation.value!==disk.uuid || !canRepairLinks(disk,report);
  };
  dialog.replaceChildren(icon("error"),title,box("confirm-volume",create("strong","",nameOf(disk)),
    small(disk.uuid),small(disk.by_id||disk.device)),warning,
    create("label","line links-backup",backup,text("linksBackup")),field("linksUuid",confirmation),
    box("buttons end",cancel,write));
  dialog.showModal();
  cancel.focus();
}
function canSetMirror(disk,enabled,expected) {
  if (tab!=="actions" || !expected || expected!==state.revision || state.busy || state.deep?.running ||
      state.restarting || working || disconnected || !disk.device || !disk.uuid) return false;
  const matches=selected().filter(row=>keyOf(row)===keyOf(disk));
  const current=matches[0];
  if (matches.length!==1 || current.device!==disk.device || current.uuid!==disk.uuid ||
      current.online!==disk.online || current.mirror_auto!==disk.mirror_auto || current.mirror_auto===enabled) return false;
  if (!current.online) return !enabled;
  return Boolean(sameConnection(disk) && disk.generation &&
    state.disks.filter(row=>row.online && row.device===disk.device).length===1);
}
function setMirror(disk,enabled,expected,confirmation="") {
  if (!canSetMirror(disk,enabled,expected) || (enabled && confirmation!==disk.uuid)) return status("stale");
  transact("mirror",{device:disk.device,uuid:disk.uuid,enabled,confirmation,risk:enabled},
    disk.online?disk.generation:undefined);
}
function confirmMirror(disk,expected) {
  if (!canSetMirror(disk,true,expected)) return status("stale");
  linkApproval=null;
  const approval=mirrorApproval={disk,expected};
  const title=create("h2","",text("mirrorConfirm")), warning=create("p","",text("mirrorWarning"));
  title.id="dialog-title"; warning.id="warning";
  const risk=create("input"), confirmation=create("input");
  risk.type="checkbox"; risk.id="mirror-risk";
  confirmation.type="text"; confirmation.id="mirror-uuid"; confirmation.autocomplete="off";
  confirmation.spellcheck=false;
  const cancel=button("cancel",()=>dialog.close(),"secondary");
  cancel.id="cancel";
  const allow=button("mirrorEnable",()=>{
    if (!dialog.open || mirrorApproval!==approval || !risk.checked || confirmation.value!==disk.uuid) return;
    dialog.close();
    setMirror(disk,true,expected,confirmation.value);
  },"danger","auto");
  allow.id="confirm-mirror";
  allow.disabled=true;
  risk.onchange=confirmation.oninput=()=>{
    allow.disabled=!risk.checked || confirmation.value!==disk.uuid || !canSetMirror(disk,true,expected);
  };
  dialog.replaceChildren(icon("error"),title,box("confirm-volume",create("strong","",nameOf(disk)),
    small(disk.uuid),small(disk.device)),warning,
    create("label","line links-backup",risk,text("mirrorRisk")),field("mirrorUuid",confirmation),
    box("buttons end",cancel,allow));
  dialog.showModal();
  cancel.focus();
}
function mirrorOption(disk) {
  if (!disk || typeof disk.mirror_auto!=="boolean") return [];
  const expected=state.revision, enabled=disk.mirror_auto;
  const toggle=create("input","switch");
  toggle.id="mirror-auto"; toggle.type="checkbox"; toggle.checked=enabled;
  toggle.setAttribute("role","switch");
  toggle.setAttribute("aria-label",text("mirrorTitle")+" · "+disk.uuid);
  toggle.setAttribute("aria-describedby","mirror-info");
  toggle.disabled=!canSetMirror(disk,!enabled,expected);
  toggle.onchange=()=>{
    // Keep the switch on the saved setting until a fresh state confirms it.
    toggle.checked=enabled;
    if (enabled) setMirror(disk,false,expected);
    else confirmMirror(disk,expected);
  };
  const info=box("",small(text("mirrorScope")));
  info.id="mirror-info";
  if (!disk.generation || !expected) info.append(create("small","warn",text("mirrorUnverified")));
  else info.append(create("small",state.settings.auto?"warn":"",text(state.settings.auto?"mirrorImmediate":"mirrorPaused")));
  return [box("operation mirror-option",box("grow",create("strong","",text("mirrorTitle")),info),
    create("label","line",text(enabled?"mirrorOn":"mirrorOff"),toggle))];
}
function offlineMirrors() {
  const disks=selected().filter(d=>!d.online && d.mirror_auto===true);
  if (!disks.length) return [];
  const expected=state.revision;
  return [section("mirrorOffline"),...disks.map((disk,i)=>{
    const disable=button("mirrorDisable",()=>setMirror(disk,false,expected),"secondary");
    disable.id="mirror-disable-"+i;
    disable.disabled=!canSetMirror(disk,false,expected);
    return box("operation",box("grow",create("strong","",nameOf(disk)),small(disk.uuid),small(disk.device)),disable);
  })];
}
function runAction(action,disk,extra={}) {
  if (state.busy || state.deep?.running || state.restarting || working || disconnected) return status("busy");
  if (!sameConnection(disk) || (action!=="check" && !disk.generation)) return status("stale");
  const [device,uuid] = JSON.parse(choice);
  transact("action",{device,uuid,action,...extra},disk.generation);
}
function deepSummary() {
  const report=state.deep;
  if (!report) return [];
  const card=button(null,()=>choose("actions"),"guard deep-summary","search");
  card.append(box("grow",create("strong","",text("deepReport")),
    small([report.label,report.uuid].filter(Boolean).join(" · ")),result(report.result)),icon("next"));
  return [card];
}
function deepReport(disk) {
  const report=state.deep;
  if (!report) return [];
  const summary=box("between wrap",create("h2","",text("deepReport")),stamp(report));
  const identity=box("deep-identity",create("strong","",nameOf(report)),small("UUID · "+report.uuid),small(report.device));
  const outcome=box("line wrap",result(report.result));
  outcome.setAttribute("role","status");
  const panel=box("panel deep-report",summary,identity,outcome);
  if (!disk || keyOf(report)!==choice || (report.generation && disk.generation!==report.generation))
    panel.append(small(text("deepOther")));
  if (report.running) {
    const progress=create("progress");
    progress.setAttribute("aria-label",text(report.result));
    if (report.result==="links_running") panel.append(small(text("linksProgress")));
    panel.append(progress);
  }
  const counts=create("dl","deep-counts");
  for (const [field,key] of [["directories","deepDirs"],["entries","deepEntries"],["errors","deepErrors"]])
    counts.append(box("",create("dt","",text(key)),create("dd",field==="errors" && report.errors?"bad":"",
      report[field].toLocaleString(language))));
  panel.append(counts);
  if (!report.running) {
    const guidance={deep_clean:"deepScope",deep_errors:"deepAdvice",deep_incomplete:"deepPartial",
      deep_interrupted:"deepPartial",identity:"accessBody",access:"accessBody",offline:"accessBody",
      in_use:"busyBody",hibernated:"repairBody",links_repaired:"deepScope",links_changed:"linksRetry",
      links_failed:"linksStop",links_interrupted:"linksStop"}[report.result] || "deepBlocked";
    panel.append(create("p","note",text(guidance)));
    if (report.errors && guidance!=="deepAdvice") panel.append(create("p","warn",text("deepAdvice")));
    if (report.examples.length) {
      const list=create("ul","deep-examples");
      for (const example of report.examples) {
        const detail=[text("deepRecord")+" "+example.record];
        if (example.expected!=null) detail.push(text("deepExpected")+" "+example.expected);
        if (example.actual!=null) detail.push(text("deepActual")+" "+example.actual);
        list.append(create("li","",create("strong","",text("deep_"+example.kind)),
          create("code","",create("bdi","",example.path)),small(detail.join(" · "))));
      }
      panel.append(create("strong","",text("deepExamples")),list);
    } else if (report.errors) panel.append(small(text("deepNoExamples")));
    if (report.result==="deep_errors" && !report.can_repair)
      panel.append(create("p","note",text("linksUnavailable")));
    if (canRepairLinks(disk,report)) {
      const repair=button("repairLinks",()=>confirmLinks(disk,report),"danger","actions");
      repair.id="repair-links";
      panel.append(box("links-action",small(text("linksInfo")),repair));
    }
  }
  return [panel];
}
function manual() {
  const disks = usable(), headingRow = heading("actions","manualIntro",tool("refresh",()=>refresh(true)));
  if (!disks.length) return [headingRow,...deepReport(),...offlineMirrors(),box("empty",icon("disks"),text("noVolume"),
    button("manage",()=>choose("disks"),"primary"))];
  if (choice===undefined) choice = keyOf(state.deep?.running ? state.deep : disks[0]);
  const disk = currentDisk();
  const items = disks.map(d=>[keyOf(d),nameOf(d)+" · "+d.uuid]);
  if (!disk) items.unshift(["",text("chooseTarget")]);
  const select = picker("target","select",items,disk?choice:"",key=>{
    choice=key;
    status("");
    draw();
    $("#target").focus();
  });
  const panel = box("panel",field("select",select));
  if (disk) panel.append(diskInfo(disk));
  const check = button("check",()=>runAction("check",disk),"primary","check");
  const deep = button("deep",()=>runAction("deep",disk),"secondary","search");
  const repair = button("repair",()=>confirmRepair(disk),"secondary","actions");
  check.id="check"; deep.id="deep"; repair.id="repair";
  select.disabled=Boolean(state.deep?.running);
  check.disabled = !disk || state.busy || state.deep?.running || working || disconnected;
  deep.disabled = repair.disabled = check.disabled || !disk?.generation;
  const operation = (key,info,btn)=>box("operation",box("grow",create("strong","",text(key)),small(text(info))),btn);
  return [headingRow,...deepReport(disk),panel,...mirrorOption(disk),
    box("advice",icon("error"),span("",text(!disk?"stale":state.busy?"busyInfo":"manualHelp"))),
    operation("readOnly","readInfo",check),operation("deepRead","deepInfo",deep),operation("repair","writeInfo",repair),
    ...offlineMirrors(),
    section("recent",button("all",()=>choose("history"),"link","history")),
    historyTable(diskEvents(disk).slice(0,3))];
}
function historyTable(events) {
  if (!events.length) return empty("empty");
  const table = create("table","history");
  const row = table.createTHead().insertRow(), body = table.createTBody();
  for (const key of ["volume","action","time","result"]) {
    const th = create("th","",text(key));
    th.scope="col"; row.append(th);
  }
  for (const e of events) {
    const r=body.insertRow(), disk=r.insertCell();
    disk.append(span("line",icon("disks"),span("name",e.label)));
    if (e.device) disk.title=e.device;
    r.insertCell().textContent=text("mode_"+e.action);
    r.insertCell().append(stamp(e));
    r.insertCell().append(result(e.result));
  }
  return table;
}
function normalized(s) {
  return String(s).normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().trim();
}
function searchField(id,key,value,fn) {
  const input = create("input");
  input.type="search";
  input.id=id;
  input.placeholder=text(key);
  input.setAttribute("aria-label",text(key));
  input.value=value;
  input.oninput=()=>fn(input.value);
  return box("filter",icon("search"),input);
}
function eventKey(row) {return JSON.stringify([row.by_id||row.device,row.label||row.uuid]);}
function historyPage() {
  const output=box("log");
  const devices=new Map();
  for (const e of state.events) if (e.device) devices.set(eventKey(e),e.label);
  for (const d of state.disks) devices.set(eventKey(d),nameOf(d));
  if (!devices.has(historyFilter)) historyFilter="";
  function render(reset=true) {
    if (reset) pageSize=25;
    const rows = state.events.filter(e=>
      (!historyFilter || eventKey(e)===historyFilter) &&
      (historyMode==="each" || (historyMode==="automaticFilter")===(e.action==="auto")) &&
      normalized([e.label,e.device,text("mode_"+e.action),text(e.result)].join(" ")).includes(normalized(historyQuery)));
    if (!rows.length && state.events.length) {
      output.replaceChildren(box("empty",icon("search"),text("noFilter"),button("filterClear",()=>{
        historyFilter=historyQuery=""; historyMode="each"; draw();
      },"link")));
      return;
    }
    output.replaceChildren(historyTable(rows.slice(0,pageSize)));
    if (rows.length>pageSize) output.append(button("more",()=>{pageSize+=25;render(false);},"link","down"));
  }
  const filters=box("filters",searchField("history-query","historySearch",historyQuery,v=>{historyQuery=v; render();}),
    picker("log-disk","volume",[["",text("allVolumes")],...devices],historyFilter,v=>{historyFilter=v;render();}),
    picker("log-mode","filter",["each","automaticFilter","manualFilter"].map(k=>[k,text(k)]),historyMode,v=>{historyMode=v;render();}));
  render(false);
  return [heading("history","historyInfo",tool("refresh",()=>refresh(true))),filters,output];
}
function ruleStatus(rule) {
  const {apps,available,boot,statuses}=state.startup;
  const app=apps.find(a=>a.slug===rule.slug);
  if (!available) return "supervisor_wait";
  if (!app) return "missing_app";
  if (app.boot==="auto") return "boot_conflict";
  if (boot==="manual") return "own_boot";
  if (!state.settings.auto) return "paused";
  return statuses[rule.slug] || "supervisor_wait";
}
function ruleTone(code) {
  if (["started","already_running"].includes(code)) return "ok";
  if (["checking","starting","next_boot"].includes(code)) return "muted";
  if (["failed","blocked","uncertain","invalid_disk"].includes(code)) return "bad";
  return "warn";
}
function startupSummary() {
  if (!state.startup?.rules.length) return [];
  const {apps,rules}=state.startup;
  const lines=rules.map(rule=>{
    const code=ruleStatus(rule);
    const name=apps.find(a=>a.slug===rule.slug)?.name || rule.slug;
    return create("small",ruleTone(code),name+" · "+text("startup_"+code));
  });
  const card=button(null,()=>choose("startup"),"guard startup-summary","startup");
  card.append(box("grow",create("strong","",text("startup")),...lines),icon("next"));
  return [card];
}
function sameRule(a,b) {
  const keys=rule=>new Set(rule.disks.map(pair=>JSON.stringify(pair)));
  return b && !different(keys(a),keys(b));
}
function startupPage() {
  const title=heading("startup","startupInfo",tool("refresh",()=>refresh(true)));
  if (!state.startup) return [title,empty("startup_unsupported")];
  const {apps,rules,available,boot}=state.startup;
  const volumes=new Map(selected().map(disk=>[keyOf(disk),disk]));
  const draft=startupDraft || rules;
  const prior=rule=>rules.find(old=>old.slug===rule.slug);
  const changed=rule=>!sameRule(rule,prior(rule));
  const name=slug=>apps.find(a=>a.slug===slug)?.name || slug;
  const removed=rules.filter(old=>!draft.some(rule=>rule.slug===old.slug));
  const warning=key=>box("advice",icon("error"),span("",text(key)));
  function edit(next) {
    startupDraft=next.length!==rules.length || next.some(changed) ? next : null;
    status("");
    draw();
  }
  const editor=box("startup-editor");
  if (!available) editor.append(warning("startup_supervisor_wait"));
  if (boot==="manual") editor.append(warning("startup_own_boot"));
  if (!state.settings.auto) editor.append(warning("startup_paused"),
    button("settings",()=>openSection("settings","auto"),"link","settings"));
  if (!volumes.size) editor.append(box("empty",icon("disks"),text("noDiskHelp"),
    button("manage",()=>choose("disks"),"primary")));
  else if (available) {
    const choices=apps.filter(app=>!draft.some(rule=>rule.slug===app.slug))
      .sort((a,b)=>a.name.localeCompare(b.name,language));
    if (!choices.some(app=>app.slug===startupChoice)) startupChoice="";
    const add=button("addRule",()=>{
      const slug=startupChoice;
      if (!slug) return;
      expanded.add("startup-"+slug);
      startupChoice="";
      edit([{slug,disks:[]},...draft]);
      view.querySelector(".startup-rule input")?.focus();
    },"secondary","add");
    add.id="startup-add";
    add.disabled=!startupChoice;
    const select=picker("startup-app","pickApp",
      [["",text(choices.length?"pickApp":"noApps")],...choices.map(a=>[a.slug,a.name+" · "+a.slug])],
      startupChoice,value=>{startupChoice=value; add.disabled=!value;});
    select.disabled=!choices.length;
    editor.append(box("startup-picker",select,add));
  }
  editor.append(create("p","note",text("startupSteps")));
  for (const rule of draft) {
    const app=apps.find(a=>a.slug===rule.slug);
    const keys=new Set(rule.disks.map(pair=>JSON.stringify(pair)));
    const stale=[...keys].filter(key=>!volumes.has(key));
    const code=changed(rule) ? "next_boot" : ruleStatus(rule);
    const selectedNames=[...keys].map(key=>volumes.has(key)?nameOf(volumes.get(key)):JSON.parse(key)[1]);
    const lead=box("rule-lead",span(ruleTone(code),text("startup_"+code)),
      selectedNames.length?span("muted",selectedNames.join(" · ")):span("warn",text("pickRequired")));
    const fields=create("fieldset","requirements",create("legend","",text("requiredVolumes")));
    for (const [key,disk] of [...volumes,...stale.map(key=>[key,null])]) {
      const check=create("input");
      check.type="checkbox";
      check.id="need-"+rule.slug+"-"+fields.children.length;
      check.checked=keys.has(key);
      check.disabled=!available || !app;
      check.onchange=()=>{
        if (check.checked) keys.add(key); else keys.delete(key);
        const disks=[...keys].map(key=>JSON.parse(key));
        edit(draft.map(row=>row===rule?{slug:rule.slug,disks}:row));
      };
      fields.append(create("label","line",check,disk ?
        box("grow",nameOf(disk),small(disk.uuid+" · "+text(disk.online?"linked":"offline"))) :
        box("grow warn",text("startup_invalid_disk"),small(JSON.parse(key).join(" · ")))));
    }
    const remove=button("removeRule",()=>{
      edit(draft.filter(row=>row!==rule));
      $("#startup-app")?.focus();
    },"link","close");
    remove.setAttribute("aria-label",text("removeRule")+" · "+name(rule.slug));
    const row=fold("startup-"+rule.slug,"startup",name(rule.slug),lead,
      small(rule.slug),app?.boot==="auto" && code!=="boot_conflict"?warning("startup_boot_conflict"):null,
      fields,box("buttons end",remove));
    row.classList.add("startup-rule");
    editor.append(row);
  }
  if (removed.length) editor.append(box("advice",icon("error"),box("grow",
    create("strong","",removed.map(row=>name(row.slug)).join(" · ")),create("p","",text("restoreStart")))));
  if (draft.length || removed.length) editor.append(create("p","note",text("startupUndo")));
  const valid=draft.every(rule=>!changed(rule) || (available && apps.some(a=>a.slug===rule.slug) &&
    rule.disks.length && rule.disks.every(pair=>volumes.has(JSON.stringify(pair)))));
  const {bar}=saveBar("startup",()=>transact("startup",{rules:draft}),valid);
  return [title,editor,bar];
}
function settings() {
  const draft = prefsDraft || options();
  const {bar,update} = saveBar("settings",()=>transact("settings",draft));
  const edit = changes=>{
    Object.assign(draft, changes);
    prefsDraft=draft;
    if (!hasChanges()) prefsDraft=null;
    update();
  };
  const automatic = create("input","switch");
  automatic.id="automatic"; automatic.type="checkbox"; automatic.checked=draft.auto;
  automatic.onchange=()=>edit({auto:automatic.checked});
  const langs=[["auto",text("browser")],["en","English"],["cs","Čeština"]];
  const lang = picker("language","language",langs,draft.language,v=>edit({language:v}));
  const sections = [
    fold("auto","auto",text("auto"),text(state.settings.auto?"autoOn":"autoOff"),
      create("label","between",text("toggle"),automatic),create("p","note",text("autoHelp")),
      state.startup?.rules.length ? create("p","warn",text("startupUndo")) : null),
    fold("language","language",text("language"),langs.find(x=>x[0]===state.settings.language)[1],
      field("language",lang),create("p","note",text("localeHelp")))
  ];
  sections[0].id="section-auto"; sections[1].id="section-language";
  const emptyRow = empty("nothing");
  function filter(value) {
    settingsQuery=value;
    for (const row of sections) row.hidden=!normalized(row.textContent).includes(normalized(value));
    emptyRow.hidden=sections.some(row=>!row.hidden);
  }
  filter(settingsQuery);
  return [heading("settings","settingsInfo"),searchField("filter-settings","settingsFilter",settingsQuery,filter),
    ...sections,emptyRow,bar];
}
function help() {
  const paragraph = k=>create("p","",text(k));
  return [heading("help","helpInfo"),
    fold("setup","disks",text("gettingStarted"),text("setupLead"),paragraph("setupBody"),
      button("manage",()=>choose("disks"),"primary")),
    fold("startup-help","startup",text("startup"),text("startupInfo"),paragraph("startupSteps"),
      paragraph("startupSafety"),paragraph("startupUndo"),button("startup",()=>choose("startup"),"secondary")),
    fold("busy","in_use",text("in_use"),text("busyLead"),paragraph("busyBody")),
    fold("deep-help","search",text("deep"),text("deepInfo"),paragraph("deepScope"),paragraph("deepAdvice"),
      paragraph("deepRetention"),button("openActions",()=>choose("actions"),"secondary","actions")),
    fold("limits","auto",text("recovery"),text("repairLead"),paragraph("repairBody"),paragraph("warning"),
      create("strong","",text("mirrorTitle")),paragraph("mirrorScope"),paragraph("mirrorWarning")),
    fold("access","offline",text("access"),text("accessLead"),paragraph("accessBody")),
    fold("results","history",text("result"),text("checkHelp"),...[
      ["clean","checkHelp"],["dirty","repairAdvice"],["mirror_repaired","repairBody"],["in_use","busyBody"],
      ["access","accessBody"],["repair_error","repairAdvice"]
    ].map(([k,desc])=>box("explain",result(k),paragraph(desc))))];
}
function menu(open) {
  $("#sidebar").classList.toggle("open",open);
  $("#menu").setAttribute("aria-expanded",String(open));
  $("#shade").hidden=!open;
  $("#main").inert=open;
  if (open) $("#nav [aria-current]")?.focus();
}
function choose(next,prepare) {
  if (!state || !tabs.includes(next)) return;
  if (next!==tab && hasChanges() && !window.confirm(text("discardQuestion"))) {
    history.replaceState(null,"","#"+tab);
    return;
  }
  if (next!==tab) discardDrafts();
  if (next==="history") { historyFilter=historyQuery=""; historyMode="each"; pageSize=25; }
  settingsQuery="";
  if (prepare) prepare();
  tab = next;
  history.replaceState(null,"","#"+next);
  menu(false);
  $("#matches").hidden=true; find.value="";
  if (!working) status("");
  draw();
  document.documentElement.scrollTop=0;
  $("#main").focus({preventScroll:true});
}
function openSection(page,id) {
  expanded.add(id);
  choose(page);
  if (tab===page) $("#section-"+id)?.querySelector("summary").focus();
}
function search() {
  const query=normalized(find.value), matches=$("#matches");
  const links = tabs.map(k=>[k,text(k),"",()=>choose(k)]);
  links.push(["auto",text("auto"),text("settings"),()=>openSection("settings","auto")],
    ["auto",text("mirrorTitle"),text("actions"),()=>choose("actions")],
    ["search",text("deep"),text("actions"),()=>choose("actions")],
    ["language",text("language"),text("settings"),()=>openSection("settings","language")]);
  for (const disk of state.disks)
    links.push(["disks",nameOf(disk),disk.uuid,()=>showDisk(disk),disk.model]);
  const results = links.filter(([,a,b,,c])=>normalized([a,b,c].join(" ")).includes(query)).slice(0,12);
  matches.replaceChildren(...results.map(([symbol,title,detail,go])=>{
    const b=button(null,go,"match",symbol);
    b.append(span("grow",title),small(detail));
    return b;
  }));
  if (!results.length) matches.append(create("p","note",text("nothing")));
  matches.hidden=false;
}
function shell() {
  dialog.onclose=()=>{if (!dialog.open) linkApproval=mirrorApproval=null;};
  $("#menu").replaceChildren(icon("menu"));
  $("#menu").onclick=()=>menu($("#shade").hidden);
  $("#shade").onclick=()=>menu(false);
  $("#prefs").replaceChildren(icon("settings"));
  $("#prefs").onclick=()=>choose("settings");
  $("#home").onclick=()=>choose("overview");
  $("#magnifier").replaceChildren(icon("search"));
  find.oninput=find.onfocus=()=>{if (state) search();};
  $(".finder").onfocusout=e=>{if (!$(".finder").contains(e.relatedTarget)) $("#matches").hidden=true;};
  document.addEventListener("keydown",e=>{
    if (dialog.open) return;
    if ((e.ctrlKey||e.metaKey) && e.key.toLowerCase()==="k") {
      e.preventDefault(); menu(false); find.focus(); find.select();
    }
    if (e.key==="Escape") {
      if (!$("#shade").hidden) { menu(false); $("#menu").focus(); }
      $("#matches").hidden=true; find.blur();
    }
    if ($("#matches").hidden || !$(".finder").contains(e.target)) return;
    if (e.key==="Enter" && e.target===find) $("#matches button")?.click();
    if (["ArrowDown","ArrowUp"].includes(e.key)) {
      e.preventDefault();
      const links=[find,...$("#matches").querySelectorAll("button")];
      links[(links.indexOf(e.target)+(e.key==="ArrowDown"?1:-1)+links.length)%links.length].focus();
    }
  });
  window.addEventListener("hashchange",()=>choose(hash()));
  window.addEventListener("resize",()=>{if (innerWidth>820 && !$("#shade").hidden) menu(false);});
}
function draw() {
  const previous = document.activeElement;
  const cursor = previous.type==="search" ? [previous.selectionStart,previous.selectionEnd] : null;
  language=state.settings.language==="auto"?browserLanguage():state.settings.language;
  document.documentElement.lang=language;
  document.title=text("brand");
  for (const [selector,k] of [["#nav","navigation"],["#prefs","settings"],["#menu","menu"],["#shade","close"],["#find","search"]])
    $(selector).setAttribute("aria-label",text(k));
  $("#prefs").title=text("settings");
  find.placeholder=text("search"); find.disabled=false;
  $("#nav").replaceChildren(...tabs.map(k=>{
    const b=button(k,()=>choose(k),"",k);
    b.dataset.tab=k;
    if (tab===k) b.setAttribute("aria-current","page");
    return b;
  }));
  const pages = {overview,disks:diskPage,actions:manual,startup:startupPage,history:historyPage,settings,help};
  view.replaceChildren(...pages[tab]());
  view.setAttribute("aria-busy", String(working));
  if (working || disconnected || state.restarting) {
    for (const el of view.querySelectorAll("input.switch,#target,#language,#repair,#check,#deep,#settings-save,#disks-save,#startup-save,.startup-editor :is(input,button,select)"))
      el.disabled=true;
  }
  syncStatus();
  if (!$("#matches").hidden) search();
  if (!previous.isConnected && previous.id) {
    const next=document.getElementById(previous.id);
    next?.focus({preventScroll:true});
    if (cursor && next) next.setSelectionRange(...cursor);
  }
}
async function request(path, data, generation) {
  const options = {cache:"no-store"};
  if (data!==undefined) {
    const headers={"Content-Type":"application/json","X-NTFS-UI":"1"};
    if (path!=="action" && state.revision) headers["X-NTFS-Revision"]=state.revision;
    if ((path==="action" && ["repair","deep","repair_links"].includes(data.action)) || (path==="mirror" && generation))
      headers["X-NTFS-Generation"]=generation;
    Object.assign(options,{method:"POST",headers,body:JSON.stringify(data)});
  }
  const res = await fetch("api/"+path,options);
  if (!res.ok) throw new Error(String(res.status));
  return res.json();
}
async function refresh(force=false) {
  if ((pending && !force) || (working && !recovering)) return;
  const id=++revision;
  pending=true;
  if (force && state && !message) status("sync");
  try {
    const next=await request("state");
    if (id!==revision) return;
    const changed = !state || JSON.stringify(state)!==JSON.stringify(next);
    const reconnected=disconnected;
    disconnected=false;
    const oldTarget=state && currentDisk();
    if (state && hasChanges() && !recovering &&
        (state.revision!==next.revision ||
         JSON.stringify(state.settings)!==JSON.stringify(next.settings) ||
         different(savedSelection(),new Set(next.disks.filter(d=>d.selected).map(keyOf))))) {
      discardDrafts();
      status("conflict");
    }
    state=next;
    if (dialog.open && (state.busy || state.restarting || !sameConnection(oldTarget) ||
      (mirrorApproval && !canSetMirror(mirrorApproval.disk,true,mirrorApproval.expected)) ||
      (linkApproval && !canRepairLinks(linkApproval.disk,linkApproval.report)))) {
      dialog.close(); status("stale");
    }
    if (recovering && !next.restarting) {
      recovering=working=false; diskDraft=null; status("saved"); force=true;
    }
    if (diskDraft) {
      const known=new Set(next.disks.map(keyOf));
      for (const key of diskDraft) if (!known.has(key)) diskDraft.delete(key);
    }
    const started=["deep_started","links_started"].includes(message) && state.deep;
    if (message==="sync" || started) status("");
    if (changed || force || reconnected) draw();
    if (started && tab==="actions") $(".deep-report")?.scrollIntoView?.({block:"start"});
  } catch {
    if (id!==revision) return;
    disconnected=true;
    if (dialog.open) dialog.close();
    if (state) draw();
    else { syncStatus(); view.replaceChildren(button("retry",()=>refresh(true),"primary","refresh")); }
  } finally { if (id===revision) pending=false; }
}
async function transact(path,data,generation) {
  if (working || disconnected || state.restarting) return;
  revision++; pending=false;
  working=true;
  status(path==="action"?({repair:"runRepair",repair_links:"links_running",deep:"deep_running"}[data.action]||"running"):"saving");
  draw();
  try {
    const response=await request(path,data,generation);
    if (response.restarting) {recovering=true; status("restart"); return;}
    discardDrafts();
    status(response.result||"saved");
  } catch (e) {
    if (e.message==="412") {
      discardDrafts();
      status("conflict");
    } else status(e.message==="409"?"busy":"error");
  }
  finally {
    if (!recovering) {working=false; await refresh(true);}
  }
}
async function init() {
  try {
    const langs = ["en","cs"];
    packs = Object.fromEntries(await Promise.all(langs.map(async k=>{
      const response=await fetch("asset/shared/locales/"+k+".json");
      if (!response.ok) throw Error();
      return [k,await response.json()];
    })));
    shell();
    await refresh(true);
    setInterval(()=>{if (!document.hidden) refresh();},4000);
  } catch {
    notice.hidden=false;
    notice.textContent=language==="cs"?"Rozhraní se nepodařilo načíst.":"Unable to load the interface.";
    view.replaceChildren(button("",()=>location.reload(),"primary","refresh"));
    view.firstChild.textContent=language==="cs"?"Zkusit znovu":"Try again";
  }
}
init();
