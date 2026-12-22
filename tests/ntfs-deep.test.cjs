// Run with node --test and jsdom 26.x. Every HTTP response is synthetic.
const { readFileSync }=require("node:fs");
const path=require("node:path");
const test=require("node:test");
const assert=require("node:assert/strict");
const { JSDOM }=require("jsdom");
const read=file=>readFileSync(path.join(__dirname,"../ntfs_auto_repair/web",file),"utf8");
const tick=()=>new Promise(resolve=>setImmediate(resolve));
const packs=Object.fromEntries(["cs","en"].map(lang=>[lang,JSON.parse(read("shared/locales/"+lang+".json"))]));

function report(disk,extra={}) {
  return {device:disk.by_id||disk.device,label:disk.label,uuid:disk.uuid,generation:disk.generation,
    ts:1777777777,entries:55,directories:6,errors:1,running:false,result:"deep_errors",can_repair:true,
    token:"private-ticket",examples:[{path:"/Data/<img src=x onerror=alert(1)> & a",kind:"sequence",
      record:123456,expected:0,actual:7}],...extra};
}

async function open(t,language="en",start) {
  const dom=new JSDOM(read("index.html"),{url:"https://example.org/panel/#actions",
    runScripts:"outside-only",pretendToBeVisual:true});
  const w=dom.window,$=selector=>w.document.querySelector(selector);
  t.after(()=>w.close());
  const disks=[
    {device:"/dev/first",by_id:"/dev/by-id/first",label:"One <img>",uuid:"AA10",generation:"41",online:true,selected:true},
    {device:"/dev/second",label:"Two",uuid:"BB20",generation:"42",online:true,selected:true}
  ];
  const state={settings:{auto:true,language},disks,events:[],busy:false,deep:null};
  if (start) start(state);
  const writes=[];
  let poll;
  w.setInterval=fn=>{poll=fn;};
  const dialog=$("dialog");
  dialog.showModal=()=>{dialog.open=true;};
  dialog.close=()=>{dialog.open=false;};
  w.fetch=async (target,options={})=>{
    const lang=target.match(/locales\/(cs|en)\.json$/)?.[1];
    if (lang || target==="api/state") return {ok:true,json:async()=>structuredClone(lang?packs[lang]:state)};
    const body=JSON.parse(options.body);
    writes.push({target,body,headers:options.headers,method:options.method});
    const kind=body.action==="deep"?"deep":"links";
    const disk=state.disks.find(d=>d.uuid===body.uuid);
    state.busy=true;
    state.deep=report(disk,{running:true,result:kind+"_running",errors:0,examples:[],token:null,can_repair:false});
    return {ok:true,status:202,json:async()=>({result:kind+"_started"})};
  };
  w.eval(read("app.js"));
  await tick();
  return {state,disks,$,writes,dialog,pack:packs[language],refresh:async()=>{poll();await tick();},
    change:(selector,value,type="change")=>{
      const el=$(selector);
      el.value=value;
      el.dispatchEvent(new w.Event(type));
    }};
}

for (const lang of ["cs","en"]) {
  test(lang+" deep scan runs only on request, preserves identity through polling and displays safe examples",async t=>{
    const {state,disks,$,writes,pack,refresh,change}=await open(t,lang);
    assert.equal($("#deep").textContent,pack.deep);
    assert.equal($("#check").textContent,pack.check);
    assert.equal($("#repair").textContent,pack.repair);
    assert.equal($(".deep-report"),null);
    const selected=$("#target").value;
    const first=disks[0];
    disks.reverse();
    await refresh();
    assert.equal($("#target").value,selected);
    assert.equal(writes.length,0);
    $("#deep").click();
    await tick();
    assert.equal(writes.length,1);
    assert.equal(writes[0].target,"api/action");
    assert.equal(writes[0].method,"POST");
    assert.equal(writes[0].headers["X-NTFS-Generation"],"41");
    assert.deepEqual(writes[0].body,{device:first.by_id,uuid:first.uuid,action:"deep"});
    assert.equal($("#notice").hidden,true);
    for (const selector of ["#check","#repair","#deep","#target"]) assert.equal($(selector).disabled,true);
    assert.ok($(".deep-report progress"));
    assert.ok($(".deep-report").textContent.includes(pack.deep_running));
    state.deep.entries=99;
    await refresh();
    assert.ok($(".deep-counts").textContent.includes("99"));
    assert.equal($("#target").value,selected);
    state.busy=false;
    state.deep=report(first);
    for (const kind of ["unreadable","index","unallocated","reference"])
      state.deep.examples.push({path:"/other",kind,record:4,expected:null,actual:null});
    state.deep.errors=5;
    state.deep.can_repair=false;
    await refresh();
    assert.equal($(".deep-report progress"),null);
    assert.equal($(".deep-report img"),null);
    assert.equal($("#repair-links"),null);
    const examples=$(".deep-examples").textContent;
    for (const item of state.deep.examples) {
      assert.ok(examples.includes(item.path));
      assert.ok(examples.includes(pack["deep_"+item.kind]));
    }
    for (const value of ["123456",pack.deepActual+" 7",pack.deepExpected+" 0"]) assert.ok(examples.includes(value));
    assert.ok(!examples.includes("null"));
    change("#target",$("#target").options[0].value);
    assert.ok($(".deep-report").textContent.includes(pack.deepOther));
    assert.ok($(".deep-report").textContent.includes(first.uuid));
    state.disks=[];
    await refresh();
    assert.equal($("#target"),null);
    assert.ok($(".deep-examples").textContent.includes("123456"));
    $("nav [data-tab=overview]").click();
    assert.ok($(".deep-summary").textContent.includes(pack.deep_errors));
    $(".deep-summary").click();
    assert.ok($(".deep-report"));
    assert.equal(writes.length,1);
  });

  test(lang+" verified reference repair needs a separate backup and exact UUID, then rechecks the disk",async t=>{
    const {state,disks,$,writes,pack,refresh,change,dialog}=await open(t,lang,s=>{s.deep=report(s.disks[0]);});
    assert.ok(!$("#view").textContent.includes(state.deep.token));
    $("#repair-links").click();
    assert.equal(dialog.open,true);
    assert.equal(dialog.ownerDocument.activeElement.id,"cancel");
    assert.equal($("#warning").textContent,pack.linksWarning);
    assert.equal($("#confirm-links").disabled,true);
    change("#links-uuid",disks[0].uuid,"input");
    assert.equal($("#confirm-links").disabled,true);
    $("#links-backup").click();
    assert.equal($("#confirm-links").disabled,false);
    $("#cancel").click();
    assert.equal(writes.length,0);
    $("#repair-links").click();
    assert.equal($("#links-uuid").value,"");
    assert.equal($("#links-backup").checked,false);
    $("#links-backup").click();
    change("#links-uuid",disks[1].uuid,"input");
    assert.equal($("#confirm-links").disabled,true);
    change("#links-uuid",disks[0].uuid,"input");
    await refresh();
    $("#confirm-links").click();
    await tick();
    assert.equal(writes.length,1);
    assert.equal(writes[0].target,"api/action");
    assert.equal(writes[0].headers["X-NTFS-Generation"],"41");
    assert.deepEqual(writes[0].body,{device:disks[0].by_id,uuid:"AA10",action:"repair_links",
      backup:true,confirmation:"AA10",token:"private-ticket"});
    assert.ok($(".deep-report").textContent.includes(pack.linksProgress));
    assert.equal($("#repair-links"),null);
    state.deep.result="links_repaired";
    state.deep.running=state.busy=false;
    await refresh();
    assert.ok($(".deep-report .result.ok").textContent.includes(pack.links_repaired));
    assert.equal($("#repair-links"),null);
  });
}

