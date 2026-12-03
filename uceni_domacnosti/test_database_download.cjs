const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = readFileSync(path.join(__dirname, "database_download.js"), "utf8");
const mime = "application/vnd.sqlite3";
const name = "naucit-domacnost-20260102-030405Z.sqlite";
const page = new Uint8Array(512);
page.set(new TextEncoder().encode("SQLite format 3\0"));
const headers = {"Content-Type":mime, "Content-Length":"512", "Content-Disposition":'attachment; filename="'+name+'"'};

function fixture(fetch) {
  const callbacks = {};
  const blobs = new Map();
  let number = 0;
  const elements = Array.from({length:4}, () => ({
    disabled:false,
    addEventListener(event, callback) { callbacks[event] = callback; },
    removeAttribute(key) { delete this[key]; },
  }));
  const [prepare, save, direct, status] = elements;
  direct.href = "https://example.com/ingress/example/api/database";
  const env = {
    AbortController, Blob, TextEncoder, fetch,
    URL:{
      createObjectURL(blob) { const url = "blob:local-"+(++number); blobs.set(url,blob); return url; },
      revokeObjectURL(url) { blobs.delete(url); },
    },
    window:{addEventListener(event, callback) { callbacks[event] = callback; }},
  };
  const bind = vm.runInNewContext(source+"\nbindDatabaseDownload", env);
  const words = () => Object.fromEntries(["databaseAction","fileFailed","fileHttp","fileInvalid","fileRetry","fileSave",
    "fileReady","filePreparing","fileDirect","fileCancel","fileCancelled"].map(key=>[key,key]));
  const control = bind(...elements,words,()=>"en");
  return {prepare,save,status,direct,blobs,click:callbacks.click,leave:callbacks.pagehide,control};
}

test("same-origin verified file is saved by an explicit link and released on exit", async () => {
  const ui = fixture(async (url,options) => {
    assert.equal(url,ui.direct.href);
    assert.equal(options.credentials,"same-origin");
    assert.equal(options.mode,"same-origin");
    assert.equal(options.redirect,"error");
    return new Response(page,{headers});
  });
  const promise=ui.click();
  assert.equal(ui.prepare.disabled,false);
  assert.equal(ui.prepare.textContent,"fileCancel");
  assert.equal(ui.save.hidden,true);
  await promise;
  assert.equal(ui.save.download,name);
  assert.equal(ui.save.textContent,"fileSave "+name);
  assert.match(ui.status.textContent,/fileReady.*512/);
  assert.equal(ui.blobs.get(ui.save.href).type,mime);
  assert.deepEqual(new Uint8Array(await ui.blobs.get(ui.save.href).arrayBuffer()),page);
  const first=ui.save.href;
  await ui.click();
  assert.equal(ui.blobs.has(first),false);
  assert.equal(ui.blobs.size,1);
  ui.leave();
  assert.equal(ui.blobs.size,0);
  assert.equal(ui.save.href,undefined);
  assert.equal(ui.save.hidden,true);
});

test("HTTP failures, login HTML, invalid or partial SQLite permit a visible retry", async () => {
  const corrupt = new Uint8Array(page);
  corrupt[15] = 88;
  for (const [response, label] of [
    [()=>new Response("secret error text",{status:403}),"fileHttp (HTTP 403)"],
    [()=>new Response("<html>sign in</html>",{headers:{"Content-Type":"text/html"}}),"fileInvalid"],
    [()=>new Response(corrupt,{headers}),"fileInvalid"],
    [()=>new Response(page.slice(0,200),{headers}),"fileInvalid"],
    [()=>new Response(page,{headers:{...headers,"Content-Length":"1024"}}),"fileInvalid"],
    [()=>Promise.reject(new Error("private diagnostic detail")),"fileFailed"],
  ]) {
    let first=true;
    const ui=fixture(()=>{if(first){first=false;return response();}return new Response(page,{headers});});
    await ui.click();
    assert.equal(ui.status.textContent,label);
    assert.equal(ui.prepare.textContent,"fileRetry");
    assert.equal(ui.prepare.disabled,false);
    assert.equal(ui.blobs.size,0);
    await ui.click();
    assert.equal(ui.save.download,name);
  }
});

