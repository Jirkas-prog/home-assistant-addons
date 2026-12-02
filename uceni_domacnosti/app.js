"use strict";

const copy = {
  cs: {
    title: "Naučit domácnost", subtitle: "Jak mají světla reagovat na váš povel?",
    language: "Jazyk", sections: "Části doplňku", chatTab: "Rozhovor", ruleTab: "Pravidla", historyTab: "Historie",
    chatHeading: "Opravný rozhovor", conversation: "Zprávy v tomto rozhovoru", question: "Co chcete změnit?",
    messageHint: "Popište, co se má rozsvítit a co má zůstat zhasnuté.", example: "Vložit příklad", prepare: "Připravit návrh",
    proposalHeading: "Návrh ke kontrole", activeHeading: "Aktivní pravidla", tryHeading: "Vyzkoušet povel",
    testHelp: "Podívejte se, která světla by podle uložených pravidel reagovala. Světla během zkoušky zůstanou v původním stavu.",
    command: "Hlasový povel", commandHint: "Napište přesné znění povelu.", try: "Vyzkoušet nanečisto", historyHeading: "Historie pravidel",
    setup: "V nastavení doplňku přiřaďte místnost a světla. Pak sem budete moci přidat první povel.",
    emptyDraft: "Po odeslání zprávy zde najdete návrh. Před uložením uvidíte každou frázi a její světla.",
    emptyActive: "Zatím není uložený žádný povel.", emptyHistory: "Po prvním uložení se zde objeví verze, ke kterým se můžete vrátit.",
    emptyRules: "Sada bude bez pravidel.", on: "Rozsvítit", off: "Zhasnout", none: "Žádné", room: "Místnost",
    confirm: "Potvrdit a uložit", discard: "Zahodit návrh", restore: "Připravit obnovení", reset: "Připravit návrat k prázdné paměti",
    latest: "Aktivní", revision: "Verze", initial: "Výchozí prázdná paměť", from: "Obnovení z verze",
    change: "Celá sada po uložení", assistant: "Domácnost", you: "Vy", draftReady: "Návrh je připravený ke kontrole.",
    restoredDraft: "Zkontrolujte návrh obnovení a potvrďte uložení.", saved: "Pravidla byla uložena.", discarded: "Návrh byl zahozen.",
    load: "Načítám pravidla…", sending: "Připravuji návrh…", saving: "Ukládám…", testing: "Zkouším povel…",
    working: "Zpracovávám…", noConnection: "Server doplňku neodpověděl. Zkontrolujte spojení a načtěte stav znovu.",
    unexpected: "Doplněk vrátil neplatnou odpověď.", reload: "Načíst znovu", match: "Povel odpovídá pravidlu.",
    unmatched: "Žádné aktivní pravidlo neodpovídá.", updated: "Načten aktuální stav.", unnamed: "Neznámé světlo",
    draftExpired: "Návrh se změnil. Zkontrolujte novou podobu před potvrzením.",
    pending: "Uložení do Home Assistantu čeká na dokončení. Dalším potvrzením můžete uložení zopakovat.",
  },
  en: {
    title: "Teach your home", subtitle: "How should the lights respond to your command?",
    language: "Language", sections: "App sections", chatTab: "Chat", ruleTab: "Rules", historyTab: "History",
    chatHeading: "Correction chat", conversation: "Messages in this chat", question: "What would you like to change?",
    messageHint: "In Czech, describe which lights should turn on and which should stay off.", example: "Insert Czech example", prepare: "Prepare draft",
    proposalHeading: "Review draft", activeHeading: "Active rules", tryHeading: "Try a command",
    testHelp: "See which lights the saved rules would affect. Lights keep their current state during this check.",
    command: "Voice command", commandHint: "Enter the exact words you would say.", try: "Run a dry test", historyHeading: "Rule history",
    setup: "Choose a room and its lights in the app settings. Then you can add your first command.",
    emptyDraft: "Send a message to see a draft here. Review each phrase and its lights before saving.",
    emptyActive: "There are no saved commands yet.", emptyHistory: "After you save a rule, previous versions will appear here.",
    emptyRules: "The set will contain no rules.", on: "Turn on", off: "Turn off", none: "None", room: "Room",
    confirm: "Confirm and save", discard: "Discard draft", restore: "Prepare restore", reset: "Prepare restore to empty memory",
    latest: "Active", revision: "Version", initial: "Initial empty memory", from: "Restore from version",
    change: "All rules after saving", assistant: "Home", you: "You", draftReady: "The draft is ready to review.",
    restoredDraft: "Review the proposed restore and confirm to save it.", saved: "Rules saved.", discarded: "Draft discarded.",
    load: "Loading rules…", sending: "Preparing draft…", saving: "Saving…", testing: "Checking command…",
    working: "Working…", noConnection: "The app did not respond. Check the connection and reload its current state.",
    unexpected: "The app returned an invalid response.", reload: "Reload", match: "The command matches a rule.",
    unmatched: "No active rule matches.", updated: "Current state loaded.", unnamed: "Unknown light",
    draftExpired: "The draft changed. Review the new version before confirming.",
    pending: "Home Assistant is still applying this draft. Confirm again to retry saving.",
  },
};

