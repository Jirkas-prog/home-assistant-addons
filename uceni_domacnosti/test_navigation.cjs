// Development dependency: npm install --no-save --package-lock=false jsdom@26.1.0
const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const {JSDOM} = require("jsdom");

const source = name => readFileSync(path.join(__dirname,name),"utf8");
const sectionKey = "uceni_domacnosti.section";
const record = {id:"1".repeat(32),room:"Pracovna",name:"Čtení",phrase:"čtení v pracovně",on:["light_1"],off:[]};
const tick = () => new Promise(resolve=>setImmediate(resolve));

async function panel(t, {saved, hash="", records=[record], blockedStorage=false, locale}={}) {
  const dom=new JSDOM(source("index.html"),{url:"https://example.com/panel/"+hash,runScripts:"outside-only"});
  const win=dom.window;
  t.after(()=>win.close());
  const doc=win.document;
  const calls=[], scrolls=[];
  win.TextEncoder=TextEncoder;
  win.HTMLElement.prototype.scrollIntoView=function(){scrolls.push(this.id);};
  win.HTMLDialogElement.prototype.showModal=function(){this.open=true;};
  win.HTMLDialogElement.prototype.close=function(){
    this.open=false;
    setImmediate(()=>this.dispatchEvent(new win.Event("close")));
  };
  if(locale)win.localStorage.setItem("uceni_domacnosti.language",locale);
  if(saved)win.localStorage.setItem(sectionKey,saved);
  if(blockedStorage)Object.defineProperty(win,"localStorage",{get(){throw Error("Unavailable");}});
  const state={configured:true,revision:1,room:"Pracovna",active:{rules:records},history:[],records,lights:[{id:"light_1",name:"Lampa"}],messages:[],proposal:null};
  win.fetch=async (url,options)=>{
    const ep=url.split("/").pop();
    const body=options.body && JSON.parse(options.body);
    calls.push({ep,body,method:options.method});
    let data;
    if(ep==="state")data=state;
    else if(ep==="preview")data={matched:true,on:["light_1"],off:[],revision:1};
    else if(ep==="manual-backup")data={backup:null};
    else if(ep==="record"){
      state.proposal={id:"draft-1",base_revision:1,rules:[{...record,...body.record}],summary:"",restored_from:null};
      data={proposal:state.proposal,reply:"OK"};
    }
    else if(ep==="discard"){state.proposal=null;data=state;}
    else throw Error("Unexpected request");
    return {ok:true,status:200,json:async()=>structuredClone(data)};
  };
  for(const name of ["devices.js","database_download.js","app.js"])vm.runInContext(source(name),dom.getInternalVMContext());
  await tick();
  return {win,doc,calls,scrolls,by:id=>doc.getElementById(id),selected:()=>doc.querySelector('[role=tab][aria-selected=true]')};
}

test("the four tab stops restore only known sections and never change the address",async t=>{
  const fresh=await panel(t,{records:[]});
  const {by,win,selected,scrolls}=fresh;
  const tabNames=Array.from(fresh.doc.querySelectorAll("[role=tab]"),el=>el.textContent);
  assert.deepEqual(tabNames,["Povely","Naučit","Historie","Zálohy"]);
  assert.equal(selected().id,"tab-rule");
  assert.equal(by("command-search").hidden,true);
  assert.equal(by("test-card").hidden,true);
  assert.equal(by("add-record").textContent.trim(),"＋ Přidat povel");
  const address=win.location.href;
  by("active").querySelector("button").click();
  assert.equal(selected().id,"tab-chat");
  assert.equal(fresh.doc.activeElement,by("message"));
  by("tab-chat").dispatchEvent(new win.KeyboardEvent("keydown",{key:"End",bubbles:true}));
  assert.equal(selected().id,"tab-backup");
  assert.equal(fresh.doc.activeElement,by("tab-backup"));
  assert.equal(scrolls.at(-1),"panel-backup");
  assert.deepEqual(Array.from(fresh.doc.querySelectorAll("[role=tab]"),tab=>tab.tabIndex),[-1,-1,-1,0]);
  by("tab-backup").dispatchEvent(new win.KeyboardEvent("keydown",{key:"ArrowRight",bubbles:true}));
  assert.equal(selected().id,"tab-rule");
  assert.equal(scrolls.at(-1),"panel-rule");
  assert.equal(win.location.href,address);
  assert.equal(win.localStorage.getItem(sectionKey),"commands");
  assert.equal((await panel(t,{saved:"history"})).selected().id,"tab-history");
  assert.equal((await panel(t,{saved:"history",hash:"#teach"})).selected().id,"tab-chat");
  assert.equal((await panel(t,{saved:"untrusted text",hash:"#unknown"})).selected().id,"tab-rule");
  assert.equal((await panel(t,{blockedStorage:true})).selected().id,"tab-rule");
});

