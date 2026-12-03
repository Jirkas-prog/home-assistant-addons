"use strict";
const $=id=>document.getElementById(id);
const numbers=new Intl.NumberFormat(locale);
const clock=new Intl.DateTimeFormat(locale,{day:"numeric",month:"numeric",year:"numeric",hour:"2-digit",minute:"2-digit",timeZone:"Europe/Prague"});
const spans={day:t("Today"),week:t("This week"),month:t("This month"),year:t("This year"),all:t("All time")};
const modes={text:t("Text"),agent:t("Agentic"),unknown:t("Unclassified")};
const labels={free_daily:t("Requests per day"),free_rpm:t("Requests per minute"),rpm:t("Requests per minute"),tpm:t("Tokens per minute")};
const copilotLabels={chat:t("Chat requests"),completions:t("Code completions"),ai_credits:t("AI credits")};
const consoles={gemini:"https://aistudio.google.com/rate-limit",groq:"https://console.groq.com/settings/limits",openrouter:"https://openrouter.ai/workspaces/default/activity",github:"https://github.com/settings/copilot","cloudflare-ai":"https://dash.cloudflare.com/?to=/:account/ai/workers-ai"};
const state={span:"week",mode:"all",account:"",page:0,asof:""};
let generation=0,last=null,quotaSourceAvailable=false,currentView="quota-view";
const fmt=n=>numbers.format(n??0);
const amount=r=>(r?.input??0)+(r?.output??0);
function timestamp(v){if(v==null||v==="")return NaN;return new Date(typeof v==="number"&&v<1e12?v*1000:v).getTime()}
function dateTime(v){const ms=timestamp(v);return Number.isNaN(ms)?t("not reported"):clock.format(ms)}
function el(tag,txt,cls){const node=document.createElement(tag);if(txt!=null)node.textContent=txt;if(cls)node.className=cls;return node}
function empty(text){return el("p",text,"empty")}
function bar(n){const host=el("div",null,"bar");const fill=el("i");fill.style.width=Math.max(0,Math.min(100,n))+"%";host.append(fill);return host}
function totals(data){
  $("totals").replaceChildren(...Object.entries(spans).map(([id,title])=>{
    const b=el("button",null,"metric"); b.setAttribute("aria-pressed",String(state.span===id)); b.title=t("Show ")+title.toLowerCase();
    const dated={day:t("Day"),week:t("Week"),month:t("Month"),year:t("Year"),all:t("All time")};
    b.append(el("small",state.asof?dated[id]:title),el("strong",fmt(amount(data.totals[id]))),el("small",t("tokens")));
    b.onclick=()=>{state.span=id;state.page=0;refresh()};return b;
  }));
}
function table(headers,rows,left=[]){
  const t=el("table"),head=t.createTHead().insertRow();
  headers.forEach((s,i)=>{const a=el("th",s,left.includes(i)?"name":"");a.scope="col";head.append(a)});
  const body=t.createTBody();rows.forEach(row=>{const tr=body.insertRow();row.forEach((v,i)=>{tr.append(el("td",v,left.includes(i)?"name":""))})});return t;
}
function plot(data){
  const rows=data.series,host=$("chart");host.replaceChildren();
  if(!rows.length){host.append(empty(t("No tokens recorded for this selection yet.")));return}
  const canvas=el("canvas");canvas.setAttribute("aria-label",t("Input and output tokens over time"));canvas.setAttribute("role","img");host.append(canvas);
  const W=Math.max(200,host.clientWidth),H=175,ratio=window.devicePixelRatio||1;
  canvas.width=W*ratio;canvas.height=H*ratio;
  const ctx=canvas.getContext("2d");ctx.scale(ratio,ratio);
  const max=Math.max(1,...rows.map(amount)),left=44,top=10,bottom=145,dx=(W-left-7)/rows.length;
  ctx.font="11px system-ui";ctx.fillStyle="#aabdc7";ctx.textAlign="left";
  for(const frac of [0,.5,1]){
    const y=bottom-frac*(bottom-top);ctx.strokeStyle="#344550";ctx.beginPath();ctx.moveTo(left,y);ctx.lineTo(W,y);ctx.stroke();
    ctx.fillText(new Intl.NumberFormat(locale,{notation:"compact"}).format(max*frac),0,y+3);
  }
  rows.forEach((r,i)=>{
    const x=left+dx*(i+.1),w=Math.max(1,dx*.8),scale=(bottom-top)/max;
    ctx.fillStyle="#6ce3be";ctx.fillRect(x,bottom-r.input*scale,w,r.input*scale);
    ctx.fillStyle="#ffbf78";ctx.fillRect(x,bottom-(r.input+r.output)*scale,w,r.output*scale);
    if(i===0||i===rows.length-1||i%Math.max(1,Math.ceil(rows.length/Math.max(2,W/110)))===0){
      const label=state.span==="day"?r.period.slice(11,13)+" h":r.period;
      ctx.fillStyle="#aabdc7";ctx.textAlign=i===rows.length-1?"right":"left";ctx.fillText(label,i===rows.length-1?W-2:x,165);
    }
  });
  const detail=el("details");detail.append(el("summary",t("Exact chart values")));const scroll=el("div",null,"scroll");
  scroll.append(table([t("Period"),t("Input"),t("Output"),t("Total")],rows.map(r=>[r.period,fmt(r.input),fmt(r.output),fmt(amount(r))])));detail.append(scroll);host.append(detail);
}
function workersAllocation(quotas,now=new Date()){
  const section=el("section",null,"quota");
  section.append(el("h4",t("Workers AI free allocation")),el("div",fmt(10000)+" "+t("Neurons per day (Free and Paid plans)")));
  const neurons=quotas.filter(q=>["neurons","daily_neurons","neurons_daily","neurons_per_day"].includes(q.kind.toLowerCase()));
  if(!neurons.some(q=>q.pct!=null || q.used_count!=null))section.append(el("small",t("Cloudflare has not reported Neuron usage.")));
  const next=Date.UTC(now.getUTCFullYear(),now.getUTCMonth(),now.getUTCDate()+1);
  if(!neurons.some(q=>timestamp(q.reset)>now.getTime()) && !quotas.some(q=>timestamp(q.reset)===next)){
    section.append(el("small",t("Next daily reset ")+dateTime(next)+" · Europe/Prague"));
  }
  const link=el("a",t("Workers AI pricing"));link.href="https://developers.cloudflare.com/workers-ai/platform/pricing/";link.target="_blank";link.rel="noopener noreferrer";section.append(link);
  return section;
}
function accounts(data){
  $("accountCount").textContent=fmt(data.accounts.length)+t(" configured accounts");
  const list=$("account");const options=[new Option(t("All accounts"),""),...data.accounts.map(a=>new Option(a.name,a.id))];list.replaceChildren(...options);list.value=state.account;
  const cards=$("account-card-filter");
  cards.replaceChildren(new Option(t("All accounts"),""),...data.accounts.map(a=>new Option(a.name,a.id)));cards.value=state.account;
  const visible=data.accounts.filter(a=>!state.account||a.id===state.account);
  $("accounts").replaceChildren(...visible.map(a=>{
    const card=el("article",null,"account");card.append(el("h3",a.name),el("p",a.provider+" · "+(a.active?t("active"):t("paused"))),el("p",fmt(amount(a.usage))+t(" tokens in this period")));
    if(!a.quota.length && a.provider!=="cloudflare-ai")card.append(el("div",a.project_limits?.length?t("Live quota usage is unavailable."):t("Quota usage and reset time are unavailable."),"quota muted"));
    for(const q of a.quota){
      const row=el("div",null,"quota"),past=timestamp(q.reset)<=Date.now();
      const label=(a.provider==="github" && copilotLabels[q.kind]) || labels[q.kind] || q.kind;
      const stats=[label];
      if(q.source==="local_usage")stats.push(t("Estimated from OmniRoute usage"));
      if(q.used_count!=null){
        const counts=q.total_count==null?fmt(q.used_count):fmt(q.used_count)+" / "+fmt(q.total_count);
        stats.push(t("Used")+" "+counts);
      }
      stats.push(q.pct==null?t("Percentage not reported"):t("Used")+" "+percentText(q.pct));
      row.append(el("div",stats.join(" · ")));
      if(q.pct!=null)row.append(bar(q.pct));
      row.append(el("small",(past?t("Last reported reset "):t("Resets "))+dateTime(q.reset)),el("small",t("Observed ")+dateTime(q.observed)));card.append(row);
    }
    if(a.provider==="cloudflare-ai")card.append(workersAllocation(a.quota));
    if(a.project_limits?.length){
      const limits=el("section",null,"quota");
      limits.append(el("h4",t("Project limits from Google AI Studio")));
      for(const row of a.project_limits){
        const model=el("div",null,"project-limit");
        const values=[["rpm","requests/min"],["input_tpm","input tokens/min"],["rpd","requests/day"]]
          .filter(([key])=>positiveNumber(row[key])).map(([key,unit])=>fmt(row[key])+" "+t(unit));
        model.append(el("b",row.model),el("small",values.join(" · ") || t("not reported")),el("small",t("Verified on ")+row.observed));
        limits.append(model);
      }
      limits.append(el("small",t("Next daily reset ")+dateTime(a.project_daily_reset)));
      card.append(limits);
    }
    if(consoles[a.provider]){const link=el("a",t("Provider statistics"));link.href=consoles[a.provider];link.target="_blank";link.rel="noopener noreferrer";card.append(link)}
    return card;
  }));
  if(!visible.length)$("accounts").append(empty(t("No accounts have been loaded yet.")));
}
function render(data){
  last=data;quotaSourceAvailable=data.available!==false;const total=data.totals[state.span];totals(data);if(currentView==="usage-view")plot(data);accounts(data);
  drawModelQuotas(data,quotaSourceAvailable);
  $("range").textContent=(state.asof?t("Through ")+state.asof:spans[state.span])+" · Europe/Prague";
  $("status").textContent=(data.available?t("Updated "):t("Last data · source unavailable "))+dateTime(data.updated);
  $("summary").replaceChildren(...[[fmt(total.input),t("input")],[fmt(total.output),t("output")],[fmt(total.requests),t("requests")],[fmt(total.errors),t("errors")]].map(([n,s])=>{const item=el("span");item.append(el("strong",n),document.createTextNode(" "+s));return item}));
  if(total.incomplete)$("summary").append(el("span",t("Requests with incomplete counts")+" · "+fmt(total.incomplete)));
  $("coverage").textContent=data.first?t("OmniRoute history since ")+dateTime(data.first)+t(". Weeks start on Monday. Unclassified requests have no recorded mode."):t("Waiting for the first OmniRoute record.");
  const max=Math.max(1,...data.models.map(amount));$("models").replaceChildren(...data.models.map(r=>{
    const row=el("div",null,"model"),title=el("div",null,"modelHead");title.append(el("b",r.model),el("strong",fmt(amount(r))));
    row.append(title,bar(100*amount(r)/max),el("div",r.provider+" · "+(modes[r.mode]||r.mode)+" · "+fmt(r.requests)+t(" requests · input ")+fmt(r.input)+t(" / output ")+fmt(r.output)+(r.tools===1?t(" · supports tools"):r.tools===0?t(" · text calls only"):""),"modelMeta"));return row;
  }));
  if(!data.models.length)$("models").append(empty(t("No model usage for this selection yet.")));
  if ($("usage-catalog").open) renderUsageCatalog(data);
  $("history").replaceChildren(data.recent.length?table([t("Time"),"Model",t("Mode"),t("Input"),t("Output"),t("Status")],data.recent.map(r=>[dateTime(r.stamp),r.model,modes[r.mode],r.tin==null?"—":fmt(r.tin),r.tout==null?"—":fmt(r.tout),r.ok?"OK":t("Error")]),[1]):empty(t("No requests in this selection.")));
  const start=25*state.page;$("rows").textContent=data.recent.length?(start+1)+"–"+(start+data.recent.length)+t(" of ")+fmt(total.requests):"";
  $("prev").disabled=state.page===0;$("next").disabled=start+25>=total.requests;
}
function renderUsageCatalog(data){
  const catalog=$("catalog");catalog.replaceChildren();
  for(const [ability,label] of [[1,t("Agentic and text")],[0,t("Text")],[null,t("Tool support unreported")]]){
    const members=(data.catalog||[]).filter(r=>r.tools===ability);
    if(!members.length)continue;
    const section=el("section");section.append(el("h3",label+" · "+members.length));
    const list=el("ul");for(const r of members){const li=el("li",r.name);li.title=r.id;list.append(li)}section.append(list);catalog.append(section);
  }
  if(!data.catalog?.length)catalog.append(empty(t("Start OpenCode in Paseo to load the catalog.")));
}
$("usage-catalog").ontoggle=()=>{if(last && $("usage-catalog").open)renderUsageCatalog(last)};
async function refresh(){
  const rev=++generation;
  try{
    const res=await fetch("./api/report?"+new URLSearchParams(state),{cache:"no-store"});
    if(!res.ok)throw Error(String(res.status));const data=await res.json();
    if(rev===generation)render(data);
  }catch{if(rev===generation){
    $("status").textContent=t("Unable to load statistics. Try Refresh.");
    quotaSourceAvailable=false;
    if(last)drawModelQuotas(last,false);
  }}
}
const views=Array.from(document.querySelectorAll(".view-tabs [role=tab]"));
function changeView(tab,focus=false){
  currentView=tab.getAttribute("aria-controls");
  for(const item of views){
    const active=item===tab;
    item.setAttribute("aria-selected",String(active));item.tabIndex=active?0:-1;
    $(item.getAttribute("aria-controls")).hidden=!active;
  }
  if(focus)tab.focus();
  if(last && currentView==="usage-view")plot(last);
}
views.forEach((tab,i)=>{
  tab.onclick=()=>changeView(tab);
  tab.onkeydown=event=>{
    const next={Home:0,End:views.length-1,ArrowRight:(i+1)%views.length,ArrowLeft:(i+views.length-1)%views.length}[event.key];
    if(next!==undefined){event.preventDefault();changeView(views[next],true);}
  };
});
function refilter(){quotaFilter.page=0;if(last)drawModelQuotas(last,quotaSourceAvailable);}
$("quota-search").oninput=e=>{quotaFilter.search=e.target.value;refilter();};
for(const [id,key] of [["quota-filter","state"],["quota-provider","provider"],["quota-mode","mode"],["quota-sort","sort"]])
  $(id).onchange=e=>{quotaFilter[key]=e.target.value;refilter();};