test("the latest report remains readable after reload, without permitting a different device or stale action",async t=>{
  const {state,disks,$,writes,refresh,pack}=await open(t,"en",s=>{
    s.deep=report(s.disks[1],{running:true,result:"deep_running",can_repair:false});
    s.busy=true;
  });
  assert.equal(JSON.parse($("#target").value)[1],disks[1].uuid);
  state.busy=false;
  state.deep=report(disks[1]);
  await refresh();
  const oldButton=$("#deep");
  disks[1].generation="43";
  await refresh();
  assert.equal($("#repair-links"),null);
  assert.ok($(".deep-report").textContent.includes(pack.deepOther));
  oldButton.click();
  assert.equal(writes.length,0);
  disks[1].uuid="DIFFERENT";
  await refresh();
  assert.equal($("#target").value,"");
  assert.equal($("#deep").disabled,true);
  assert.equal($("#repair-links"),null);
  assert.equal(writes.length,0);
});

test("verified repair fails closed on a stale report, disk change, or busy state, including in the dialog",async t=>{
  const {state,disks,$,writes,refresh,dialog}=await open(t,"en",s=>{s.deep=report(s.disks[0]);});
  for (const changes of [{can_repair:1},{can_repair:false},{token:" "},{token:null},{generation:"43"},
      {generation:undefined},{uuid:"BB20"},{device:"/dev/second"},{running:true}]) {
    state.deep=report(disks[0],changes);
    await refresh();
    assert.equal($("#repair-links"),null);
  }
  for (const change of [()=>state.deep.token="replacement",()=>state.busy=true,
      ()=>state.deep.can_repair=false,()=>disks[0].generation="44",()=>disks[0].online=false]) {
    state.busy=false;
    state.deep=report(disks[0]);
    await refresh();
    $("#repair-links").click();
    assert.equal(dialog.open,true);
    change();
    await refresh();
    assert.equal(dialog.open,false);
    assert.equal(writes.length,0);
  }
  disks[0].online=true;
  disks.push({...disks[0],generation:"45"});
  await refresh();
  assert.equal($("#target").value,"");
  assert.equal($("#deep").disabled,true);
  assert.equal($("#repair-links"),null);
});

test("scan and repair statuses and history are localized in both languages and stale examples disappear",async t=>{
  const {state,disks,$,writes,refresh}=await open(t);
  for (const language of ["cs","en"]) {
    state.settings.language=language;
    const pack=packs[language];
    for (const result of ["deep_clean","deep_errors","deep_incomplete","deep_interrupted","dirty","hibernated",
        "in_use","access","identity","offline","mirror_difference","check_error","links_failed","links_interrupted",
        "links_changed","links_repaired"]) {
      state.deep=report(disks[0],{result,errors:result==="deep_errors"?2:0,examples:[],can_repair:false});
      await refresh();
      assert.ok(pack[result]);
      assert.equal($(".deep-report .result").textContent,pack[result]);
      assert.equal($(".deep-examples"),null);
      if (result==="deep_errors") assert.ok($(".deep-report").textContent.includes(pack.deepNoExamples));
      assert.equal($("#repair-links"),null);
    }
    state.events=["deep","repair_links","check"].map((action,i)=>({action,label:"Demo",ts:1777777777,
      result:["deep_clean","links_repaired","clean"][i]}));
    await refresh();
    $("nav [data-tab=history]").click();
    for (const key of ["mode_deep","mode_repair_links","clean"]) assert.ok($(".history").textContent.includes(pack[key]));
    $("nav [data-tab=actions]").click();
  }
  assert.equal(writes.length,0);
});
