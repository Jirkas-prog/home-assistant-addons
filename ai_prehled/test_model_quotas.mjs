import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import test from "node:test";
import vm from "node:vm";

const source=name=>readFileSync(new URL(name,import.meta.url),"utf8");

function dashboard(language="en") {
  const element=()=>({children:[],dataset:{},style:{},classList:{add(){}},setAttribute(){},append(...nodes){this.children.push(...nodes)}});
  const document={documentElement:{},createElement:element,getElementById:()=>({}),querySelectorAll:()=>[],addEventListener(){}};
  const context=vm.createContext({document,navigator:{language},window:{addEventListener(){}},fetch:()=>new Promise(()=>{}),setInterval(){},URLSearchParams});
  for(const file of ["language.js","model-quotas.js","dashboard.js"])vm.runInContext(source(file),context);
  return context;
}

const past="2000-01-01T00:00:00Z",future="2100-01-01T00:00:00Z";
const metric=(state,remaining_pct,extra={})=>({state,remaining_pct,kind:"requests",unit:"requests",scope:"account",reset:future,...extra});
const accounts=new Map([["a",{name:"Account A",active:true}],["b",{name:"Account B",active:true}]]);
const model={name:"Example",provider:"example",model:"example/test",tools:1,accounts:[
  {id:"a",evidence:"account",limit_ids:["shared","window"]},{id:"b",evidence:"provider",limit_ids:["other"]},
]};

test("exact, estimated, missing and contradictory data retain their meaning in both languages",()=>{
  for(const lang of ["en","cs"]){
    const app=dashboard(lang);
    for (const q of [metric("unknown",null),metric("ceiling",null,{limit:10000}),metric("stale",99),metric("expired",100)]) {
      assert.doesNotMatch(app.balanceText(q,app.quotaState(q,true)),/[\d%]/);
    }
    assert.match(app.balanceText(metric("measured",0),"measured"),/0 %/);
    assert.match(app.balanceText(metric("measured",100),"measured"),/100 %/);
    assert.match(app.balanceText(metric("measured",0.0002),"measured"),/< 1 %/);
    assert.doesNotMatch(app.balanceText(metric("measured",99.999),"measured"),/100/);
    assert.match(app.balanceText(metric("estimated",78.31),"estimated"),lang==="cs"?/Odhadem.*78,4 %/:/Estimated.*78.4 %/);
    assert.match(app.balanceText(metric("estimated",99.999),"estimated"),/99[.,]9/);
    assert.equal(app.quotaState(metric("measured",100,{reset:past}),true),"expired");
    assert.equal(app.quotaState(metric("measured",100),false),"stale");
    const absolute=metric("measured",null,{remaining:81});
    assert.match(app.balanceText(absolute,"measured"),/81/);
    assert.doesNotMatch(app.balanceText(absolute,"measured"),/%/);
    assert.equal(app.percentage(metric("measured",100,{remaining:0})),null);
    assert.match(app.balanceText(metric("measured",0,{remaining:1,limit:10000}),"measured"),/< 1 %/);
    assert.doesNotMatch(app.balanceText(metric("measured",100,{remaining:9999,limit:10000}),"measured"),/100/);
  }
});

test("collapsed model row qualifies a full Copilot chat allowance and warns at ten percent",()=>{
  const single={...model,provider:"github",accounts:[model.accounts[0]]};
  const limits={shared:metric("measured",100,{kind:"chat"}),window:metric("unknown",null,{kind:"ai_credits"})};
  for(const lang of ["en","cs"]){
    const app=dashboard(lang);
    const value=()=>app.modelRow(app.modelEntry(single,accounts,limits,true)).children[0].children[1];
    const content=row=>row.children.map(c=>c.textContent||"").join(" ");
    const text=content(value());
    assert.match(text,/100 %/);
    assert.match(text,lang==="cs"?/Další limit je neznámý/:/Another limit has an unknown balance/);
    for (const [percent,state] of [[10,"measured"],[0.01,"estimated"]]){
      limits.shared=metric(state,percent,{kind:"chat"});
      const current=value();assert.match(current.className,/low-quota/);
      assert.match(content(current),lang==="cs"?/Nízký zůstatek/:/Low balance/);
      assert.match(content(current),state==="estimated"?(lang==="cs"?/Odhadem/:/Estimated/):(lang==="cs"?/Naměřeno/:/Measured/));
    }
    limits.shared=metric("measured",100,{kind:"chat"});
    assert.doesNotMatch(value().className,/low-quota/);
  }
});