function quotaPage(delta){if(last){quotaFilter.page+=delta;drawModelQuotas(last,quotaSourceAvailable);$("quota-count").scrollIntoView({block:"start"});}}
$("quota-prev").onclick=()=>quotaPage(-1);$("quota-next").onclick=()=>quotaPage(1);
$("account-card-filter").onchange=e=>{state.account=e.target.value;state.page=0;refresh();};
for(const id of ["mode","account"])$(id).onchange=e=>{state[id]=e.target.value;state.page=0;refresh()};
$("asof").max=new Intl.DateTimeFormat("sv-SE",{timeZone:"Europe/Prague",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date());
$("asof").onchange=e=>{if(!e.target.validity.valid)return;state.asof=e.target.value;state.page=0;$("today").hidden=!state.asof;refresh()};
$("today").onclick=()=>{$("asof").value="";$("asof").onchange({target:$("asof")})};
$("refresh").onclick=refresh;$("prev").onclick=()=>{state.page--;refresh()};$("next").onclick=()=>{state.page++;refresh()};
let resizeTimer;window.addEventListener("resize",()=>{clearTimeout(resizeTimer);resizeTimer=setTimeout(()=>{if(last && currentView==="usage-view")plot(last)},150)});
document.addEventListener("visibilitychange",()=>{if(!document.hidden)refresh()});
refresh();setInterval(()=>{if(!document.hidden)refresh()},60000);
