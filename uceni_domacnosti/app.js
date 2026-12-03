"use strict";

const copy = {
  cs: {
    title: "Naučit domácnost", subtitle: "Vlastní hlasové povely pro Assist",
    language: "Jazyk", sections: "Části doplňku", chatTab: "Rozhovor", ruleTab: "Znalosti", historyTab: "Historie", backupTab: "Zálohy",
    chatHeading: "Opravný rozhovor", conversation: "Zprávy v tomto rozhovoru", question: "Co chcete změnit?",
    messageHint: "Popište, co se má rozsvítit a co má zůstat zhasnuté.", example: "Vložit příklad", prepare: "Připravit návrh",
    proposalHeading: "Návrh ke kontrole", activeHeading: "Databáze znalostí", tryHeading: "Vyzkoušet povel",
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
    addRecord: "Přidat záznam", editRecord: "Upravit záznam", edit: "Upravit", deleteRecord: "Odebrat záznam", recordName: "Název záznamu",
    searchLabel: "Hledat ve znalostech", searchHint: "Hledat název, povel nebo světlo", noHits: "Hledání neodpovídá žádný záznam.", clearSearch: "Zrušit hledání",
    commandCount: "Počet povelů", lightActions: "Co mají světla udělat?", keep: "Nezměnit", reviewChange: "Zkontrolovat změny", close: "Zavřít",
    phraseHelp: "Na konec povelu uveďte místnost", chooseAction: "Vyberte alespoň jedno světlo k rozsvícení nebo zhasnutí.",
    added: "Přidáno", removed: "Odebráno", changed: "Upraveno", before: "Před změnou", after: "Po změně", noChanges: "Návrh se shoduje s aktivními záznamy.",
    devices: "Zařízení", backupHeading: "Záloha a obnova", exportHeading: "Stáhnout znalosti", exportHelp: "Uložte aktivní záznamy do souboru JSON.",
    exportAction: "Stáhnout JSON", importHeading: "Obnovit ze souboru", importHelp: "Vyberte exportované znalosti. Před nahrazením celé aktivní sady uvidíte návrh změn.",
    chooseFile: "Vybrat soubor JSON", badFile: "Soubor se nepodařilo načíst jako JSON.", largeFile: "Vyberte JSON o velikosti nejvýše 512 KiB.",
    databaseHeading: "Celá databáze SQLite", databaseHelp: "Připravte soubor s rozhovory, návrhy a historií verzí. Potom jej uložte do zařízení.", databaseAction: "Připravit SQLite",
    directDownload: "Přímé stažení SQLite pro velké databáze", filePreparing: "Připravuji databázi…", fileSave: "Uložit", fileReady: "Soubor SQLite je připravený. Velikost",
    fileCancel: "Zrušit přípravu", fileCancelled: "Příprava byla zrušena.",
    storedHeading: "Ruční kopie na Home Assistantu", storedHelp: "Uložte celou databázi do soukromé složky doplňku.",
    storedCreate: "Uložit zálohu na Home Assistant", storedUpdate: "Aktualizovat uloženou kopii", storedRefresh: "Znovu načíst stav",
    storedOverwrite: "Aktualizací nahradíte předchozí ruční kopii. Starší systémové zálohy spravuje Home Assistant.",
    storedTime: "Čas uložení", storedSize: "Velikost", storedRevision: "Revize", storedRecords: "Aktivní záznamy", storedDownload: "Stáhnout uloženou kopii",
    storedNone: "Ruční kopie zatím neexistuje.", storedLoading: "Načítám stav kopie…", storedSaving: "Ukládám a ověřuji kopii…", storedSuccess: "Ověřená kopie je uložena na Home Assistantu.",
    storedError: "Stav uložené kopie se nepodařilo ověřit. Načtěte jej znovu.", storedConflict: "Jiné uložení již proběhlo nebo probíhá. Načtěte aktuální stav.",
    fileDirect: "Použijte odkaz na přímé stažení níže. Databáze se uloží bez načítání celého souboru do paměti stránky.",
    fileFailed: "Databázi se nepodařilo načíst. Zkontrolujte připojení a přihlášení k Home Assistantu.", fileHttp: "Home Assistant soubor neposkytl.", fileInvalid: "Stažený soubor nemá očekávaný formát nebo velikost SQLite.", fileRetry: "Zkusit znovu",
    haBackup: "Plná záloha Home Assistantu", haBackupHelp: "Pro úplnou obnovu databáze a nastavení zahrňte tento doplněk do zálohy Home Assistantu.", openHaBackup: "Otevřít zálohy Home Assistantu",
  },
  en: {
    title: "Teach your home", subtitle: "Custom voice commands for Assist",
    language: "Language", sections: "App sections", chatTab: "Chat", ruleTab: "Knowledge", historyTab: "History", backupTab: "Backups",
    chatHeading: "Correction chat", conversation: "Messages in this chat", question: "What would you like to change?",
    messageHint: "In Czech, describe which lights should turn on and which should stay off.", example: "Insert Czech example", prepare: "Prepare draft",
    proposalHeading: "Review draft", activeHeading: "Knowledge base", tryHeading: "Try a command",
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
    addRecord: "Add record", editRecord: "Edit record", edit: "Edit", deleteRecord: "Remove record", recordName: "Record name",
    searchLabel: "Search the knowledge base", searchHint: "Search by name, phrase or light", noHits: "No records match your search.", clearSearch: "Clear search",
    commandCount: "Voice commands", lightActions: "What should the lights do?", keep: "Keep as is", reviewChange: "Review changes", close: "Close",
    phraseHelp: "End your Czech phrase with the room name", chooseAction: "Choose at least one light to turn on or off.",
    added: "Added", removed: "Removed", changed: "Changed", before: "Before", after: "After", noChanges: "The draft matches the active records.",
    devices: "Devices", backupHeading: "Backup and restore", exportHeading: "Download records", exportHelp: "Save your active records as a JSON file.",
    exportAction: "Download JSON", importHeading: "Restore from file", importHelp: "Choose an exported file. You can review changes before replacing all active records.",
    chooseFile: "Choose JSON file", badFile: "This file could not be read as JSON.", largeFile: "Choose a JSON file of 512 KiB or less.",
    databaseHeading: "Full SQLite database", databaseHelp: "Prepare a file with records, chat, drafts and version history, then save it to your device.", databaseAction: "Prepare SQLite",
    directDownload: "Direct SQLite download for large databases", filePreparing: "Preparing the database…", fileSave: "Save", fileReady: "Your SQLite file is ready. Size",
    fileCancel: "Cancel preparation", fileCancelled: "Preparation was cancelled.",
    storedHeading: "Manual copy on Home Assistant", storedHelp: "Save the full database in the app’s private folder.",
    storedCreate: "Save backup on Home Assistant", storedUpdate: "Update stored copy", storedRefresh: "Refresh status",
    storedOverwrite: "Updating replaces the previous manual copy. Home Assistant manages older system backups.",
    storedTime: "Saved at", storedSize: "Size", storedRevision: "Revision", storedRecords: "Active records", storedDownload: "Download stored copy",
    storedNone: "No manual copy has been saved yet.", storedLoading: "Checking the stored copy…", storedSaving: "Saving and verifying the copy…", storedSuccess: "The verified copy is stored on Home Assistant.",
    storedError: "Could not verify the stored copy. Refresh its status.", storedConflict: "Another save has completed or is in progress. Refresh the status.",
    fileDirect: "Use the direct download link below to save the database without loading the complete file into page memory.",
    fileFailed: "Could not load the database. Check your connection and your Home Assistant sign-in.", fileHttp: "Home Assistant could not provide the file.", fileInvalid: "The download has an unexpected SQLite format or size.", fileRetry: "Try again",
    haBackup: "Full Home Assistant backup", haBackupHelp: "Include this app in a Home Assistant backup to restore the complete database and settings together.", openHaBackup: "Open Home Assistant backups",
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
let editContext = null;
const messages = [];
const tabs = Array.from(document.querySelectorAll('[role="tab"]'));
const databaseFile = bindDatabaseDownload(byId("prepare-database"), byId("save-database"), byId("download-database"),
  byId("database-status"), words, () => language);
const storedDatabase = bindManualBackup(byId, request, words, () => language);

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
  if (selected !== "tab-backup") databaseFile.clear();
  else storedDatabase.refresh();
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
  databaseFile.render();
  storedDatabase.render();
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
    appendRecord(item, rule);
    box.append(item);
  }
}