const byId = id => document.getElementById(id);
let language = "cs";
try { language = localStorage.getItem("uceni_domacnosti.language") === "en" ? "en" : "cs"; } catch {}
const words = () => copy[language];
let state = null;
let busy = false;
let requiresReload = false;
let statusKey = "";
let problem = null;
let testResult = null;
const messages = [];
const tabs = Array.from(document.querySelectorAll('[role="tab"]'));

function node(tag, value = "", className = "") {
  const element = document.createElement(tag);
  if (value) element.textContent = value;
  if (className) element.className = className;
  return element;
}

function action(label, handle, className = "") {
  const element = node("button", words()[label], className);
  element.type = "button";
  element.disabled = busy || requiresReload;
  element.addEventListener("click", handle);
  return element;
}

function selectTab(selected, focus = false) {
  for (const tab of tabs) {
    const active = selected === tab.id;
    tab.setAttribute("aria-selected", String(active));
    tab.tabIndex = active ? 0 : -1;
    byId(tab.getAttribute("aria-controls")).hidden = !active;
    if (active && focus) tab.focus();
  }
}

for (const [index, tab] of tabs.entries()) {
  tab.addEventListener("click", () => selectTab(tab.id));
  tab.addEventListener("keydown", event => {
    const target = { Home: 0, End: tabs.length - 1, ArrowLeft: (index + tabs.length - 1) % tabs.length, ArrowRight: (index + 1) % tabs.length }[event.key];
    if (target === undefined) return;
    event.preventDefault();
    selectTab(tabs[target].id, true);
  });
}

function applyLanguage() {
  const text = words();
  document.documentElement.lang = language;
  document.title = text.title;
  byId("language").value = language;
  for (const element of document.querySelectorAll("[data-i18n]")) element.textContent = text[element.dataset.i18n];
  for (const element of document.querySelectorAll("[data-placeholder]")) element.placeholder = text[element.dataset.placeholder];
  for (const element of document.querySelectorAll("[data-aria]")) element.setAttribute("aria-label", text[element.dataset.aria]);
  render();
}

function showStatus(key) {
  statusKey = key;
  byId("status").textContent = key ? words()[key] : "";
}

function setProblem(value) {
  problem = value;
  const box = byId("error");
  box.replaceChildren();
  box.hidden = !value;
  if (!value) return;
  box.append(document.createTextNode(value.message || words()[value.key] || words().unexpected));
  if (value.retry) {
    const reload = node("button", words().reload);
    reload.type = "button";
    reload.disabled = busy;
    reload.addEventListener("click", load);
    box.append(reload);
  }
}

function lightNames(ids) {
  const names = new Map((state?.lights ?? []).map(light => [light.id, light.name]));
  return ids.length ? ids.map(id => names.get(id) || words().unnamed).join(", ") : words().none;
}

