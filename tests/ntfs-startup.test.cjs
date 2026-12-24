// Run with node --test and jsdom. No live Supervisor or storage is involved.
const { readFileSync }=require("node:fs");
const path=require("node:path");
const test=require("node:test");
const assert=require("node:assert/strict");
const { JSDOM }=require("jsdom");
const read=file=>readFileSync(path.join(__dirname,"../ntfs_auto_repair/web",file),"utf8");
const packs=Object.fromEntries(["en","cs"].map(lang=>[lang,JSON.parse(read("shared/locales/"+lang+".json"))]));
const tick=()=>new Promise(resolve=>setImmediate(resolve));

async function open(t,language="en") {
  const dom=new JSDOM(read("index.html"),{url:"https://example.org/panel/#startup",runScripts:"outside-only",pretendToBeVisual:true});
  const w=dom.window, doc=w.document;
  t.after(()=>w.close());
  const $=selector=>doc.querySelector(selector);
  const state={
    disks:[
      {label:"A",device:"/dev/first",by_id:"/dev/id1",uuid:"ONE",selected:true,online:true},
      {label:"B",device:"/dev/second",uuid:"TWO",selected:true,online:false},
      {label:"C",device:"/dev/third",uuid:"THREE",selected:false,online:true}
    ],
    settings:{language,auto:true},events:[],revision:"rev1",
    startup:{apps:[
      {slug:"one",name:"Example <img> & Co",boot:"unknown",state:"started"},
      {slug:"two",name:"Second",boot:"manual",state:"stopped"}
    ],boot:"auto",available:true,statuses:{},rules:[]}
  };
  const writes=[];
  let poll;
  w.setInterval=fn=>{poll=fn;};
  w.fetch=async (target,options={})=>{
    const lang=target.match(/locales\/(cs|en)\.json$/)?.[1];
    if (options.method==="POST") {
      const body=JSON.parse(options.body);
      writes.push({target,body,headers:options.headers});
      if (target==="api/startup") {
        state.startup.rules=body.rules;
        state.revision="rev"+(writes.length+1);
      }
    }
    return {ok:true,json:async()=>structuredClone(lang?packs[lang]:target==="api/state"?state:{saved:true})};
  };
  w.eval(read("app.js"));
  await tick();
  return {state, $, writes, pack:packs[language], refresh:async()=>{poll();await tick();},
    add:slug=>{
      const select=$("#startup-app");
      select.value=slug;
      select.dispatchEvent(new w.Event("change"));
      $("#startup-add").click();
    }};
}

for (const language of ["cs","en"]) test(language+" startup rules use only selected volumes, preserve edits and flag independent boot",async t=>{
  const {state,$,writes,pack,refresh,add}=await open(t,language);
  assert.equal($("#view h1").textContent,pack.startup);
  assert.equal($("#startup-add").disabled,true);
  add("one");
  assert.equal($(".startup-rule").open,true);
  assert.equal($(".startup-rule summary strong").textContent,state.startup.apps[0].name);
  assert.equal($(".startup-editor img"),null);
  assert.equal($(".requirements").querySelectorAll("input").length,2);
  assert.equal($("#startup-save").disabled,true);
  $(".requirements input").click();
  state.startup.apps[0].state="stopped";
  await refresh();
  assert.equal($(".requirements input").checked,true);
  assert.equal($("#startup-app option[value=one]"),null);
  $(".requirements label:last-child input").click();
  assert.equal($("#startup-save").disabled,false);
  $("#startup-save").click();
  await tick();
  assert.equal(writes.length,1);
  assert.equal(writes[0].target,"api/startup");
  assert.equal(writes[0].headers["X-NTFS-Revision"],"rev1");
  assert.deepEqual(writes[0].body,{rules:[{slug:"one",disks:[["/dev/id1","ONE"],["/dev/second","TWO"]]}]});
  state.startup.apps[0].boot="auto";
  state.startup.statuses.one="next_boot";
  await refresh();
  assert.ok($(".startup-rule summary").textContent.includes(pack.startup_boot_conflict));
  $("nav [data-tab=overview]").click();
  assert.ok($(".startup-summary").textContent.includes(pack.startup_boot_conflict));
  $("nav [data-tab=disks]").click();
  assert.ok($(".disk-detail .switch").disabled);
  assert.ok($("#view").textContent.includes(pack.requiredDisk));
  $("nav [data-tab=startup]").click();
  state.startup.apps[0].boot="manual";
  await refresh();
  assert.ok($(".startup-rule summary").textContent.includes(pack.startup_next_boot));
  assert.equal(writes.length,1);
});

test("startup changes discard on conflict and stale rules can be removed while Supervisor is offline",async t=>{
  const {state,$,writes,pack,refresh,add}=await open(t);
  add("one");
  $(".requirements input").click();
  state.startup.rules=[{slug:"removed",disks:[["/dev/gone","GONE"]]}];
  state.revision="external";
  await refresh();
  assert.ok($("#notice").textContent.includes(pack.conflict));
  assert.equal($("#startup-save").disabled,true);
  assert.ok($(".startup-rule summary").textContent.includes(pack.startup_missing_app));
  state.startup.available=false;
  await refresh();
  assert.equal($("#startup-app"),null);
  $(".startup-rule .link").click();
  assert.ok($("#view").textContent.includes(pack.restoreStart));
  assert.equal($("#startup-save").disabled,false);
  $("#startup-save").click();
  await tick();
  assert.equal(writes.length,1);
  assert.equal(writes[0].headers["X-NTFS-Revision"],"external");
  assert.deepEqual(writes[0].body,{rules:[]});
});

for (const language of ["cs","en"]) test(language+" distinguishes a previous error from a failed start request",async t=>{
  const {state,$,writes,pack,refresh}=await open(t,language);
  state.startup.apps[1].state="error";
  state.startup.rules=[{slug:"two",disks:[["/dev/id1","ONE"]]}];
  state.revision="rev2";
  for (const code of ["checking","starting","failed","started"]) {
    if (code==="started") state.startup.apps[1].state="started";
    state.startup.statuses.two=code;
    await refresh();
    const summary=$(".startup-rule summary").textContent;
    assert.ok(summary.includes(pack["startup_"+code]));
    assert.equal(summary.includes(pack.startup_failed),code==="failed");
  }
  assert.equal(writes.length,0);
});

test("every reported startup outcome is localized and stale volume references can be replaced",async t=>{
  const {state,$,writes,pack,refresh}=await open(t);
  state.startup.rules=[{slug:"two",disks:[["/dev/gone","GONE"]]}];
  state.revision="rev2";
  for (const code of ["next_boot","waiting_disk","checking","blocked","paused","boot_conflict","missing_app",
    "supervisor_wait","starting","started","already_running","failed","boot_unknown","uncertain","own_boot",
    "unsupported","invalid_disk"]) {
    state.startup.statuses.two=code;
    await refresh();
    const key="startup_"+code;
    assert.ok(packs.cs[key] && packs.en[key] && packs.cs[key]!==packs.en[key]);
    assert.ok($(".startup-rule summary").textContent.includes(pack[key]));
  }
  $(".requirements input").click();
  assert.equal($("#startup-save").disabled,true);
  $(".requirements label:last-child input").click();
  assert.equal($("#startup-save").disabled,false);
  $("#startup-save").click();
  await tick();
  assert.deepEqual(writes[0].body,{rules:[{slug:"two",disks:[["/dev/id1","ONE"]]}]});
});