function appendRecord(box, record) {
  const phrase = language === "cs" ? `„${record.phrase}“` : `“${record.phrase}”`;
  box.append(node("h3", record.name || record.phrase));
  box.append(node("p", phrase, "voice-phrase"));
  for (const key of ["on", "off"]) {
    if (!record[key]?.length) continue;
    const row = node("div", "", "record-action " + key);
    row.append(node("span", words()[key]), node("span", lightNames(record[key])));
    box.append(row);
  }
}

function activeRecords() {
  return state?.records || state?.active?.rules || [];
}

function reviewChanges(draftRules) {
  const key = record => record.id || record.phrase;
  const before = new Map(activeRecords().map(record => [key(record), record]));
  const after = new Set(draftRules.map(key));
  const changes = [];
  function content(record) {
    return JSON.stringify([record.name, record.phrase, record.room, [...record.on].sort(), [...record.off].sort()]);
  }
  for (const next of draftRules) {
    const previous = before.get(key(next));
    if (!previous) changes.push({kind: "added", next});
    else if (content(previous) !== content(next)) changes.push({kind: "changed", previous, next});
  }
  for (const [id, previous] of before) {
    if (!after.has(id)) changes.push({kind: "removed", previous});
  }
  return changes;
}

function showReview() {
  const review = byId("review");
  review.hidden = false;
  review.open = true;
  byId("proposal-title").focus();
  review.scrollIntoView({block: "start"});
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
  byId("review").hidden = !draft;
  if (!draft) return;
  if (draft.restored_from != null) box.append(node("p", words().from + " " + draft.restored_from, "meta"));
  if (state.pending) box.append(node("p", words().pending, "notice"));
  if (draft.summary) box.append(node("p", draft.summary, "summary"));
  const changes = reviewChanges(draft.rules);
  if (!changes.length) box.append(node("p", words().noChanges, "empty"));
  for (const change of changes) {
    const item = node("div", "", "draft-change");
    item.append(node("p", words()[change.kind], "change-kind " + change.kind));
    if (change.kind === "changed") {
      const old = node("details", "", "previous-rule");
      old.append(node("summary", words().before));
      appendRecord(old, change.previous);
      item.append(old);
    }
    appendRecord(item, change.next || change.previous);
    box.append(item);
  }
  if (draft.rules.length) {
    const full = node("details", "", "full-set");
    full.append(node("summary", words().change + " (" + draft.rules.length + ")"));
    renderRules(full, draft.rules);
    box.append(full);
  }
  const controls = node("div", "", "actions");
  controls.append(action("confirm", () => updateDraft("confirm", draft), "primary"));
  controls.append(action("discard", () => updateDraft("discard", draft)));
  box.append(controls);
}