test("separate accounts and dimensions keep the applicable value and state for the selected filter",()=>{
  const app=dashboard();
  const limits={shared:metric("measured",80),window:metric("measured",0,{scope:"model"}),other:metric("measured",33)};
  const entry=app.modelEntry(model,accounts,limits,true);
  assert.equal(entry.state,"remaining");
  assert.equal(entry.selected.ref.id,"b");
  assert.equal(entry.selected.best.q.remaining_pct,33);
  assert.equal(entry.selected.ref.evidence,"provider");
  assert.equal(entry.connections[0].items.length,2);
  const exhausted=app.modelEntry(model,accounts,limits,true,"exhausted");
  assert.equal(exhausted.state,"exhausted");
  assert.equal(exhausted.selected.ref.id,"a");
  assert.equal(exhausted.selected.best.q.remaining_pct,0);
  const disabled=new Map([...accounts].map(([id,a])=>[id,{...a,active:false}]));
  assert.equal(app.modelEntry(model,disabled,limits,true).state,"paused");
  assert.equal(app.modelEntry(model,accounts,limits,false).state,"unknown");
});

test("the tightest live window wins on each account, including upper estimates and cooldowns",()=>{
  const app=dashboard(), single={...model,accounts:[model.accounts[0]]};
  const limits={shared:metric("measured",2),window:metric("measured",100,{scope:"model"})};
  const entry=filter=>app.modelEntry(single,accounts,limits,true,filter);
  assert.equal(entry().selected.best.q.remaining_pct,2);
  limits.shared=metric("ceiling",null,{kind:"rpd",source:"configuration",remaining:0,limit:0});
  assert.equal(entry("exhausted").state,"exhausted");
  assert.equal(entry().selected.best.q.kind,"rpd");
  assert.equal(app.balanceText(limits.shared,entry().selected.best.reading),"No quota allocated");
  limits.shared=metric("estimated",1);
  assert.equal(entry().selected.best.reading,"estimated");
  limits.shared=metric("estimated",0);
  assert.equal(entry("exhausted").state,"exhausted");
  assert.equal(entry("estimated").statuses.has("estimated"),true);
  limits.shared=metric("unknown",null,{kind:"cooldown",source:"local_budget",observed:new Date().toISOString()});
  assert.equal(entry().state,"cooldown");
  assert.equal(app.balanceText(limits.shared,entry().selected.best.reading),"Connection cooling down");
  assert.equal(app.quotaState(limits.shared,false),"stale");
  assert.equal(app.quotaState({...limits.shared,observed:past},true),"stale");
  assert.equal(app.quotaState({...limits.shared,reset:past},true),"expired");
  const two={...limits,other:metric("estimated",35)};
  assert.equal(app.modelEntry(model,accounts,two,true).selected.ref.id,"b");
});

test("a blocked preference store preserves the locale, folder and fragment on both screens",()=>{
  function open(href, storage) {
    const select={}, link={href:new URL("./results",href).href};
    const document={documentElement:{},getElementById:()=>select,
      querySelectorAll:rule=>rule.startsWith("a[")?[link]:[]};
    const location={href,search:new URL(href).search,replace(value){this.href=value}};
    const ctx=vm.createContext({document,location,URL,URLSearchParams,navigator:{language:"en-GB"}});
    Object.defineProperty(ctx,"localStorage",{get(){if(!storage)throw Error("blocked");return storage}});
    vm.runInContext(source("language.js"),ctx);
    return {select,link,document,location,ctx};
  }
  const start="https://example.org/ingress/results?folder=A%26B#latest";
  const first=open(start);
  first.select.value="cs";
  first.select.onchange();
  const next=new URL(first.location.href);
  assert.equal(next.searchParams.get("folder"),"A&B");
  assert.equal(next.hash,"#latest");
  const second=open(next.href);
  assert.equal(second.document.documentElement.lang,"cs");
  assert.equal(new URL(second.link.href).searchParams.get("uiLang"),"cs");
  assert.equal(vm.runInContext('t("Task results")',second.ctx),"Výsledky úloh");
  second.select.value="en";
  second.select.onchange();
  assert.equal(open(second.location.href).document.documentElement.lang,"en");
  let value;
  const writable=open(next.href,{getItem(){return value},setItem(_,v){value=v}});
  writable.select.value="en";
  writable.select.onchange();
  assert.equal(value,"en");
  assert.equal(new URL(writable.location.href).searchParams.has("uiLang"),false);
  assert.equal(open(start+"?uiLang=constructor").select.value,"en");
});