test("large or lengthless transfers stay bounded and expose the direct download", async () => {
  for (const advertised of [true,false]) {
    const limit=16*1024*1024;
    const chunk=new Uint8Array(1024*1024);
    let reads=0;
    let request;
    const ui=fixture((url,options)=>{
      request=options;
      const meta=new Headers({"Content-Type":mime});
      if(advertised)meta.set("Content-Length",String(limit+1));
      return {status:200, headers:meta, body:{getReader:()=>({read:async()=>{
        assert.ok(reads++ < 17);
        return {value:chunk,done:false};
      }})}};
    });
    await ui.click();
    assert.equal(reads,advertised?0:17);
    assert.equal(ui.status.textContent,"fileDirect");
    assert.equal(request.signal.aborted,true);
    assert.equal(ui.blobs.size,0);
    assert.ok(ui.direct.href.endsWith("/api/database"));
  }
});

test("a superseded or abandoned response cannot publish a stale link or error", async () => {
  const waits=[];
  const ui=fixture((url,options)=>new Promise(resolve=>waits.push({resolve,signal:options.signal})));
  const first=ui.click();
  ui.click();
  assert.equal(ui.status.textContent,"fileCancelled");
  assert.equal(ui.prepare.textContent,"databaseAction");
  const second=ui.click();
  assert.equal(waits[0].signal.aborted,true);
  waits[1].resolve(new Response(page,{headers}));
  await second;
  waits[0].resolve(new Response("expired",{status:401}));
  await first;
  assert.equal(ui.save.download,name);
  assert.match(ui.status.textContent,/fileReady/);
  const third=ui.click();
  ui.control.clear();
  waits[2].resolve(new Response(page,{headers}));
  await third;
  assert.equal(ui.save.hidden,true);
  assert.equal(ui.status.textContent,"");
  assert.equal(ui.blobs.size,0);
});

test("manual copy is saved only by an explicit click, reviewed before replacing and restored after reload", async () => {
  const bind=vm.runInNewContext(source+"\nbindManualBackup");
  const requests=[];
  let saved=null, conflict=false;
  const request=async (path,body) => {
    assert.equal(path,"manual-backup");
    requests.push(body===undefined ? "GET" : body.previous);
    if(body!==undefined){
      if(conflict)throw Object.assign(new Error("private diagnostic detail"),{status:409});
      assert.equal(body.previous,saved?.id??null);
      saved={id:"test-copy-"+requests.length,created_at:"2026-01-02T03:04:05Z",size:32768,revision:7,records:2};
    }
    return {backup:saved};
  };
  function panel(){
    const elements=new Map();
    const byId=id=>{
      if(!elements.has(id))elements.set(id,{addEventListener(key,fn){this[key]=fn;}});
      return elements.get(id);
    };
    const labels=new Proxy({},{get:(target,key)=>key});
    const control=bind(byId,request,()=>labels,()=>"en");
    return {control,byId,button:byId("store-database")};
  }
  const ui=panel();
  await ui.control.refresh();
  assert.deepEqual(requests,["GET"]);
  assert.equal(ui.button.textContent,"storedCreate");
  assert.equal(ui.byId("stored-overwrite").hidden,true);
  const pending=ui.button.click();
  assert.equal(ui.button.disabled,true);
  await ui.button.click();
  await pending;
  assert.deepEqual(requests,["GET",null]);
  assert.equal(ui.byId("stored-status").textContent,"storedSuccess");
  assert.equal(ui.byId("stored-records").textContent,"2");
  assert.equal(ui.byId("stored-revision").textContent,"7");
  assert.match(ui.byId("stored-size").textContent,/32,768/);
  const reopened=panel();
  await reopened.control.refresh();
  assert.equal(reopened.byId("stored-overwrite").hidden,false);
  assert.equal(reopened.button.textContent,"storedUpdate");
  const id=saved.id;
  conflict=true;
  await reopened.button.click();
  assert.equal(requests.at(-1),id);
  assert.equal(reopened.byId("stored-status").textContent,"storedConflict");
  assert.equal(reopened.button.textContent,"storedRefresh");
  await reopened.button.click();
  assert.equal(requests.at(-1),"GET");
  assert.equal(reopened.byId("stored-overwrite").hidden,false);
});