test("a saved command only runs preview and a linked device editor returns focus",async t=>{
  const {by,doc,calls,scrolls}=await panel(t);
  assert.equal(by("command-search").hidden,true);
  by("active").querySelector(".preview-button").click();
  await tick();
  assert.equal(by("command").value,record.phrase);
  assert.equal(doc.activeElement,by("test-card"));
  assert.equal(scrolls.at(-1),"test-card");
  assert.match(by("test-result").textContent,/Povel odpovídá/);
  assert.deepEqual(calls.map(c=>c.ep),["state","preview"]);
  assert.deepEqual(calls[1].body,{text:record.phrase});
  doc.querySelector(".device-catalog").open=true;
  const linked=doc.querySelector(".device-command");
  assert.equal(linked.textContent,"Upravit · Čtení");
  linked.click();
  assert.equal(by("record-dialog").open,true);
  assert.equal(by("record-name").value,record.name);
  by("close-editor").click();
  await tick();
  assert.equal(doc.activeElement,linked);
  const second={...record,id:"2".repeat(32),name:"Zhasnout"};
  const multiple=await panel(t,{records:[record,second]});
  assert.equal(multiple.by("command-search").hidden,false);
});

test("review retains focus after a native close event and stays reachable from Teach",async t=>{
  const {by,doc,calls,scrolls}=await panel(t);
  doc.querySelector(".device-catalog").open=true;
  doc.querySelector(".device-command").click();
  by("record-name").value="Nový název";
  by("record-form").dispatchEvent(new doc.defaultView.Event("submit",{bubbles:true,cancelable:true}));
  await tick();
  await tick();
  assert.equal(by("record-dialog").open,false);
  assert.equal(doc.activeElement,by("proposal-title"));
  by("tab-history").click();
  by("tab-chat").click();
  assert.equal(scrolls.at(-1),"panel-chat");
  assert.equal(by("review-chat").hidden,false);
  by("review-chat").click();
  assert.equal(doc.activeElement,by("proposal-title"));
  assert.deepEqual(calls.map(c=>c.ep),["state","record"]);
  by("proposal").querySelector("button:not(.primary)").click();
  await tick();
  assert.equal(by("review-chat").hidden,true);
  assert.equal(doc.activeElement,by("panel-chat").querySelector("h2"));
});

test("backup sections leave one primary action and retain controls after an export error",async t=>{
  const {by,win,doc}=await panel(t,{saved:"backups"});
  assert.equal(doc.querySelectorAll("#panel-backup button.primary").length,1);
  assert.equal(by("store-database").disabled,false);
  const sections=[...doc.querySelectorAll("#panel-backup details")];
  assert.equal(sections.length,3);
  assert.ok(sections.every(group=>!group.open && group.querySelector("summary").textContent));
  assert.equal(by("export").closest("details"),by("backup-records"));
  const group=by("backup-device");
  group.open=true;
  win.fetch=async()=>({status:403});
  by("prepare-database").click();
  await tick();
  assert.equal(group.open,true);
  assert.equal(by("prepare-database").textContent,"Zkusit znovu");
  assert.equal(by("prepare-database").disabled,false);
  assert.equal(by("download-database").closest("details"),group);
  by("language").value="en";
  by("language").dispatchEvent(new win.Event("change"));
  assert.equal(by("prepare-database").textContent,"Try again");
  assert.deepEqual([...doc.querySelectorAll("[role=tab]")].map(tab=>tab.textContent),["Commands","Teach","History","Backups"]);
});

test("the interface language survives reopening without translating or sending a command",async t=>{
  const first=await panel(t);
  const subtitle=panel=>panel.doc.querySelector('[data-i18n="subtitle"]').textContent;
  assert.match(subtitle(first),/pouze v češtině/);
  first.by("language").value="en";
  first.by("language").dispatchEvent(new first.win.Event("change"));
  const locale=first.win.localStorage.getItem("uceni_domacnosti.language");
  assert.equal(locale,"en");
  const second=await panel(t,{locale});
  assert.equal(second.doc.documentElement.lang,"en");
  assert.match(subtitle(second),/Czech only/);
  assert.ok(second.doc.body.textContent.includes(record.phrase));
  second.by("tab-history").click();
  assert.equal(second.selected().textContent.trim(),"History");
  for(const p of [first,second])assert.equal(p.calls.filter(c=>c.method==="POST").length,0);
});