function addLights(box, selection) {
  for (const key of ["on", "off"]) {
    const row = node("div", "", "light-row " + key);
    row.append(node("strong", words()[key]), node("span", lightNames(selection[key] || [])));
    box.append(row);
  }
}

function renderRules(box, rules) {
  if (!rules.length) box.append(node("p", words().emptyRules, "empty"));
  for (const rule of rules) {
    const item = node("div", "", "rule-item");
    const phrase = language === "cs" ? `„${rule.phrase}“` : `“${rule.phrase}”`;
    item.append(node("p", words().room + " · " + rule.room, "room"), node("h3", phrase));
    addLights(item, rule);
    box.append(item);
  }
}

function versionText(version) {
  const date = new Date(version.created_at);
  const suffix = Number.isNaN(date.getTime()) ? "" : " · " + new Intl.DateTimeFormat(language, {dateStyle: "medium", timeStyle: "short"}).format(date);
  return words().revision + " " + version.revision + suffix;
}

function renderProposal() {
  const box = byId("proposal");
  box.replaceChildren();
  const draft = state?.proposal;
  if (!draft) {
    box.append(node("p", words().emptyDraft, "empty"));
    return;
  }
  if (draft.restored_from != null) box.append(node("p", words().from + " " + draft.restored_from, "meta"));
  if (state.pending) box.append(node("p", words().pending, "notice"));
  if (draft.summary) box.append(node("p", draft.summary, "summary"));
  box.append(node("h3", words().change));
  renderRules(box, draft.rules);
  const controls = node("div", "", "actions");
  controls.append(action("confirm", () => updateDraft("confirm", draft), "primary"));
  controls.append(action("discard", () => updateDraft("discard", draft)));
  box.append(controls);
}

function renderActive() {
  const box = byId("active");
  box.replaceChildren();
  if (!state?.active?.rules?.length) {
    box.append(node("p", words().emptyActive, "empty"));
    return;
  }
  box.append(node("p", versionText(state.active), "meta"));
  renderRules(box, state.active.rules);
}

function renderHistory() {
  const box = byId("history");
  const open = new Set([...box.querySelectorAll("details[open]")].map(item => item.dataset.revision));
  box.replaceChildren();
  if (!state?.history?.length) {
    box.append(node("p", words().emptyHistory, "empty"));
    return;
  }
  for (const version of state.history) {
    const item = node("details", "", "revision");
    item.dataset.revision = String(version.revision);
    item.open = open.has(item.dataset.revision);
    const summary = node("summary", versionText(version));
    if (version.revision === state.revision) summary.append(node("span", " · " + words().latest, "current"));
    if (version.summary) summary.append(node("p", version.summary));
    item.append(summary);
    if (version.restored_from != null) item.append(node("p", words().from + " " + version.restored_from, "meta"));
    renderRules(item, version.rules);
    if (version.revision !== state.revision) item.append(action("restore", () => restore(version.revision)));
    box.append(item);
  }
  if (state.active?.rules?.length && !state.history.some(version => version.revision === 0)) {
    const controls = node("div", "", "actions");
    controls.append(action("reset", () => restore(0)));
    box.append(controls);
  }
}

function addMessage(role, text) {
  if (typeof text !== "string" || !text.trim()) return;
  messages.push({role, text});
}

function renderMessages() {
  const list = byId("conversation");
  list.replaceChildren();
  for (const message of messages) {
    const item = node("div", "", "message " + message.role);
    item.append(node("b", message.role === "user" ? words().you : words().assistant), node("p", message.text));
    list.append(item);
  }
  list.scrollTop = list.scrollHeight;
}

function renderTest() {
  const box = byId("test-result");
  box.replaceChildren();
  if (!testResult || testResult.revision !== state?.revision) return;
  box.append(node("h3", testResult.matched ? words().match : words().unmatched));
  if (testResult.matched) addLights(box, testResult);
}

