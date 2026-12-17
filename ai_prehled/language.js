"use strict";
const messages = {
  "Low balance":"Nízký zůstatek","Another limit has an unknown balance.":"Další limit je neznámý.",
  "No quota allocated":"Žádná přidělená kvóta",
  "Cloudflare has not reported Neuron usage.":"Cloudflare neposkytl údaj o čerpání v jednotkách Neurons.",
  "Connection cooling down":"Připojení čeká na obnovení",
  "Waiting for reset":"Čeká na obnovení","Temporary connection limit":"Dočasné omezení připojení",
  "Usage outside OmniRoute can reduce the balance. The estimate is an upper bound.":"Spotřeba mimo OmniRoute může zůstatek snížit. Odhad udává jeho horní mez.",
  "Dashboard sections":"Sekce přehledu","Models":"Modely","Usage":"Spotřeba","Accounts":"Účty",
  "Remaining quota":"Zbývající kvóta","Current limits by model and account":"Aktuální limity podle modelu a účtu",
  "Find a model":"Hledat model","Name, provider or account":"Název, poskytovatel nebo účet",
  "Quota status":"Stav kvóty","All statuses":"Všechny stavy","Quota remaining":"S rezervou","Exhausted quota":"Vyčerpaný limit",
  "Estimates":"Odhady","Unknown balance":"Neznámý zůstatek","Paused accounts":"Pozastavené účty","Provider":"Poskytovatel","All providers":"Všichni poskytovatelé",
  "Sort by":"Řazení","Quota coverage":"Podle dostupných údajů","Remaining percentage":"Podle zbývajících %","Model name":"Podle názvu",
  "Previous page":"Předchozí strana","Next page":"Další strana","Historical usage for the selected period":"Historická spotřeba ve vybraném období","Token history":"Historie tokenů",
  "Model limit":"Limit modelu","Shared account limit":"Sdílený limit účtu","Project limit":"Limit projektu","Scope unreported":"Rozsah neuveden",
  "Provider reading":"Měření poskytovatele","OmniRoute budget":"Rozpočet OmniRoute","Estimated from OmniRoute usage":"Odhad podle spotřeby v OmniRoute","Configured ceiling":"Nastavený strop","Source unreported":"Zdroj neuveden",
  "Measured":"Naměřeno","Upper estimate":"Horní odhad","Older reading":"Starší měření","Previous window":"Předchozí období","Ceiling only":"Pouze strop",
  "input tokens":"vstupních tokenů","credits":"kreditů","completions":"doplnění","per minute":"za minutu","per hour":"za hodinu","per day":"za den","per week":"za týden","per month":"za měsíc","per year":"za rok",
  "Input tokens per minute":"Vstupní tokeny za minutu","Credits":"Kredity","Tokens":"Tokeny","Requests":"Požadavky","Neurons per day":"Neurons za den","Units":"jednotek",
  "Model allowance":"Příděl modelu","Cooldown":"Dočasné omezení",
  "Balance unknown":"Zůstatek neznámý","Estimated at most {value} remaining":"Odhadem zbývá nejvýše {value}","Estimated below 1% remaining":"Odhadem zbývá méně než 1 %","Local estimate above 99.9% remaining":"Podle místního odhadu zbývá přes 99,9 %","{value} remaining":"Zbývá {value}","Remaining units":"Zbývá","Limit":"Limit",
  "Last reset":"Poslední obnova","Resets at":"Obnova","Last observed":"Naměřeno","Ceiling verified":"Strop ověřen",
  "No account association reported.":"U modelu zatím není znám přiřazený účet.","Unidentified account":"Neurčený účet",
  "Account association confirmed":"Přiřazení k účtu potvrzeno","Provider catalog · account access unconfirmed":"Katalog poskytovatele · přístup účtu nepotvrzen",
  "No quota reported for this account.":"U tohoto účtu není kvóta uvedena.","Other clients can use this project. The estimate is an upper bound.":"Stejný projekt mohou využívat další aplikace. Odhad udává horní mez zůstatku.",
  "Provider catalog":"Katalog poskytovatele","Account access unconfirmed":"Přístup účtu nepotvrzen","No quota reported":"Kvóta neuvedena",
  "No matching models. Change the filters or search.":"Žádný model neodpovídá. Změňte výběr nebo hledaný výraz.","No models reported yet.":"Zatím nebyly načteny žádné modely.",
  "Today": "Dnes",
  "This week": "Tento týden",
  "This month": "Tento měsíc",
  "This year": "Tento rok",
  "All time": "Celkem",
  "Text": "Textové",
  "Agentic": "Agentické",
  "Unclassified": "Neurčeno",
  "Requests per day": "Požadavky za den",
  "Requests per minute": "Požadavky za minutu",
  "Tokens per minute": "Tokeny za minutu",
  "Chat requests": "Požadavky chatu",
  "Code completions": "Doplnění kódu",
  "AI credits": "AI kredity",
  "Used": "Využito",
  "Percentage not reported": "Procento čerpání neuvedeno",
  "not reported": "neuvedeno",
  "Show ": "Zobrazit ",
  "Day": "Den",
  "Week": "Týden",
  "Month": "Měsíc",
  "Year": "Rok",
  "tokens": "tokenů",
  "No tokens recorded for this selection yet.": "Pro vybranou kombinaci zatím nejsou zaznamenané tokeny.",
  "Input and output tokens over time": "Vstupní a výstupní tokeny podle času",
  "Exact chart values": "Přesné hodnoty grafu",
  "Period": "Období",
  "Input": "Vstup",
  "Output": "Výstup",
  " configured accounts": " připojených účtů v konfiguraci",
  "All accounts": "Všechny účty",
  "active": "aktivní",
  "paused": "pozastavený",
  " tokens in this period": " tokenů ve zvoleném období",
  "Quota usage and reset time are unavailable.": "Využití limitu a obnova nejsou k dispozici.",
  "Last reported reset ": "Obnova podle posledního snímku ",
  "Resets ": "Obnova ",
  "Observed ": "Pozorováno ",
  "Provider statistics": "Statistiky u poskytovatele",
  "Project limits from Google AI Studio": "Limity projektu z Google AI Studia",
  "requests/min": "požadavků/min",
  "input tokens/min": "vstupních tokenů/min",
  "requests/day": "požadavků/den",
  "Verified on ": "Ověřeno dne ",
  "Next daily reset ": "Další denní obnova ",
  "Workers AI free allocation": "Bezplatný příděl Workers AI",
  "Neurons per day (Free and Paid plans)": "Neurons denně (tarify Free i Paid)",
  "Neuron usage is unavailable.": "Aktuální čerpání v jednotkách Neurons není k dispozici.",
  "Workers AI pricing": "Ceník Workers AI",
  "Live quota usage is unavailable.": "Aktuální čerpání kvóty není k dispozici.",
  "No accounts have been loaded yet.": "Dosud nebyl načten žádný účet.",
  "Through ": "Do ",
  "Updated ": "Aktualizováno ",
  "Last data · source unavailable ": "Poslední data · zdroj nedostupný ",
  "input": "vstupních",
  "output": "výstupních",
  "requests": "požadavků",
  "errors": "chyb",
  "Requests with incomplete telemetry: ": "Neúplná telemetrie u ",
  " requests": " požadavků",
  "OmniRoute history since ": "Historie OmniRoute od ",
  ". Weeks start on Monday. Unclassified requests have no recorded mode.": ". Týden začíná v pondělí. Neurčeno označuje běhy bez doloženého režimu.",
  "Waiting for the first OmniRoute record.": "Čeká se na první záznam z OmniRoute.",
  " requests · input ": " požadavků · vstup ",
  " / output ": " / výstup ",
  " · supports tools": " · podporuje nástroje",
  " · text calls only": " · pouze textové volání",
  "No model usage for this selection yet.": "V tomto výběru zatím není využití modelů.",
  "Agentic and text": "Agentické i textové",
  "Tool support unreported": "Podpora nástrojů neuvedena",
  "Start OpenCode in Paseo to load the catalog.": "Katalog se načte při spuštění OpenCode v Paseu.",
  "Time": "Čas",
  "Mode": "Režim",
  "Status": "Stav",
  "Error": "Chyba",
  "No requests in this selection.": "Žádné požadavky v tomto výběru.",
  " of ": " z ",
  "Unable to load statistics. Try Refresh.": "Přehled se nepodařilo načíst. Zkuste Obnovit.",
  "AI overview": "AI přehled",
  "Loading statistics…": "Načítání statistik…",
  "Refresh": "Obnovit",
  "Filters": "Filtry",
  "All modes": "Všechny režimy",
  "Account": "Účet",
  "Applications": "Aplikace",
  "Open chat": "Otevřít chat",
  "Task results": "Výsledky úloh",
  "Folder": "Složka",
  "Find in this folder": "Hledat v této složce",
  "Loading files…": "Načítání souborů…",
  "Chat replies": "Odpovědi chatu",
  "Close": "Zavřít",
  "Download file": "Stáhnout soubor",
  "Loading preview…": "Načítání náhledu…",
  "Preview shortened. Download the file for the full text.": "Náhled je zkrácený. Celý text najdete ve staženém souboru.",
  "File unavailable. Refresh the folder.": "Soubor se nepodařilo otevřít. Obnovte složku.",
  "No matching files or folders.": "Tomuto hledání neodpovídá žádný soubor ani složka.",
  "No Markdown or text files in this folder.": "Ve složce zatím nejsou žádné soubory Markdown ani TXT.",
  "Workspace folder unavailable. Check Paseo and refresh.": "Pracovní složka není dostupná. Zkontrolujte ji v Paseu a obnovte seznam.",
  "Manage connections": "Spravovat připojení",
  "Token usage by period": "Spotřeba tokenů podle období",
  "History through": "Historie k datu",
  "Back to today": "Zpět na dnešek",
  "Token usage": "Vývoj spotřeby",
  "Accounts and quotas": "Účty a kvóty",
  "Model usage": "Využití modelů",
  "Input + output": "Vstup + výstup",
  "Model catalog by tool support": "Katalog modelů podle podpory nástrojů",
  "Request history": "Historie požadavků",
  "Newer": "Novější",
  "Older": "Starší",
  "Language": "Jazyk",
  "Total": "Součet",
  "Requests with incomplete counts": "Požadavky s neúplnými údaji"
};
const languageKey = "ai_prehled.language";
let language = navigator.language.startsWith("cs") ? "cs" : "en";
const temporaryLanguage = typeof location !== "undefined" && new URLSearchParams(location.search).get("uiLang");
try {
  const saved = localStorage.getItem(languageKey);
  if (saved === "en" || saved === "cs") language = saved;
} catch {}
const temporary = temporaryLanguage === "cs" || temporaryLanguage === "en";
if (temporary) language = temporaryLanguage;
function pageLink(href) {
  if (!temporary) return href;
  const url = new URL(href, location.href);
  url.searchParams.set("uiLang", language);
  return url.href;
}
for (const link of document.querySelectorAll('a[href="./"],a[href="./results"]')) {
  if (temporary) link.href = pageLink(link.href);
}
const locale = language === "cs" ? "cs-CZ" : "en-GB";
const t = key => language === "cs" ? (messages[key] ?? key) : key;
document.documentElement.lang = language;
document.title = t("AI overview") + " · OmniRoute";
for (const node of document.querySelectorAll("[data-i18n]")) node.textContent = t(node.textContent);
for (const node of document.querySelectorAll("[data-i18n-label]")) node.setAttribute("aria-label", t(node.getAttribute("aria-label")));
for (const node of document.querySelectorAll("[data-i18n-placeholder]")) node.placeholder = t(node.placeholder);
const languageSelect = document.getElementById("language");
languageSelect.value = language;
languageSelect.onchange = () => {
  const url = new URL(location.href);
  try {
    localStorage.setItem(languageKey, languageSelect.value);
    url.searchParams.delete("uiLang");
  } catch {
    // In embedded browsers storage can be disabled. Keep the choice on internal links.
    url.searchParams.set("uiLang", languageSelect.value);
  }
  if (url.href === location.href) location.reload();
  else location.replace(url.href);
};
