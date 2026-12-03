"use strict";

const providerNames = {
  gemini:"Google Gemini", groq:"Groq", github:"GitHub Copilot", openrouter:"OpenRouter",
  "cloudflare-ai":"Cloudflare Workers AI", openai:"OpenAI", anthropic:"Anthropic",
};
const quotaScopes = {model:"Model limit", account:"Shared account limit", project:"Project limit"};
const quotaSources = {provider:"Provider reading", local_budget:"OmniRoute budget", local_usage:"Estimated from OmniRoute usage", configuration:"Configured ceiling"};
const quotaStates = {measured:"Measured", estimated:"Upper estimate", stale:"Older reading", expired:"Previous window", ceiling:"Ceiling only", unknown:"Unknown balance",cooldown:"Temporary connection limit"};
const quotaUnits = {requests:"requests", tokens:"tokens", input_tokens:"input tokens", credits:"credits", neurons:"Neurons", completions:"completions", usd:"USD",percent:"%",unknown:"Units"};
const quotaPeriods = {minute:"per minute", hour:"per hour", day:"per day", week:"per week", month:"per month", year:"per year"};
const quotaKinds = {rpm:"Requests per minute",tpm:"Tokens per minute",input_tpm:"Input tokens per minute",rpd:"Requests per day",
  free_daily:"Requests per day",free_rpm:"Requests per minute",chat:"Chat requests",completions:"Code completions",
  ai_credits:"AI credits",credits:"Credits",tokens:"Tokens",requests:"Requests",daily_neurons:"Neurons per day",neurons:"Neurons",
  model_quota:"Model allowance",model_limit:"Model limit",cooldown:"Cooldown"};
const quotaFilter = {search:"", state:"all", mode:"all", provider:"", sort:"coverage", page:0};
const expandedModels = new Set();
const modelPageSize = 20;
const quotaOrder = {remaining:0, exhausted:1, estimated:2, cooldown:3, unknown:4, paused:5};
const positiveNumber = n => typeof n === "number" && Number.isFinite(n) && n >= 0;
function percentage(q) {
  const p=q?.remaining_pct;
  if (!positiveNumber(p) || p>100) return null;
  if ([0,100].includes(p) && positiveNumber(q.remaining) && positiveNumber(q.limit) &&
      q.limit>0 && q.remaining>0 && q.remaining<q.limit) return 100*q.remaining/q.limit;
  if (positiveNumber(q.remaining) && (p===0)!==(q.remaining===0)) return null;
  return p;
}
const providerName = id => Object.hasOwn(providerNames,id) ? providerNames[id] : id;
const modelKey = model => JSON.stringify([model.provider,model.model]);
const modelMode = model => model.tools === 1 ? "agent" : model.tools === 0 ? "text" : "unknown";
const normalizedSearch = value => String(value || "").normalize("NFD").replace(/\p{M}/gu,"").toLocaleLowerCase(locale);
const modelNameOrder = new Intl.Collator(locale,{sensitivity:"base",numeric:true});

function quotaState(q, available) {
  if (!q) return "unknown";
  if(q.kind==="cooldown" && q.source==="local_budget"){
    const observed=timestamp(q.observed),reset=timestamp(q.reset),now=Date.now();
    if(reset<=now)return "expired";
    if(!available || !Number.isFinite(observed) || now-observed>300000 || observed>now+300000)return "stale";
    return reset>now?"cooldown":"unknown";
  }
  if (["measured","estimated"].includes(q.state)) {
    if (timestamp(q.reset) <= Date.now()) return "expired";
    if (!available) return "stale";
  }
  return Object.hasOwn(quotaStates,q.state) ? q.state : "unknown";
}

function metricName(q) {
  const kind = q.kind || "";
  if (Object.hasOwn(quotaKinds,kind)) return t(quotaKinds[kind]);
  const unit = t(quotaUnits[q.unit] || q.unit || "Units");
  return [unit, t(quotaPeriods[q.period] || "")].filter(Boolean).join(" ");
}

function percentText(p) {
  if (p > 0 && p < 1) return "< 1 %";
  if (p < 100 && p > 99.9) return "> " + numbers.format(99.9) + " %";
  return numbers.format(Math.round(p*10)/10) + " %";
}

