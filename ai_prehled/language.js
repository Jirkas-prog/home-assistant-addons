"use strict";
const messages = {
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
try {
  const saved = localStorage.getItem(languageKey);
  if (saved === "en" || saved === "cs") language = saved;
} catch {}
const locale = language === "cs" ? "cs-CZ" : "en-GB";
const t = key => language === "cs" ? (messages[key] ?? key) : key;
document.documentElement.lang = language;
document.title = t("AI overview") + " · OmniRoute";
for (const node of document.querySelectorAll("[data-i18n]")) node.textContent = t(node.textContent);
for (const node of document.querySelectorAll("[data-i18n-label]")) node.setAttribute("aria-label", t(node.getAttribute("aria-label")));
const languageSelect = document.getElementById("language");
languageSelect.value = language;
languageSelect.onchange = () => {
  try { localStorage.setItem(languageKey, languageSelect.value); } catch { return; }
  location.reload();
};