function renderActive() {
  const box = byId("active");
  box.replaceChildren();
  if (!state) return;
  const records = activeRecords();
  const meta = [state.room, words().commandCount + " · " + records.length];
  if (state.revision) meta.push(words().revision + " " + state.revision);
  byId("library-info").textContent = meta.filter(Boolean).join("   /   ");
  if (!records.length) {
    box.append(node("p", words().emptyActive, "empty"));
    return;
  }
  const normalize = value => String(value || "").normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
  const search = normalize(byId("record-search").value).trim();
  const filtered = records.filter(record => normalize([record.name, record.phrase, record.room,
    ...[record.on, record.off].filter(ids => ids.length).map(lightNames)].join(" ")).includes(search));
  if (!filtered.length) {
    const empty = node("div", "", "empty-search");
    empty.append(node("p", words().noHits), action("clearSearch", () => {
      byId("record-search").value = "";
      renderActive();
      byId("record-search").focus();
    }, "example"));
    box.append(empty);
  }
  for (const record of filtered) {
    const row = node("article", "", "record-row");
    const info = node("div", "", "record-copy");
    appendRecord(info, record);
    const edit = action("edit", () => openEditor(record), "edit-button");
    edit.disabled = edit.disabled || state.pending || !state.configured || !record.id;
    edit.setAttribute("aria-label", words().edit + " · " + (record.name || record.phrase));
    row.append(info, edit);
    box.append(row);
  }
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
  for (const id of ["add-record", "choose-import"]) byId(id).disabled = locked || !state?.configured || state?.pending;
  for (const id of ["save-record", "remove-record"]) byId(id).disabled = locked || state?.pending || editorStale();
  byId("close-editor").disabled = busy;
}

function render() {
  byId("setup").hidden = !state || state.configured;
  byId("setup").textContent = words().setup;
  showStatus(statusKey);
  setProblem(problem);
  renderProposal();
  renderActive();
  renderDeviceCatalog(byId("device-catalog"), state, language);
  renderHistory();
  renderMessages();
  renderTest();
  controls();
}

function proposalBase() {
  return {base_revision: state.revision, proposal_id: state.proposal?.id ?? null};
}

function editorStale() {
  return editContext && (editContext.base_revision !== state?.revision || editContext.proposal_id !== (state?.proposal?.id ?? null));
}

