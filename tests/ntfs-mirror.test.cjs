// Run with node --test and jsdom 26.x. Every HTTP response is synthetic.
const { readFileSync }=require("node:fs");
const path=require("node:path");
const test=require("node:test");
const assert=require("node:assert/strict");
const { JSDOM }=require("jsdom");
const read=file=>readFileSync(path.join(__dirname,"../ntfs_auto_repair/web",file),"utf8");
const tick=()=>new Promise(resolve=>setImmediate(resolve));
const packs=Object.fromEntries(["cs","en"].map(lang=>[lang,JSON.parse(read("shared/locales/"+lang+".json"))]));

async function open(t,language="en") {
  const dom=new JSDOM(read("index.html"),{url:"https://example.org/panel/#actions",
    runScripts:"outside-only",pretendToBeVisual:true});
  const w=dom.window,$=selector=>w.document.querySelector(selector);
  t.after(()=>w.close());
  const disks=[
    {device:"/dev/disk/by-id/example-first",uuid:"AABB001122334455",label:"One <img>",generation:"41",
      selected:true,online:true,mirror_auto:false},
    {device:"/dev/disk/by-id/example-second",uuid:"CCDD667788990011",label:"Two",generation:"42",
      selected:true,online:true,mirror_auto:false}
  ];
  const state={settings:{auto:true,language},disks,events:[],busy:false,deep:null,revision:"initial"};
  const writes=[];
  let poll;
  w.setInterval=fn=>{poll=fn;};
  const dialog=$("dialog");
  dialog.showModal=()=>{dialog.open=true;};
  dialog.close=()=>{dialog.open=false; dialog.dispatchEvent(new w.Event("close"));};
  w.fetch=async (target,options={})=>{
    const lang=target.match(/locales\/(cs|en)\.json$/)?.[1];
    if (lang || target==="api/state") return {ok:true,json:async()=>structuredClone(lang?packs[lang]:state)};
    const body=JSON.parse(options.body);
    writes.push({target,method:options.method,headers:structuredClone(options.headers),body});
    const disk=disks.find(d=>d.device===body.device && d.uuid===body.uuid);
    if (!disk || target!=="api/mirror") return {ok:false,status:409};
    disk.mirror_auto=body.enabled;
    state.revision="saved-"+writes.length;
    return {ok:true,json:async()=>({saved:true})};
  };
  w.eval(read("app.js"));
  await tick();
  return {state,disks,$,writes,dialog,pack:packs[language],refresh:async()=>{poll();await tick();},
    type:value=>{
      $("#mirror-uuid").value=value;
      $("#mirror-uuid").dispatchEvent(new w.Event("input"));
    }};
}

function expected(disk,enabled,revision) {
  const headers={"Content-Type":"application/json","X-NTFS-UI":"1","X-NTFS-Revision":revision};
  if (disk.online) headers["X-NTFS-Generation"]=disk.generation;
  return {target:"api/mirror",method:"POST",headers,
    body:{device:disk.device,uuid:disk.uuid,enabled,confirmation:enabled?disk.uuid:"",risk:enabled}};
}