function balanceText(q, state) {
  if (state==="ceiling" && q?.limit===0) return t("No quota allocated");
  if (state==="cooldown") return t("Connection cooling down");
  if (state !== "measured" && state !== "estimated") return t("Balance unknown");
  const p = percentage(q);
  if (p != null) {
    if (state === "estimated") {
      if (p>0 && p<1) return t("Estimated below 1% remaining");
      if (p>99.9 && p<100) return t("Local estimate above 99.9% remaining");
      return t("Estimated at most {value} remaining").replace("{value}",numbers.format(Math.ceil(p*10)/10)+" %");
    }
    return t("{value} remaining").replace("{value}",percentText(p));
  }
  if (!positiveNumber(q?.remaining)) return t("Balance unknown");
  const value = numbers.format(q.remaining) + " " + t(quotaUnits[q.unit] || q.unit || "Units");
  return t(state === "estimated" ? "Estimated at most {value} remaining" : "{value} remaining").replace("{value}",value);
}

function balanceState(q, reading) {
  if (reading==="ceiling" && q?.limit===0) return "exhausted";
  if (reading==="cooldown") return "cooldown";
  if (!["measured","estimated"].includes(reading)) return "unknown";
  const p = percentage(q);
  if (p == null && !positiveNumber(q.remaining)) return "unknown";
  if (positiveNumber(q.remaining) ? q.remaining === 0 : p === 0) return "exhausted";
  return reading === "estimated" ? "estimated" : "remaining";
}

function metricPriority(item) {
  // A cooldown blocks the connection even if its ordinary quotas are full.
  if (item.state === "cooldown") return -1;
  if (item.state === "exhausted") return 0;
  if (item.state !== "unknown") return percentage(item.q)!=null ? 1 : 2;
  return {ceiling:3,unknown:4,stale:5,expired:6}[item.reading] ?? 7;
}

function modelEntry(model, accounts, limits, available, wanted="all") {
  const connections = (model.accounts || []).map(ref => {
    const account = accounts.get(ref.id);
    const items = (ref.limit_ids || []).filter(id=>Object.hasOwn(limits,id)).map(id => {
      const q = limits[id], reading = quotaState(q,available);
      return {id,q,reading,state:balanceState(q,reading)};
    });
    items.sort((a,b)=>metricPriority(a)-metricPriority(b) || (percentage(a.q)??101)-(percentage(b.q)??101) ||
      Number(b.reading==="measured")-Number(a.reading==="measured") || Number(b.q.scope==="model")-Number(a.q.scope==="model"));
    return {account,ref,items,best:items[0],paused:account?.active===false || account?.active===0};
  });
  // Show a single identified limit on an eligible account. Balances with different
  // units, providers or shared scopes cannot be combined into one allowance.
  const active = connections.filter(c=>!c.paused);
  const eligible = active.length ? active : connections;
  const matches = eligible.filter(c=>(c.best?.state || "unknown") === wanted || wanted==="estimated" && c.best?.reading==="estimated");
  const choices = [...(matches.length ? matches : eligible)];
  const connectionOrder={remaining:0,estimated:1,exhausted:2,cooldown:3,unknown:4};
  choices.sort((a,b)=>(connectionOrder[a.best?.state||"unknown"]-connectionOrder[b.best?.state||"unknown"]) ||
    Number(b.ref.evidence==="account")-Number(a.ref.evidence==="account") ||
    (percentage(b.best?.q)??-1)-(percentage(a.best?.q)??-1));
  const selected = choices[0];
  const state = connections.length && !active.length ? "paused" : selected?.best?.state || "unknown";
  const statuses = new Set(active.map(c=>c.best?.state || "unknown"));
  if(active.some(c=>c.best?.reading==="estimated"))statuses.add("estimated");
  if (!statuses.size || state==="paused") statuses.add(state);
  return {model,connections,selected,state,statuses};
}

function quotaMeter(percent, style) {
  const meter = el("div",null,"quota-meter "+style);
  meter.setAttribute("aria-hidden","true");
  if (percent != null) {
    const fill = el("i"); fill.style.width = percent+"%"; meter.append(fill);
  } else meter.classList.add("unreported");
  return meter;
}