function controls() {
  const locked = !state || busy || requiresReload;
  byId("send").disabled = locked || !state?.configured || state?.pending || !byId("message").value.trim();
  byId("example").disabled = locked || !state?.configured || !state?.example || Boolean(byId("message").value.trim());
  byId("test").disabled = locked || !state?.active?.rules?.length || !byId("command").value.trim();
  byId("message").readOnly = busy;
}

function render() {
  byId("setup").hidden = !state || state.configured;
  byId("setup").textContent = words().setup;
  showStatus(statusKey);
  setProblem(problem);
  renderProposal();
  renderActive();
  renderHistory();
  renderMessages();
  renderTest();
  controls();
}

async function request(path, body) {
  const options = {method: body === undefined ? "GET" : "POST", cache: "no-store", headers: {"Accept": "application/json", "Accept-Language": language}};
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch("./api/" + path, options);
  const data = await response.json().catch(() => null);
  if (!response.ok || !data || typeof data !== "object") {
    const error = new Error(typeof data?.error === "string" ? data.error : "");
    error.status = response.status;
    throw error;
  }
  return data;
}

async function refresh() {
  const next = await request("state");
  if (!Number.isInteger(next.revision) || !Array.isArray(next.history) || !Array.isArray(next.lights)) throw new Error();
  state = next;
  if (Array.isArray(next.messages)) {
    messages.length = 0;
    for (const turn of next.messages) {
      addMessage("user", turn.text);
      addMessage("assistant", turn.reply);
    }
  }
  requiresReload = false;
}

async function run(status, task) {
  if (busy) return;
  busy = true;
  problem = null;
  statusKey = status;
  render();
  try {
    await task();
  } catch (error) {
    statusKey = "";
    // A disconnected response can still have committed on the server. Reconcile
    // from state before allowing the same request to be submitted again.
    requiresReload = error.status !== 400;
    if (error.status === 409) {
      try { await refresh(); } catch {}
    }
    problem = {
      message: error.status ? error.message : "",
      key: error.status === 409 ? "draftExpired" : error.status ? "unexpected" : "noConnection",
      retry: requiresReload,
    };
  } finally {
    busy = false;
    render();
  }
}

function load() {
  return run("load", async () => {
    await refresh();
    statusKey = "";
  });
}

function updateDraft(operation, draft) {
  return run(operation === "confirm" ? "saving" : "working", async () => {
    state = await request(operation, {proposal_id: draft.id, base_revision: draft.base_revision});
    statusKey = operation === "confirm" ? "saved" : "discarded";
    if (operation === "confirm") selectTab("tab-rule");
  });
}

function restore(revision) {
  return run("working", async () => {
    const result = await request("restore", {revision, base_revision: state.revision});
    state.proposal = result.proposal;
    addMessage("assistant", result.reply);
    selectTab("tab-chat");
    statusKey = "restoredDraft";
  });
}

byId("language").addEventListener("change", event => {
  language = event.target.value === "en" ? "en" : "cs";
  try { localStorage.setItem("uceni_domacnosti.language", language); } catch {}
  applyLanguage();
});
byId("message").addEventListener("input", controls);
byId("command").addEventListener("input", () => { testResult = null; renderTest(); controls(); });
byId("example").addEventListener("click", () => {
  if (!state?.example) return;
  byId("message").value = state.example;
  controls();
  byId("message").focus();
});
byId("chat-form").addEventListener("submit", event => {
  event.preventDefault();
  if (byId("send").disabled) return;
  const input = byId("message");
  const text = input.value.trim();
  run("sending", async () => {
    const result = await request("chat", {text, base_revision: state.revision});
    addMessage("user", text);
    addMessage("assistant", result.reply);
    input.value = "";
    // Load the message history and the currently confirmable proposal together.
    await refresh();
    statusKey = result.proposal ? "draftReady" : "";
  });
});
byId("test-form").addEventListener("submit", event => {
  event.preventDefault();
  if (byId("test").disabled) return;
  const command = byId("command").value.trim();
  run("testing", async () => {
    const result = await request("preview", {text: command});
    testResult = command === byId("command").value.trim() ? result : null;
    statusKey = "";
  });
});

applyLanguage();
load();