for (const language of ["cs","en"]) {
  test(language+" mirror writes need explicit risk consent and the full UUID of the selected volume",async t=>{
    const {state,disks,$,writes,dialog,pack,refresh,type}=await open(t,language);
    const [first,other]=disks;
    assert.equal($("#mirror-auto").checked,false);
    assert.ok($(".mirror-option").textContent.includes(pack.mirrorImmediate));
    $("#mirror-auto").click();
    assert.equal(dialog.open,true);
    assert.equal(dialog.ownerDocument.activeElement.id,"cancel");
    assert.equal($("#mirror-auto").checked,false);
    assert.equal($("#warning").textContent,pack.mirrorWarning);
    assert.ok(dialog.textContent.includes(pack.mirrorRisk));
    assert.ok(dialog.textContent.includes(first.device));
    assert.equal($("dialog img"),null);
    type(first.uuid);
    assert.equal($("#confirm-mirror").disabled,true);
    $("#mirror-risk").click();
    assert.equal($("#confirm-mirror").disabled,false);
    $("#cancel").click();
    $("#mirror-auto").click();
    assert.equal($("#mirror-risk").checked,false);
    assert.equal($("#mirror-uuid").value,"");
    $("#mirror-risk").click();
    for (const wrong of ["",other.uuid,first.uuid.slice(1),first.uuid.toLowerCase(),first.uuid+" "]) {
      type(wrong);
      assert.equal($("#confirm-mirror").disabled,true);
      $("#confirm-mirror").click();
    }
    assert.equal(writes.length,0);
    disks.reverse();
    await refresh();
    type(first.uuid);
    $("#confirm-mirror").click();
    await tick();
    assert.deepEqual(writes,[expected(first,true,"initial")]);
    assert.equal($("#mirror-auto").checked,true);
    assert.equal(other.mirror_auto,false);
    assert.equal(state.settings.auto,true);
    $("#mirror-auto").click();
    await tick();
    assert.equal(dialog.open,false);
    assert.equal($("#mirror-auto").checked,false);
    assert.deepEqual(writes[1],expected(first,false,"saved-1"));
    assert.equal(writes.length,2);
  });

  test(language+" distinguishes extended, unsafe, verified and interrupted mirror results",async t=>{
    const {state,disks,$,writes,pack,refresh}=await open(t,language);
    const results=["mirror_extended","mirror_unsafe","mirror_restored","mirror_interrupted"];
    state.events=results.map(result=>({device:disks[0].device,label:disks[0].label,ts:1777777777,action:"auto",result}));
    state.settings.auto=false;
    await refresh();
    assert.ok($(".mirror-option").textContent.includes(pack.mirrorPaused));
    $("nav [data-tab=history]").click();
    const rows=$(".history").querySelectorAll(".result");
    assert.equal(rows.length,results.length);
    results.forEach((key,i)=>{
      assert.ok(pack[key]);
      assert.equal(rows[i].textContent,pack[key]);
      assert.ok(rows[i].classList.contains(["warn","bad","ok","bad"][i]));
    });
    assert.equal(writes.length,0);
  });
}

test("polling revokes a pending mirror approval on a stale revision, connection or busy state",async t=>{
  const {state,disks,$,writes,dialog,refresh,type}=await open(t);
  const disk=disks[0];
  for (const change of [()=>state.revision="updated",()=>disk.generation="43",()=>state.busy=true,
      ()=>disk.online=false,()=>disk.selected=false]) {
    state.busy=false;
    disk.online=disk.selected=true;
    await refresh();
    $("#mirror-auto").click();
    type(disk.uuid);
    $("#mirror-risk").click();
    const approve=$("#confirm-mirror");
    assert.equal(approve.disabled,false);
    change();
    await refresh();
    assert.equal(dialog.open,false);
    approve.click();
    assert.equal(writes.length,0);
  }
  disk.selected=true;
  delete disk.generation;
  await refresh();
  assert.equal($("#mirror-auto").disabled,true);
  disk.generation="44";
  disks.push({...disk,generation:"45"});
  await refresh();
  assert.equal($("#mirror-auto"),null);
  assert.equal(writes.length,0);
});

test("disconnected permissions can only be revoked, even when no volume is online",async t=>{
  const {disks,$,writes,refresh}=await open(t);
  const [first,other]=disks;
  first.mirror_auto=true;
  first.online=other.online=false;
  delete first.generation;
  await refresh();
  assert.equal($("#target"),null);
  assert.equal($("#mirror-auto"),null);
  assert.equal($("#mirror-disable-1"),null);
  const stale=$("#mirror-disable-0");
  first.online=true;
  first.generation="43";
  await refresh();
  stale.click();
  assert.equal(writes.length,0);
  first.online=false;
  await refresh();
  $("#mirror-disable-0").click();
  await tick();
  assert.deepEqual(writes,[expected(first,false,"initial")]);
  assert.equal(first.mirror_auto,false);
  assert.equal($("#mirror-disable-0"),null);
});