function limitDetail(item) {
  const {q,reading} = item;
  const block = el("div",null,"limit-detail");
  const scope = t(quotaScopes[q.scope] || "Scope unreported");
  const source = t(quotaSources[q.source] || "Source unreported");
  block.append(el("strong",metricName(q)),el("span",scope+" · "+source,"limit-origin"));
  const facts = [];
  if (item.state!=="unknown") facts.push(balanceText(q,reading));
  if (positiveNumber(q.remaining) && percentage(q)!=null && item.state!=="unknown")
    facts.push(t("Remaining units")+" "+numbers.format(q.remaining)+" "+t(quotaUnits[q.unit]||q.unit||"Units"));
  if (positiveNumber(q.limit)) facts.push(t("Limit")+" "+numbers.format(q.limit)+" "+t(quotaUnits[q.unit]||q.unit||"Units"));
  facts.push(t(quotaStates[reading]));
  if (q.reset!=null && Number.isFinite(timestamp(q.reset))) facts.push(t(reading==="stale"?"Last reported reset ":timestamp(q.reset)<=Date.now()?"Last reset":"Resets at").trim()+" "+dateTime(q.reset));
  if (q.observed!=null && Number.isFinite(timestamp(q.observed))) facts.push(t("Last observed")+" "+dateTime(q.observed));
  if (q.ceiling_observed && q.ceiling_observed!==q.observed) facts.push(t("Ceiling verified")+" "+String(q.ceiling_observed).slice(0,10));
  block.append(el("p",facts.join(" · ")));
  return block;
}

function modelDetail(entry) {
  const box = el("div",null,"model-detail");
  box.append(el("code",entry.model.model));
  if (!entry.connections.length) box.append(el("p",t("No account association reported.")));
  for (const c of entry.connections) {
    const section = el("section",null,"connection-detail");
    section.append(el("h3",c.account?.name || t("Unidentified account")));
    const proof = c.ref.evidence==="account" ? t("Account association confirmed") : t("Provider catalog · account access unconfirmed");
    section.append(el("p",proof+(c.paused?" · "+t("paused"):""),"evidence"));
    if (c.items.length) for (const item of c.items) section.append(limitDetail(item));
    else section.append(el("p",t("No quota reported for this account.")));
    if (c.items.some(i=>i.reading==="estimated" && i.q.source==="local_usage")) section.append(el("p",t("Usage outside OmniRoute can reduce the balance. The estimate is an upper bound."),"estimate-note"));
    box.append(section);
  }
  const linkUrl=consoles[entry.model.provider];
  if(typeof linkUrl==="string"){
    const link=el("a",t("Provider statistics"),"provider-console");
    link.href=linkUrl;link.rel="noopener noreferrer";link.target="_blank";box.append(link);
  }
  return box;
}

function modelRow(entry) {
  const {model,selected,state} = entry;
  const item = selected?.best, q = item?.q;
  const key = modelKey(model);
  const row = el("details",null,"quota-row");
  const summary = el("summary",null,"quota-row-summary");
  const left = el("div",null,"quota-model");
  const provider = providerName(model.provider);
  const providerLabel=el("span",provider,"quota-provider");
  if(Object.hasOwn(providerNames,model.provider))providerLabel.dataset.provider=model.provider;
  left.append(providerLabel,el("strong",model.name || model.model,"quota-name"));
  const meta = el("div",null,"quota-model-meta");
  meta.append(el("span",modes[modelMode(model)],"mode-pill "+modelMode(model)));
  if (entry.connections.length>1) meta.append(el("span",t("Accounts")+" "+numbers.format(entry.connections.length)));
  else if (!selected) meta.append(el("span",t("Provider catalog")));
  left.append(meta);
  const percent=["measured","estimated"].includes(item?.reading) && state!=="paused" ? percentage(q):null;
  const low=percent>0 && percent<=10;
  const value = el("div",null,"quota-value "+state+(low?" low-quota":""));
  const readout = state==="paused" ? t("Paused accounts") : balanceText(q,item?.reading);
  value.append(el("strong",readout),quotaMeter(percent,state));
  const context = [];
  if (low) context.push(t("Low balance"));
  if (q) {
    context.push(metricName(q),t(quotaScopes[q.scope]||"Scope unreported"));
    if (item.reading==="ceiling" && positiveNumber(q.limit)) context.push(t("Limit")+" "+fmt(q.limit)+" "+t(quotaUnits[q.unit]||q.unit||"Units"));
    context.push(t(q.source==="local_budget" && item.reading==="measured"?"OmniRoute budget":quotaStates[item.reading]));
  } else context.push(t("No quota reported"));
  if (selected?.account?.name) context.push(selected.account.name);
  value.append(el("span",context.join(" · "),"quota-context"));
  if (percent!=null && selected.items.some(other=>other!==item && other.state==="unknown" && other.q.kind!=="cooldown"))
    value.append(el("small",t("Another limit has an unknown balance."),"quota-reset"));
  if (q && timestamp(q.reset)>Date.now()) value.append(el("small",t(item.reading==="stale"?"Last reported reset ":"Resets at").trim()+" "+dateTime(q.reset),"quota-reset"));
  if (selected?.ref.evidence==="provider") value.append(el("small",t("Account access unconfirmed"),"quota-reset"));
  const chevron=el("span","⌄","quota-chevron");chevron.setAttribute("aria-hidden","true");
  summary.append(left,value,chevron);row.append(summary);
  if (expandedModels.has(key)){row.append(modelDetail(entry));row.open=true;}
  row.ontoggle=()=>{
    if (!row.isConnected) return;
    if (row.open) {
      expandedModels.add(key);
      if (!row.querySelector(".model-detail")) row.append(modelDetail(entry));
    } else expandedModels.delete(key);
  };
  summary.dataset.modelKey=key;
  return row;
}