function lightChoices(lights, selected) {
  const box = byId("edit-lights");
  box.replaceChildren();
  for (const light of lights) {
    const field = node("fieldset", "", "light-choice");
    field.append(node("legend", light.name));
    const options = node("div", "", "segments");
    for (const key of ["keep", "on", "off"]) {
      const label = node("label", "", "option-" + key);
      const input = node("input");
      input.type = "radio";
      input.name = light.id;
      input.value = key;
      input.checked = (selected[light.id] || "keep") === key;
      label.append(input, node("span", words()[key]));
      options.append(label);
    }
    field.append(options);
    box.append(field);
  }
}

function editorSelection() {
  return Object.fromEntries([...byId("edit-lights").querySelectorAll("input:checked")].map(input => [input.name, input.value]));
}

function editorProblem(text = "") {
  byId("editor-error").textContent = text;
  byId("editor-error").hidden = !text;
}

function openEditor(record) {
  if (record && state.proposal) {
    const proposed = state.proposal.rules.find(item => item.id === record.id);
    if (!proposed) {
      showReview();
      return;
    }
    record = proposed;
  }
  editContext = {...proposalBase(), id: record?.id};
  byId("editor-heading").textContent = record ? words().editRecord : words().addRecord;
  byId("record-name").value = record?.name || "";
  byId("record-phrase").value = record?.phrase || "";
  byId("phrase-help").textContent = words().phraseHelp + (state.room ? " · " + state.room : "") + ".";
  byId("remove-record").hidden = !record;
  const existing = {};
  for (const key of ["on", "off"]) for (const id of record?.[key] || []) existing[id] = key;
  lightChoices(state.lights, existing);
  editorProblem();
  controls();
  byId("record-dialog").showModal();
  byId("record-name").focus();
}

function reviewRecord(operation) {
  if (!editContext || busy || editorStale()) return;
  const {id, ...base} = editContext;
  const record = id ? {id} : {};
  if (operation !== "delete") {
    record.name = byId("record-name").value.trim();
    record.phrase = byId("record-phrase").value.trim();
    const selected = editorSelection();
    for (const key of ["on", "off"]) record[key] = Object.keys(selected).filter(light => selected[light] === key);
    if (!record.on.length && !record.off.length) {
      editorProblem(words().chooseAction);
      return;
    }
  }
  editorProblem();
  run("sending", async () => {
    const result = await request("record", {...base, operation, record});
    state.proposal = result.proposal;
    byId("record-dialog").close();
    statusKey = "draftReady";
    showReview();
  });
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
    if (editContext && byId("record-dialog").open) {
      if (requiresReload || error.status === 409) byId("record-dialog").close();
      else editorProblem(problem.message || words()[problem.key]);
    }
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
    const result = await request("restore", {revision, ...proposalBase()});
    state.proposal = result.proposal;
    addMessage("assistant", result.reply);
    showReview();
    statusKey = "restoredDraft";
  });
}

byId("language").addEventListener("change", event => {
  language = event.target.value === "en" ? "en" : "cs";
  try { localStorage.setItem("uceni_domacnosti.language", language); } catch {}
  applyLanguage();
});
byId("record-search").addEventListener("input", renderActive);
byId("add-record").addEventListener("click", () => openEditor(null));
byId("close-editor").addEventListener("click", () => byId("record-dialog").close());
byId("record-dialog").addEventListener("close", () => { editContext = null; });
byId("record-dialog").addEventListener("cancel", event => { if (busy) event.preventDefault(); });
byId("record-form").addEventListener("submit", event => {
  event.preventDefault();
  if (!byId("save-record").disabled) reviewRecord(editContext.id ? "update" : "create");
});
byId("remove-record").addEventListener("click", () => reviewRecord("delete"));
byId("choose-import").addEventListener("click", () => byId("import-file").click());
byId("import-file").addEventListener("change", async event => {
  const file = event.target.files[0];
  event.target.value = "";
  if (!file || busy || byId("choose-import").disabled) return;
  const base = proposalBase();
  await run("sending", async () => {
    let document;
    function fileError(key) {
      const error = new Error(words()[key]);
      error.status = 400;
      return error;
    }
    if (file.size > 512 * 1024) throw fileError("largeFile");
    try { document = JSON.parse(await file.text()); } catch { throw fileError("badFile"); }
    const body = {...base, document};
    if (new Blob([JSON.stringify(body)]).size > 512 * 1024) throw fileError("largeFile");
    const result = await request("import", body);
    state.proposal = result.proposal;
    statusKey = "restoredDraft";
    showReview();
  });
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
    const result = await request("chat", {text, ...proposalBase()});
    addMessage("user", text);
    addMessage("assistant", result.reply);
    input.value = "";
    // Load the message history and the currently confirmable proposal together.
    await refresh();
    statusKey = result.proposal ? "draftReady" : "";
    if (result.proposal) showReview();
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