function drawModelQuotas(data, available=data.available!==false) {
  const base=data.model_quotas || {}, models=base.models || [];
  const accounts=new Map((data.accounts||[]).map(account=>[account.id,account]));
  const provider=$("quota-provider");
  const providers=[...new Set(models.map(model=>model.provider))].sort((a,b)=>modelNameOrder.compare(providerName(a),providerName(b)));
  if (quotaFilter.provider && !providers.includes(quotaFilter.provider)) quotaFilter.provider="";
  provider.replaceChildren(new Option(t("All providers"),""),...providers.map(key=>new Option(providerName(key),key)));
  provider.value=quotaFilter.provider;
  const words=normalizedSearch(quotaFilter.search).trim().split(/\s+/).filter(Boolean);
  const rows=[];
  for(const model of models){
    if(quotaFilter.provider && model.provider!==quotaFilter.provider)continue;
    if(quotaFilter.mode!=="all" && modelMode(model)!==quotaFilter.mode)continue;
    if(words.length){
      const haystack=normalizedSearch([model.model,model.name,model.provider,providerName(model.provider),...(model.accounts||[]).map(ref=>accounts.get(ref.id)?.name)].join(" "));
      if(!words.every(word=>haystack.includes(word)))continue;
    }
    const entry=modelEntry(model,accounts,base.limits||{},available,quotaFilter.state);
    if(quotaFilter.state==="all" || entry.statuses.has(quotaFilter.state))rows.push(entry);
  }
  rows.sort((a,b)=>{
    if(quotaFilter.sort==="coverage" && a.state!==b.state)return quotaOrder[a.state]-quotaOrder[b.state];
    if(quotaFilter.sort==="coverage"){
      const evidence=e=>Number(e.selected?.ref.evidence==="account")*2+Number(e.selected?.best?.q.scope==="model");
      const delta=evidence(b)-evidence(a);if(delta)return delta;
    }
    if(quotaFilter.sort==="balance"){
      const balance=e=>e.state==="exhausted"?0 : ["measured","estimated"].includes(e.selected?.best?.reading) && e.state!=="paused" ? percentage(e.selected.best.q) ?? -1 : -1;
      const delta=balance(b)-balance(a);if(delta)return delta;
    }
    return modelNameOrder.compare(a.model.name || a.model.model,b.model.name || b.model.model) || modelNameOrder.compare(a.model.provider,b.model.provider);
  });
  const pages=Math.max(1,Math.ceil(rows.length/modelPageSize));
  quotaFilter.page=Math.max(0,Math.min(quotaFilter.page,pages-1));
  const start=quotaFilter.page*modelPageSize;
  const list=$("quota-list");
  const focused=document.activeElement?.dataset?.modelKey;
  list.replaceChildren(...rows.slice(start,start+modelPageSize).map(modelRow));
  if(focused)Array.from(list.querySelectorAll("summary")).find(summary=>summary.dataset.modelKey===focused)?.focus({preventScroll:true});
  if(!rows.length)list.append(empty(t(models.length?"No matching models. Change the filters or search.":"No models reported yet.")));
  $("quota-count").textContent=t("Models")+" · "+fmt(rows.length)+(rows.length!==models.length?" / "+fmt(models.length):"");
  $("quota-pager").hidden=pages===1;
  $("quota-position").textContent=(rows.length?fmt(start+1):"0")+"–"+fmt(Math.min(start+modelPageSize,rows.length))+t(" of ")+fmt(rows.length);
  $("quota-prev").disabled=quotaFilter.page===0;
  $("quota-next").disabled=quotaFilter.page>=pages-1;
}
