// Test the packaged HA image using Playwright. Run "node tests/reader.cjs".
const {chromium}=require('playwright');
const {spawn}=require('node:child_process');
const {once}=require('node:events');
const {randomUUID}=require('node:crypto');
const {createServer}=require('node:http');
const {createInterface}=require('node:readline');
const assert=require('node:assert/strict');
const path=require('node:path');
const prefix='/api/hassio_ingress/QA_reader-01/';
const folders=[['starter-rf',8],['starter-world',25]];
const total=folders.reduce((sum,[,count])=>sum+count,0);
const shell='<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">'+
  '<link rel="icon" href="data:,"><style>body{margin:0}iframe{display:block;width:100vw;height:100vh;border:0}</style>'+
  '<iframe id="ingress" src="'+prefix+'"></iframe>';

// No Docker ports or external networking. Pass requests to the Python process
// over pipes. The unmodified panel runs on 127.0.0.1 inside its network namespace.
function fixture(){
  const proc=spawn('docker',['run','--rm','--pull=never','-i','--network=none','--read-only',
    '--cap-drop=ALL','--security-opt=no-new-privileges','--tmpfs','/tmp:rw,noexec,size=32m',
    '--mount','type=bind,source='+path.join(__dirname,'reader_fixture.py')+',target=/fixture.py,readonly',
    '--entrypoint','python3',process.env.IK_QA_IMAGE||'local/install_knowledge-check:1.11.0','-B','/fixture.py'],
    {windowsHide:true,stdio:['pipe','pipe','inherit']});
  const pending=[];
  const stopped=once(proc,'exit');
  let ended=false;
  const fail=e=>{ended=true;for(const p of pending.splice(0))p.reject(e)};
  proc.on('error',fail);proc.stdin.on('error',fail);
  proc.on('exit',code=>fail(Error('Local fixture exited ('+code+')')));
  createInterface({input:proc.stdout}).on('line',line=>{
    const task=pending.shift();
    try{task.resolve(JSON.parse(line))}catch(e){task.reject(e)}
  });
  return {
    call:payload=>new Promise((resolve,reject)=>{
      if(ended)return reject(Error('Local fixture is unavailable'));
      pending.push({resolve,reject});proc.stdin.write(JSON.stringify(payload)+'\n');
    }),
    close:async()=>{if(!ended)proc.stdin.end(JSON.stringify({op:'close'})+'\n');const [code]=await stopped;assert.equal(code,0,'Fixture exit')}
  };
}

async function scenario(browser,qa,device,width,height){
  const user={mobile:'alex',desktop:'sam',small:'kim'}[device];
  const mobile=width<600,failures=[],calls=[],feeds=[],summaries=[],panels=[];
  const grade=device==='small'?'no':'yes',correct=grade==='yes'?1:0;
  const inspect=()=>qa.call({op:'inspect',user});
  const recalls=[],notes=[];
  let lostAcknowledgement=false;
  const empty=await inspect();assert.equal(empty.history.length,0);
  assert.equal(empty.state.articles.length,total);
  for(const [name,n] of folders)
    assert.equal(empty.state.articles.filter(a=>a.folder===name).length,n);
  const local=createServer(async(req,res)=>{
    try{
      assert.equal(req.headers.host,local.address().address+':'+local.address().port);
      if(req.url==='/_shell'){
        res.writeHead(200,{'content-type':'text/html; charset=utf-8'});res.end(shell);return;
      }
      assert.ok(req.url.startsWith(prefix)&&!req.url.includes('?'),'Request outside Ingress path');
      const path='/'+req.url.slice(prefix.length),body=[];
      for await(const part of req)body.push(part);
      const result=await qa.call({op:'request',user,method:req.method,path,headers:req.headers,
        body:Buffer.concat(body).toString('base64')});
      const data=Buffer.from(result.body,'base64');
      calls.push(path);
      if(result.status!==200)failures.push(path+' HTTP '+result.status);
      const headers=result.headers;
      assert.match(headers['cache-control'],/no-store/);
      if(path==='/'||path==='/reader/index.html'){
        const policy=headers['content-security-policy'];
        assert.match(policy,/script-src 'self';/);assert.match(policy,/frame-ancestors 'self'/);
        assert.match(policy,/connect-src 'self';/);
      }
      if(result.status===200){
        if(path==='/api/reader')feeds.push(JSON.parse(data));
        if(path==='/api/overview')panels.push(JSON.parse(data));
        if(path==='/api/summary')summaries.push(JSON.parse(data));
      }
      if(path==='/api/reader/feedback' && result.status===200){
        const bodyJson=JSON.parse(Buffer.concat(body)), reply=JSON.parse(data);
        assert.equal(bodyJson.feedback.id,reply.id);
        assert.equal(reply.ok,true);
        notes.push(bodyJson.feedback);
        if(device==='small' && notes.length===1){res.writeHead(200,headers);res.end();return}
      }
      if(path==='/api/events'&&device==='small'&&result.status===200){
        const recall=JSON.parse(Buffer.concat(body)).events.find(e=>e.kind==='recall');
        if(recall){
          recalls.push(recall.uid);
          if(!lostAcknowledgement){
            // SQLite has already committed the recall. Drop the acknowledgement body.
            lostAcknowledgement=true;
            res.writeHead(200,headers);res.end();return;
          }
        }
      }
      res.writeHead(result.status,headers);res.end(data);
    }catch(e){failures.push(e.message);res.writeHead(500);res.end()}
  });
  local.listen(0,'127.0.0.1');await once(local,'listening');
  const origin='http://127.0.0.1:'+local.address().port;
  const context=await browser.newContext({locale:mobile?'cs-CZ':'en-US',viewport:{width,height},isMobile:mobile,
    hasTouch:mobile,serviceWorkers:'block'});
  try{
    await context.route('**/*',route=>{
      const u=new URL(route.request().url());
      if(u.origin===origin&&!u.search&&(u.pathname==='/_shell'||u.pathname.startsWith(prefix)))return route.continue();
      failures.push('Request outside the local Ingress prefix');return route.abort();
    });
    await context.routeWebSocket('**/*',ws=>{failures.push('Unexpected WebSocket');return ws.close()});
    const page=await context.newPage();page.setDefaultTimeout(18000);
    page.on('pageerror',e=>failures.push(e.message));
    page.on('console',m=>{if(m.type()==='error')failures.push(m.text().slice(0,200))});
    page.on('dialog',d=>{failures.push('Unexpected dialog');return d.dismiss()});
    await page.addInitScript(()=>document.addEventListener('securitypolicyviolation',e=>
      console.error('CSP violation '+e.effectiveDirective)));
    const panel=page.frameLocator('#ingress'),reader=panel.frameLocator('#readerFrame');
    const outer=sel=>panel.locator(sel),inner=sel=>reader.locator(sel);
    const button=act=>inner((act.startsWith('page:')?'#nav button':'')+'[data-act="'+act+'"]');
    const press=act=>mobile?button(act).tap():button(act).click();
    const selected=async act=>assert.equal(await button(act).getAttribute('aria-pressed'),'true',act);
    const untilText=async(locator,text)=>{
      // Reader typography renders Unicode indices as accessible <sup>/<sub> runs.
      const display=text.replace(/[₀-₉ᵢₙₜ⁰¹²³⁴⁵⁶⁷⁸⁹⁻]/g,s=>s.normalize('NFKC'));
      await locator.filter({hasText:display}).waitFor();
      const original=await locator.evaluate(node=>{
        const copy=node.cloneNode(true);
        for(const tag of copy.querySelectorAll('sub,sup')){
          const [plain,glyph]=tag.tagName==='SUP'?['0123456789−','⁰¹²³⁴⁵⁶⁷⁸⁹⁻']:['0123456789int','₀₁₂₃₄₅₆₇₈₉ᵢₙₜ'];
          tag.textContent=Array.from(tag.textContent,ch=>glyph[plain.indexOf(ch)]||ch).join('');
        }
        return copy.textContent.trim();
      });
      assert.equal(original,text);
    };
    const title=art=>untilText(inner('#card #cardTitle'),art.title);
    const api=endpoint=>page.waitForResponse(r=>r.url()===origin+prefix+'api/'+endpoint&&r.status()===200);
    async function navigation(active,expectedLanguage){
      const {lang,tabs}=await inner('#nav').evaluate(nav=>({
        lang:nav.ownerDocument.documentElement.lang,
        tabs:Array.from(nav.querySelectorAll('button'),b=>({
          action:b.dataset.act,label:b.textContent.trim(),current:b.getAttribute('aria-current'),
          x:b.getBoundingClientRect().left,visible:b.getBoundingClientRect().width>0&&getComputedStyle(b).visibility==='visible'
        }))
      }));
      if(expectedLanguage)assert.equal(lang,expectedLanguage);
      const labels={cs:['Čtení','Feed','Knihovna','Přehled','Nastavení'],en:['Read','Feed','Library','Insights','Settings']};
      const order=['home','feed','library','stats','settings'];
      assert.deepEqual(tabs.map(b=>b.action),order.map(key=>'page:'+key));
      assert.deepEqual(tabs.map(b=>b.label),labels[lang]);
      assert.ok(tabs.every((b,i)=>b.visible&&(!i||b.x>tabs[i-1].x)),'Five tabs in left-to-right order');
      assert.deepEqual(tabs.map(b=>b.current),order.map(key=>key===active?'page':null));
    }
    const savedState=()=>outer('#saveState').filter({hasText:/^(Saved|Uloženo)$/}).waitFor();
    async function browse(){
      await inner('#main.browse .shelfCard').first().waitFor();
      await navigation('home');
      assert.equal(await inner('#cardTitle').count(),0,'The home page must not start reading');
    }
    async function enterFeed(){
      await press('page:feed');
      await inner('#card #cardTitle').waitFor();
      await navigation('feed',mobile?'cs':'en');
      assert.equal(await inner('html').getAttribute('data-reading-mode'),'scroll');
    }
    async function shelf(articles,feedArticle){
      await press('page:home');
      await browse();
      for(const back of ['backShelf','page:home']){
        const row=inner('#main.browse .shelf').first();
        const section=(await row.locator('h2').textContent()).trim();
        const tile=row.locator('.shelfCard').first();
        const label=await tile.getAttribute('aria-label');
        const article=articles.find(a=>label===a.title+' · '+a.topic);
        assert.ok(article,'A shelf card must identify a real article from the reader response');
        if(mobile)await tile.tap();else await tile.click();
        await title(article);await navigation('home');
        await untilText(inner('#head .sectionBack[data-act="backShelf"] span'),section);
        await savedState();
        const opened=await inspect();
        assert.equal(opened.state.last,article.id);
        assert.equal(opened.state.marks[article.id].seen,true);
        await press(back);
        await browse();
        await savedState();
        const returned=await inspect();
        assert.deepEqual(returned.history,opened.history,'Returning to shelves should not start another visit');
        assert.deepEqual(returned.state.marks,opened.state.marks);
      }
      await enterFeed();
      await title(feedArticle);
      assert.equal(await inner('.sectionBack').count(),0,'The full Feed keeps its own reading position');
    }
    async function login(){
      await outer('#users .person').first().waitFor();
      await outer('#readerSelect').selectOption({label:user});
      await outer('#invisible[aria-pressed=true]').waitFor();
      if (!panels.length) {
        // This isolated fixture has no daily scheduler. Seed a persisted order via Studio.
        await outer('.readerSummary .soft:not(.go)').click();
        await outer('#planRebuild:enabled').waitFor();
        await Promise.all([api('studio/plan'),outer('#planRebuild').click()]);
        await outer('#planRebuild:enabled').waitFor();
        await outer('#toolCancel').click();
      }
      await outer('#visible').click();
      await Promise.all([api('overview'),outer('[data-tab=overview]').click()]);
      await outer('#overview .metric').first().waitFor();
      assert.equal(panels.at(-1).mode,'session');
      assert.equal(panels.at(-1).invisible,false);
      assert.equal(panels.at(-1).account,user);
      assert.equal(await outer('#reader').textContent(),user);
      assert.equal(panels.at(-1).library.cards,total);
      assert.deepEqual(panels.at(-1).folders.map(f=>[f.name,f.cards]).sort(),folders);
    }
    async function open(){
      const before=await inspect();
      await Promise.all([api('reader'),outer('#openReader').click()]);
      await browse();
      const f=feeds.at(-1);
      assert.equal(f.account,user);assert.deepEqual(f.articles.map(a=>a.id).sort(),empty.state.articles.map(a=>a.id).sort());
      const imgs=await inner('html').evaluate(async el=>{
        await document.fonts.ready;
        const images=Array.from(el.querySelectorAll('img'));
        await Promise.all(images.map(i=>i.decode()));
        return images.map(i=>i.naturalWidth);
      });
      assert.ok(imgs.length>0&&imgs.every(n=>n>0));
      await savedState();
      const after=await inspect();
      assert.deepEqual(after.history,before.history,'Opening the reading homepage should not count a visit');
      assert.deepEqual(after.state.marks,before.state.marks,'The reading homepage may not change marks');
      assert.equal(after.state.last,before.state.last);
      assert.deepEqual(await inner('html').evaluate(()=>JSON.parse(window.Reader.marks())),f.marks);
      const overflow=await inner('html').evaluate(el=>Array.from(el.querySelectorAll('#shell,#main,#head,#card,#rail,#nav'))
        .filter(e=>e.scrollWidth>e.clientWidth+2).map(e=>e.id));
      assert.deepEqual(overflow,[]);
      assert.equal(await outer('#readerFrame').evaluate(e=>e.contentWindow.location.pathname),prefix+'reader/index.html');
      return f;
    }
    async function touchNext(){
      assert.equal(await inner('html').getAttribute('data-reading-mode'),'scroll');
      const cdp=await context.newCDPSession(page);
      const touch=(type,x,y)=>cdp.send('Input.dispatchTouchEvent',{type,
        touchPoints:x==null?[]:[{x:Math.round(x),y:Math.round(y),id:1}]});
      for(let attempt=0;attempt<5;attempt++){
        const card=inner('#card'),b=await card.boundingBox();
        const edge=await card.evaluate(e=>e.scrollHeight-e.clientHeight-e.scrollTop<3);
        assert.ok(b.y>=-1&&b.y+b.height<=height+1,'Reader cut off by an ancestor');
        const x=b.x+.35*b.width,y=b.y+.8*b.height;
        await touch('touchStart',x,y);
        for(let i=1;i<=9;i++)await touch('touchMove',x,y-.55*b.height*i/9);
        await page.waitForTimeout(140);
        if(edge)await inner('.neighbour[aria-hidden="true"]').waitFor();
        await touch('touchEnd');if(edge)return;
      }
      assert.fail('Could not scroll to the second card');
    }
    async function dashboard(fromButton){
      await Promise.all([api('overview'),fromButton?outer('#closeReader').click():press('dashboard')]);
      await outer('#readerFrame').waitFor({state:'hidden'});
      await outer('#report').waitFor();
      const progress=panels.at(-1).progress;
      assert.equal(progress.rated,1);assert.equal(progress.hearts,1);assert.equal(progress.attempts,1);
      assert.equal(progress.correct,correct);assert.ok(progress.opened>=2);
      await untilText(outer('#overview .metric.recall small'),mobile?
        `Uhádl ${correct} · Neuhádl ${1-correct}`:`Correct ${correct} · Incorrect ${1-correct}`);
      for(const [metric,value] of [['rated','1'],['saved','1'],['recall',correct?'100 %':'0 %']])
        await untilText(outer('#overview .metric.'+metric+' b'),value);
    }
    await page.goto(origin+'/_shell');
    await outer('#users .person').first().waitFor();
    assert.equal(await outer('#loading').isVisible(),false,'Studio still shows its loading status');
    async function authoring(){
      // All edits go to the short-lived QA directory inside the networkless container.
      const click=selector=>outer(selector).click();
      const fill=(selector,text)=>outer(selector).fill(text);
      const shot=async label=>{
        const current=await outer('html').evaluate(root=>{
          const modal=root.querySelector('dialog[open]');
          return Math.max(root.scrollWidth-root.clientWidth,modal?modal.scrollWidth-modal.clientWidth:0);
        });
        assert.ok(current<2,'Studio layout overflow in '+label+' by '+current+'px');
        if(process.env.IK_STUDIO_SHOTS)await page.screenshot({
          path:path.join(process.env.IK_STUDIO_SHOTS,'studio-'+label+'.png'),animations:'disabled'});
      };
      const submit=async endpoint=>{
        await Promise.all([api('studio/'+endpoint),click('#toolSubmit')]);
        await outer('#toolDialog').waitFor({state:'hidden'});
        await outer('#newCard').waitFor();
      };
      async function folder(name,kind,parent=''){
        await click(parent?'#newSubfolder':'#newFolder');await fill('#folderName',name);
        await outer('#folderKind').selectOption(kind);
        if(parent)assert.equal(await outer('#folderParent option:checked').textContent(),parent,'Subfolder parent preset');
        await submit('folders');
      }
      await outer('#users .person').first().waitFor();
      await outer('#readerSelect').selectOption({label:user});
      // Test a real external document and a granted starter branch independently.
      const pick=id=>outer('#content button[data-folder-id="'+id+'"]');
      const shortcut=id=>outer('#users button[data-open-folder="'+id+'"]').first();
      const names={rf:'Pokročilá RF technika',svet:'Svět a každodenní život',starter:'Ukázková knihovna',
        'starter-rf':'Rádiová technika','starter-world':'Zajímavosti ze světa'};
      await page.setViewportSize({width:1320,height:900});
      await shot('ucty');
      const savedState=await inspect();
      const accountEntry=outer('#users .person').filter({hasText:user});
      const branch=accountEntry.locator('button[data-open-folder="starter-rf"]');
      await branch.click();
      await outer('#renameSource').waitFor();
      await outer('#newFolder').waitFor();
      assert.equal(await outer('#newCard').isVisible(),false);
      assert.equal(await outer('#importCards').isVisible(),false);
      for(const [id,title] of Object.entries(names)) {
        await pick(id).waitFor({state:'attached'});
        assert.ok((await pick(id).textContent()).includes(title),'Unexpected name for '+id);
      }
      const search=outer('#folderSearch');
      await search.fill('pokrocila');
      await pick('rf').waitFor();assert.equal(await pick('svet').isVisible(),false);
      await search.fill('nic-nenalezeno');
      await outer('#newFolder').waitFor();await outer('#renameSource').waitFor();
      await click('[data-tab=users]');await shortcut('rf').click();
      await outer('#renameSource').waitFor();
      assert.equal(await search.inputValue(),'');
      assert.equal(await pick('rf').getAttribute('aria-pressed'),'true');
      await shot('slozky');
      await page.setViewportSize({width:390,height:844});
      await pick('rf').click();
      await shot('sdilena-mobil');
      async function changeAlias(id,name,revision) {
        await click('#renameSource');
        if(!revision)assert.equal(await outer('#folderName').inputValue(),names[id]);
        if(name)await fill('#folderName',name);
        else {await click('#resetSourceName');assert.equal(await outer('#folderName').inputValue(),'');}
        const [response]=await Promise.all([api('studio/folders'),click('#toolSubmit')]);
        assert.deepEqual(response.request().postDataJSON(),{op:'rename',id,name,revision});
        const data=await response.json(), folder=data.folders.find(f=>f.id===id);
        assert.equal(data.id,id);assert.equal(folder.revision,revision+1);
        assert.equal(folder.alias,name);assert.equal(folder.name,name||id);
        await outer('#toolDialog').waitFor({state:'hidden'});
        await pick(id).filter({hasText:name||names[id]}).waitFor();
      }
      await changeAlias('rf','Přijímače a měření',0);
      // The folder detail links directly to the chosen reader's permissions.
      const membership=outer('#content .readerAccess').filter({hasText:user});
      for(const grant of [true,false]){
        await membership.click();
        const permission=outer('#folderOptions [value=rf]');
        assert.equal(await permission.isChecked(),!grant);
        assert.equal(await outer('#userName').inputValue(),user);
        await permission.setChecked(grant);
        await Promise.all([api('studio/users'),click('#saveUser')]);
        await outer('#userDialog').waitFor({state:'hidden'});
        await membership.waitFor();
        assert.equal(await pick('rf').getAttribute('aria-pressed'),'true');
        const items=(await inspect()).state.articles;
        assert.equal(items.length,total+(grant?1:0));
        assert.equal(items.some(a=>a.folder==='rf'),grant);
        assert.equal(items.some(a=>a.folder==='svet'),false);
        if(grant){
          assert.match(await membership.textContent(),/Přímý přístup/);
          await shot('pristupy');
        }
      }
      await click('[data-tab=users]');
      assert.match(await shortcut('rf').textContent(),/Přijímače a měření/);
      await branch.click();await changeAlias('starter-rf','Rádiové obvody',0);
      await page.reload();await branch.waitFor();
      assert.match(await branch.textContent(),/Rádiové obvody/);
      await branch.click();await click('#renameSource');await click('#resetSourceName');
      await click('#toolCancel');
      assert.match(await pick('starter-rf').textContent(),/Rádiové obvody/);
      await changeAlias('starter-rf','',1);
      await pick('rf').click();await changeAlias('rf','',1);
      const afterRename=await inspect();
      assert.deepEqual(afterRename.state.marks,savedState.state.marks,'Renaming changed reader marks');
      assert.deepEqual(afterRename.history,savedState.history,'Renaming wrote a reading event');
      assert.deepEqual(afterRename.state.articles.map(a=>a.id).sort(),savedState.state.articles.map(a=>a.id).sort());
      assert.equal(afterRename.state.articles.length,total,'An ungranted external source became readable');
      await folder('Přírodní vědy','fun');
      await click('#newCard');
      const article={topic:'Optika',title:'Když slunce zapadá',summary:'Proč bývá obloha u obzoru červená?',
        body:'Světlo při západu urazí v atmosféře delší dráhu. Kratší vlnové délky se přitom více rozptýlí.',
        question:'Která část viditelného spektra se na molekulách vzduchu rozptyluje výrazněji?',answer:'Modrá. Má kratší vlnovou délku než červená.'};
      for(const [key,value] of Object.entries(article))await fill('#card-'+key,value);
      await submit('cards');
      await untilText(outer('.authorEntry strong'),article.title);
      await click('.authorEntry');await fill('#card-title','Barvy zapadajícího slunce');await submit('cards');
      await untilText(outer('.authorEntry strong'),'Barvy zapadajícího slunce');
      await folder('Optika','study','Přírodní vědy');
      await click('#newCard');
      await fill('#card-question','Kolik barev má monochromatické světlo?');
      await fill('#card-answer','Jedinou. Odpovídá jedné vlnové délce.');
      await fill('#cardTags','světlo, spektrum');
      await submit('cards');
      assert.doesNotMatch(await outer('.authorEntry').innerText(),/Jedinou/);
      await click('#importCards');await click('#promptBuilder summary');
      await fill('#promptTopic','Geometrická optika');await fill('#promptCount','8');
      const before=calls.length;
      await click('#makePrompt');
      const text=await outer('#promptText').inputValue();
      assert.match(text,/8 .*Geometrická optika/);
      assert.equal(JSON.parse(text.split('\n').at(-1)).version,1);
      assert.equal(calls.length,before,'Writing a prompt must stay local');
      await shot('zadani');
      await click('#promptBuilder summary');
      await outer('#importFormat').selectOption('csv');
      await fill('#importText','Otázka,Odpověď\nJakou jednotku má optická mohutnost?,Dioptrii.\nCo měříme v nanometrech u monochromatického světla?,Vlnovou délku.');
      await Promise.all([api('studio/import'),click('#toolSubmit')]);
      await outer('.importSample').first().waitFor();
      assert.equal(await outer('.importSample').count(),2);
      assert.match(await outer('.importSample').first().innerText(),/Dioptrii/);
      assert.equal(await outer('.authorEntry').count(),1,'Preview may not insert new cards');
      await shot('import');await submit('import');
      assert.equal(await outer('.authorEntry').count(),3);
      await click('#importCards');
      await outer('#importFormat').selectOption('tsv');
      await outer('#importFile').setInputFiles({name:'ukazka.tsv',mimeType:'text/tab-separated-values',
        buffer:Buffer.from('Front\tBack\nJakou jednotku má optická mohutnost?\tDioptrii.\nJaká čočka soustředí rovnoběžné paprsky?\tSpojka.')});
      await Promise.all([api('studio/import'),click('#toolSubmit')]);
      await outer('.importSample').waitFor();
      assert.match(await outer('.importSummary').innerText(),/1.*1/s);
      await submit('import');assert.equal(await outer('.authorEntry').count(),4);
      await page.setViewportSize({width:1420,height:980});
      await search.fill('prirodni');
      assert.ok(await outer('#content [data-folder-id]').filter({hasText:'Optika'}).isVisible(),
        'An owned subfolder must match a query for its parent');
      await search.fill('');
      await search.blur();
      await outer('html').evaluate(e=>e.ownerDocument.defaultView.scrollTo({top:0,behavior:'instant'}));
      await shot('obsah');
      await click('#newSubfolder');
      assert.equal(await outer('#folderParent option:checked').textContent(),'Přírodní vědy / Optika');
      assert.equal(await outer('#folderKind').inputValue(),'study');
      await click('#toolCancel');
      if(process.env.IK_STUDY_SAMPLE) {
        await folder('Přijímače','study');
        await click('#importCards');await outer('#importFile').setInputFiles(path.resolve(process.env.IK_STUDY_SAMPLE));
        await Promise.all([api('studio/import'),click('#toolSubmit')]);
        await outer('.importSample').first().waitFor();
        assert.equal(await outer('.importSample').count(),12);
        await shot('ukazka-rf');
        await click('#toolCancel');
        assert.equal(await outer('.authorEntry').count(),0,'Cancelling must discard the preview');
        await outer('#content [data-folder-id]').filter({hasText:'Optika'}).click();
        await outer('.authorEntry').first().waitFor();
      }
      await click('[data-tab=users]');
      const edit=accountEntry.locator('button.soft:not([data-open-folder])');
      await edit.click();
      const box=name=>outer('#folderOptions label').filter({hasText:name}).locator('input');
      const parent=box('Přírodní vědy'),child=box('Optika');
      assert.ok(await box(names['starter-rf']).isChecked());
      assert.ok(await box(names['starter-world']).isChecked());
      await child.check();await parent.check();
      assert.ok(await child.isChecked()&&await child.isDisabled());
      await shot('opravneni');
      await click('#saveUser');await outer('#userDialog').waitFor({state:'hidden'});
      await edit.click();await parent.uncheck();
      assert.ok(await child.isChecked()&&await child.isEnabled(),'An explicit child must survive a saved parent grant');
      await click('#cancel');
      const openPlan=async()=>{
        await click('.readerSummary .soft:not(.go)');
        await outer('#planRebuild:enabled').waitFor();
      };
      const savePlan=async()=>{
        const [response]=await Promise.all([api('studio/plan'),click('#toolSubmit')]);
        await outer('#toolForm[aria-busy=false] #planRebuild:enabled').waitFor({state:'attached'});
        const {account,settings}=response.request().postDataJSON();
        assert.equal(account,user);
        const plan=await response.json();
        assert.equal(Object.keys(plan.settings).length,6);
        assert.equal(settings.mix.active,plan.mix.active);
        const active=settings.mix.profiles.find(p=>p.id===settings.mix.active);
        for(const field of ['roles','interval','learning','keepFavorites','limit'])
          assert.deepEqual(settings[field],active[field],'Active profile mismatch on '+field);
        return plan;
      };
      await openPlan();
      const profile=outer('#planProfile');
      assert.equal(await profile.inputValue(),'default');
      assert.equal(await outer('#planRename').count(),0);
      await outer('#planLearning').check();await fill('#planInterval','2');await fill('#planLimit','8');
      await fill('#planTime','05:40');
      await click('#planTabFolders');
      const row=name=>outer('.planRow').filter({hasText:name});
      const optics=row('Optika'), radio=row('Rádiová technika'), world=row('Zajímavosti ze světa');
      assert.equal(await optics.locator('select').inputValue(),'study');
      await radio.locator('.planPin').click();
      const original=await savePlan();
      assert.equal(original.mix.profiles[0].name,'');
      assert.deepEqual(original.mix.profiles[0].pins,['starter-rf']);
      assert.deepEqual(original.progress['starter-rf'].total,8);
      assert.equal(original.progress['starter-world'].total,25);
      assert.equal(original.progress['starter-rf'].correct+original.progress['starter-world'].correct,
        Object.values(original.answers).filter(a=>a==='yes').length);
      assert.match(await radio.locator('.planCounts').textContent(),/Uhádl .*Neuhádl/);
      await click('#planTabSelection');
      await shot('plan');
      const beforeProfiles=calls.filter(path=>path==='/api/studio/plan').length;
      await click('#planCopy');await fill('#planName','Default');await click('#planApplyName');
      await outer('#toolIssue').waitFor();
      await fill('#planName','Samostatné cvičení');await click('#planApplyName');
      const custom=await profile.inputValue();
      assert.notEqual(custom,'default');
      await click('#planRename');await fill('#planName','Laboratoř');await click('#planApplyName');
      await outer('#planMode').selectOption('weighted');
      await fill('#planLimit','5');
      assert.equal(await outer('#planInterval').isVisible(),false);
      await click('#planTabFolders');
      const group=outer('.planRow');
      for(const weight of await group.locator('input[type=number]').all())await weight.fill('0');
      await outer('.planGroups .notice').waitFor();
      await radio.locator('input').fill('30');
      await world.locator('input').fill('10');
      await optics.locator('input').fill('10');
      await optics.locator('.planPin').click();
      await world.locator('select').selectOption('off');
      await world.locator('.planPin').click();
      assert.equal(await world.locator('input').isDisabled(),true);
      assert.match(await radio.locator('.planShare').textContent(),/75\s*%/);
      assert.match(await optics.locator('.planShare').textContent(),/25\s*%/);
      assert.equal(calls.filter(path=>path==='/api/studio/plan').length,beforeProfiles,'Editing a draft sent a request');
      const weighted=await savePlan();
      const variant=weighted.mix.profiles.find(p=>p.id===custom);
      assert.deepEqual(weighted.mix.profiles[0],original.mix.profiles[0]);
      assert.equal(variant.name,'Laboratoř');
      assert.ok(variant.weighted);
      const lessonFolder=weighted.folders.find(f=>f.name==='Optika').id;
      assert.deepEqual(variant.pins,['starter-rf',lessonFolder,'starter-world']);
      assert.equal(variant.weights[lessonFolder],10);
      assert.equal(variant.weights['starter-rf'],30);
      const cards=(await inspect()).state.articles;
      const folderOf=id=>cards.find(a=>a.id===id).folder;
      assert.equal(weighted.order.slice(0,4).filter(id=>folderOf(id)==='starter-rf').length,3);
      assert.ok(weighted.order.every(id=>['starter-rf',lessonFolder].includes(folderOf(id))));
      await shot('vahy');
      await page.setViewportSize({width:360,height:780});
      await shot('vahy-mobil');
      await click('#planTabSelection');
      await shot('profil-mobil');
      // Unsaved edits, including deletion of a custom profile, must be discarded on Cancel.
      await click('#planRename');await click('#planDrop');await click('#planConfirmDrop');
      assert.equal(await profile.inputValue(),'default');
      await click('#toolCancel');
      await openPlan();
      assert.equal(await profile.inputValue(),custom);
      await click('#toolCancel');
      // Simulate a topic paused by the phone, then resume it from Studio.
      const pause={...weighted.mix,snoozed:{RF:Date.now()+7*86400000}};
      const seed=await qa.call({op:'request',user,path:'/api/studio/plan',method:'POST',
        headers:{'content-type':'application/json'},body:Buffer.from(JSON.stringify({
          account:user,settings:{...weighted.settings,mix:pause}})).toString('base64')});
      assert.equal(seed.status,200);
      await openPlan();await click('#planTabSnoozed');
      const paused=outer('.planPause').filter({hasText:'RF'});
      await paused.waitFor();await shot('odlozena');
      await paused.locator('button').click();
      await click('#planTabSelection');
      await profile.selectOption('default');
      assert.equal(await outer('#planTime').inputValue(),'05:40');
      assert.equal(await outer('#planLimit').inputValue(),'8');
      assert.equal(await outer('#planInterval').inputValue(),'2');
      const resumed=await savePlan();
      assert.deepEqual(resumed.mix.snoozed,{});
      assert.equal(resumed.mix.active,'default');
      assert.deepEqual(resumed.mix.profiles[1],variant);
      await Promise.all([api('studio/plan'),click('#planRebuild')]);
      await outer('#planRebuild:enabled').waitFor();
      assert.equal(await outer('#planTime').inputValue(),'05:40');
      await click('#toolCancel');
      await page.setViewportSize({width:1280,height:840});
      await Promise.all([api('reader'),click('#openReader')]);await browse();
      const {articles,personalization:plan}=feeds.at(-1);
      assert.equal(plan.settings.interval,2);assert.equal(plan.settings.limit,8);
      assert.equal(articles.filter(a=>a.type==='study').length,4);
      const lesson=articles.find(a=>a.id===plan.order[2]);assert.equal(lesson.type,'study');
      const bridgePlan=()=>inner('body').evaluate(()=>JSON.parse(window.Reader.feed()).personalization);
      assert.deepEqual(await bridgePlan(),plan);
      assert.deepEqual(plan.mix,resumed.mix);
      await press('page:feed');
      assert.equal(await inner('#quickProfile').count(),0);
      assert.equal(await button('openPin:0').count(),1);
      await press('folderPlan');await press('folderTab:profiles');
      assert.equal(await inner('.profileRow').count(),2);
      assert.equal(await button('newProfile').count(),0);
      assert.equal(await button('saveFolders').count(),0);
      await press('folderTab:topics');assert.equal(await inner('#pauseList button').count(),0);
      await press('folderTab:progress');
      assert.equal(await inner('.folderProgress').count(),plan.folders.length);
      await press('close');
      for(const id of plan.order.slice(0,2)) {
        const card=articles.find(a=>a.id===id);
        await title(card);
        await inner('#cardTitle').press('ArrowRight');
      }
      await untilText(inner('#cardTitle'),lesson.question);
      assert.ok(!(await inner('#card').innerText()).includes(lesson.answer),'Question face exposed its answer');
      await press('turnStudy');await untilText(inner('#solution .solution'),lesson.answer);
      await press('close');
      await press('page:settings');await press('editPlan');await inner('#planInterval').waitFor();
      assert.ok(await inner('#planInterval').isDisabled());
      assert.equal(await button('savePlan').count(),0);
      assert.equal(await inner('body').evaluate(()=>window.Reader.savePlan('{}')),false);
      assert.equal(calls.filter(p=>p==='/api/preferences').length,0);
      await Promise.all([api('reader'),click('#visible')]);await browse();
      await press('page:settings');await press('editPlan');
      await inner('#planLimit').selectOption('9');
      const [savedPrefs]=await Promise.all([api('preferences'),api('reader'),press('savePlan')]);
      const updatedSettings=savedPrefs.request().postDataJSON().settings;
      assert.deepEqual(updatedSettings.mix.profiles[1],variant);
      assert.equal(updatedSettings.mix.profiles[0].limit,9);
      assert.equal(Object.keys(updatedSettings).length,7);
      await inner('#planLimit').waitFor({state:'hidden'});
      assert.equal(feeds.at(-1).personalization.settings.limit,9);
      assert.equal(calls.filter(p=>p==='/api/preferences').length,1);
      await press('page:feed');
      const quick=inner('#quickProfile');
      assert.equal(await quick.inputValue(),'default');
      await Promise.all([api('preferences'),api('reader'),quick.selectOption(custom)]);
      await inner('#folderManager').waitFor({state:'hidden'});
      assert.equal(await quick.inputValue(),custom);
      assert.equal((await bridgePlan()).settings.limit,5);
      assert.equal(await inner('#feedQuick .openPin').count(),3);
      await inner('#toast').waitFor({state:'hidden'});
      await shot('ctecka-profil');
      // Pins bypass automatic selection only within the reader's granted library.
      await press('openPin:2');
      await inner('#head .sectionBack').waitFor();
      assert.equal(await inner('#card').evaluate(()=>current().folder),'starter-world');
      await inner('#head .sectionBack').click();
      await press('folderPlan');await press('folderTab:topics');
      const rf=inner('.topicPause:has(strong:text-is("RF"))');
      await rf.locator('[data-act$=".7"]').click();
      await Promise.all([api('preferences'),api('reader'),press('saveFolders')]);
      await inner('#folderManager').waitFor({state:'hidden'});
      const pausedPlan=await bridgePlan();
      assert.ok(pausedPlan.mix.snoozed.RF>Date.now());
      assert.equal(pausedPlan.mix.active,custom);
      assert.ok(pausedPlan.order.length && pausedPlan.order.every(id=>folderOf(id)===lessonFolder));
      assert.equal(calls.filter(p=>p==='/api/preferences').length,3);
      await click('#closeReader');await outer('#readerFrame').waitFor({state:'hidden'});
      assert.deepEqual(failures,[]);
      console.log('Studio passed: external names, search, alias reset and grants, manual article and card, local prompt, CSV/TSV preview + commit, nested grants, plan refresh, profiles, weights, pins, pauses, progress, read-only and visible preferences.');
    }

    if(process.argv.includes('--studio-only')){await authoring();return;}
    await login();assert.equal(panels[0].progress.opened,0);
    await untilText(outer('#overview .metric.recall small'),'Uhádl 0 · Neuhádl 0');
    const shot=async what=>{
      if(what==='quiz')await inner('#toast').waitFor({state:'hidden'});
      if(what==='quiz'||what==='reader')await savedState();
      if(process.env.IK_SHOTS)await page.screenshot({path:path.join(process.env.IK_SHOTS,'ha-web-'+device+'-'+what+'.png'),animations:'disabled'});
    };
    if(!mobile)await outer('#lang').click();
    await shot('dashboard');
    const initial=await open();
    const [first,second]=initial.personalization.order.slice(0,2).map(id=>initial.articles.find(a=>a.id===id));
    await shot('home');
    await enterFeed();
    await title(first);await shot('reader');
    if(mobile)await touchNext();
    else{
      const frame=await outer('#readerFrame').boundingBox(),card=await inner('#card').boundingBox();
      const x=frame.x+frame.width-30,y=frame.y+frame.height*.45;
      assert.ok(x>card.x+card.width,'Wheel input must be to the right of the centered card');
      await page.mouse.move(x,y);await page.mouse.wheel(0,320);
    }
    await title(second);await navigation('feed');
    await press('react:heart');await selected('react:heart');
    await press('react:np');await selected('react:np');
    if(device==='small')await page.setViewportSize({width:320,height});
    await press('quiz');await untilText(inner('.question > p'),second.question);
    await press('answer');await untilText(inner('#solution .solution'),second.answer);await shot('quiz');
    // A hidden draft keeps the initiating article and revealed answer. An
    // acknowledgement lost after SQLite committed must not create another row.
    const noteMessage='Zkusme nové téma <pokus> & opravu.';
    const noteButton=inner('#sheet [data-act="feedback"]');
    await noteButton.click();
    await inner('#noteText').fill(noteMessage);
    await shot('feedback');
    await inner('#noteClose').click();
    await untilText(inner('#solution .solution'),second.answer);
    await noteButton.click();
    assert.equal(await inner('#noteText').inputValue(),noteMessage);
    await inner('#noteSend').click();
    if(device==='small'){
      await inner('#noteStatus').waitFor({state:'visible'});
      assert.equal(await inner('#noteText').inputValue(),noteMessage);
      await inner('#noteSend').click();
    }
    await inner('#feedbackDialog').waitFor({state:'hidden'});
    assert.equal(notes.length,device==='small'?2:1);
    assert.deepEqual(notes[0],notes.at(-1));
    assert.equal(notes[0].context.articleId,second.id);
    assert.equal(notes[0].context.articleTitle,second.title);
    assert.equal(notes[0].context.view,'answer');
    assert.equal(notes[0].context.client,'web');
    assert.equal(notes[0].text,noteMessage);
    assert.equal(Object.hasOwn(notes[0],'account'),false);
    await noteButton.click();
    assert.equal(await inner('#noteText').inputValue(),'');
    await inner('#noteCancel').click();
    await untilText(inner('#solution .solution'),second.answer);
    const labels=mobile?['Neuhádl jsem','Uhádl jsem']:['I got it wrong','I got it right'];
    await untilText(button('grade:no'),labels[0]);await untilText(button('grade:yes'),labels[1]);
    const [left,right]=await inner('#solution button[data-act^="grade:"]').evaluateAll(buttons=>buttons.map(b=>{
      const r=b.getBoundingClientRect();
      return {action:b.dataset.act,x:r.left,y:r.top,end:r.right,fit:r.height>=44&&b.scrollWidth<=b.clientWidth+1&&
        b.scrollHeight<=b.clientHeight+1&&r.right<=window.innerWidth};
    }));
    assert.deepEqual([left.action,right.action],['grade:no','grade:yes']);
    assert.ok(left.fit&&right.fit&&left.x>=0&&left.end<right.x&&Math.abs(left.y-right.y)<1,
      'Both grading buttons must fit side by side inside the reader frame');
    await press('grade:'+grade);await inner('#dueDate[role="status"]').waitFor();
    await press('returnCard');
    if(device==='small'){
      await page.setViewportSize({width,height});
      await outer('#readerRetry').waitFor();
      const pending=await inspect();assert.equal(pending.summary.rows[second.id].attempts,1);
      await outer('#readerRetry').click();await outer('#readerNotice').waitFor({state:'hidden'});
      assert.ok(lostAcknowledgement);assert.equal(recalls.length,2);
      assert.equal(recalls[0],recalls[1],'Retry must reuse the persisted UUID');
    }
    // The usual close must also flush recent responses before drawing the dashboard.
    await dashboard(true);await shot('progress');
    const saved=await inspect(),mark=saved.state.marks[second.id];
    assert.equal(mark.heart,true);assert.equal(mark.vote,'np');assert.equal(mark.level,correct);
    assert.ok(mark.due>Date.now());assert.equal(saved.state.last,second.id);
    assert.deepEqual(saved.history.filter(e=>e.kind==='visit').map(e=>e.article),[first.id,second.id]);
    assert.deepEqual(saved.history.filter(e=>e.kind!=='visit').map(e=>[e.article,e.kind,e.tag]),
      [[second.id,'heart','on'],[second.id,'vote','np'],[second.id,'recall',grade]]);
    assert.equal(saved.summary.rows[second.id].attempts,1);
    assert.equal(saved.summary.rows[second.id].correct,correct);
    assert.ok(saved.summary.rows[second.id].visible>0,'Expected measured reading time');

    // A real reload discards all JavaScript state. The marks must come from SQLite.
    await page.reload();
    await login();await untilText(outer('#overview .metric.saved b'),'1');
    if(!mobile)await outer('#lang').click();
    const restored=await open();
    assert.deepEqual(restored.marks[second.id],mark);
    assert.equal(restored.last,second.id);assert.equal(restored.articles.length,total);
    assert.equal(restored.articles[0].title,panels.at(-1).preview[0].title);
    // Opening the feed now respects the server's daily order. The library still
    // restores marks, while the reading position belongs to the current session.
    assert.deepEqual(restored.personalization.order,initial.personalization.order);
    await enterFeed();await title(first);
    const edges=inner('#edgeControls button');
    if(!mobile){
      assert.equal(await edges.count(),2);assert.ok(await edges.first().isDisabled());
      assert.ok(await edges.last().getAttribute('aria-label'));
      await edges.last().click();await title(second);
      await edges.first().click();await title(first);
      await edges.last().click();
    }else {assert.equal(await edges.last().isVisible(),false);await touchNext();}
    await title(second);await selected('react:heart');await selected('react:np');
    await press('quiz');await press('answer');assert.equal(await button('grade:yes').count(),0);
    await press('close');
    await Promise.all([api('summary'),press('page:stats')]);
    await inner('.tiles').waitFor();await navigation('stats');
    const row=summaries.at(-1).rows[second.id];
    assert.equal(row.correct,correct);assert.equal(row.attempts,1);assert.ok(row.visits>=2);
    await shelf(restored.articles,second);
    await press('page:library');await navigation('library');await press('filter:allCards');assert.equal(await inner('#list .entry').count(),total);
    await press('filter:saved');assert.equal(await inner('#list .entry').count(),1);
    await untilText(inner('#list .entry b'),second.title);
    // Another Studio session on the same isolated account changes the vote.
    // The library refresh must replace both the ranked feed and the marks.
    const selectedSession=await qa.call({op:'request',user,path:'/api/studio/select',method:'POST',
      headers:{'content-type':'application/json'},body:Buffer.from(JSON.stringify({account:user,invisible:false})).toString('base64')});
    assert.equal(selectedSession.status,200);
    const {session}=JSON.parse(Buffer.from(selectedSession.body,'base64'));
    const extra={mode:'session',session,account:user,events:[{uid:randomUUID(),session:randomUUID(),scope:'account',
      ts:Date.now(),article:second.id,kind:'vote',tag:'kp',visible:0,active:0,held:0,depth:0,position:2}]};
    const ack=await qa.call({op:'request',user,path:'/api/events',method:'POST',
      headers:{'content-type':'application/json'},body:Buffer.from(JSON.stringify(extra)).toString('base64')});
    assert.equal(ack.status,200);
    await Promise.all([api('reader'),press('reload')]);
    await inner('[data-act="reload"]:not([disabled])').waitFor();
    assert.equal(feeds.at(-1).marks[second.id].vote,'kp');
    await press('filter:saved');await press('open:0');await title(second);
    await selected('react:kp');await selected('react:heart');
    assert.equal(await button('react:np').getAttribute('aria-pressed'),'false');
    await press('page:settings');await navigation('settings');
    assert.equal(await inner('[data-act^="readingMode:"]').count(),0,'Feed no longer has a layout switch');
    await dashboard(false);
    // A real preview reads the existing state but must not modify the SQLite history.
    await Promise.all([api('logout'),api('overview'),outer('#invisible').click()]);
    await outer('#openReader:enabled').waitFor();
    assert.equal(panels.at(-1).invisible,true);
    const baseline=await inspect(), writes=calls.filter(p=>p==='/api/events').length;
    await Promise.all([api('reader'),outer('#openReader').click()]);
    await browse();
    assert.deepEqual(feeds.at(-1).marks,baseline.state.marks);
    assert.equal(await inner('[data-act=feedback]').count(),0);
    await enterFeed();await press('react:heart');
    await Promise.all([api('overview'),outer('#closeReader').click()]);
    const preview=await inspect();
    assert.deepEqual(preview.history,baseline.history);
    assert.deepEqual(preview.state.marks,baseline.state.marks);
    assert.equal(calls.filter(p=>p==='/api/events').length,writes);
    assert.equal(panels.at(-1).invisible,true);
    assert.ok(calls.includes('/api/events')&&calls.includes('/reader/web.js')&&calls.includes('/reader/Inter.ttf'));
    assert.deepEqual(failures,[]);
    if(device==='mobile'){await page.reload();await authoring();}
    const mode=mobile?(device==='small'?'touch + retry after lost acknowledgement':'touch + Studio selection'):'Studio selection + right-margin wheel + both arrows';
    console.log(width+'x'+height+' OK: '+mode+', reading shelves, vertical Feed, 8 RF + 25 world, heart/vote/recall, SQLite time and marks, feed refresh, stats and read-only preview. No CSP or JS errors.');
  }catch(e){
    console.error(width+'x'+height+' FAILED',failures,e.message.slice(0,480),'requests',calls.slice(-16).join(' '));
    throw e;
  }finally{await context.close();local.closeAllConnections();await new Promise(resolve=>local.close(resolve))}
}

async function main(){
  const browser=await chromium.launch({headless:true,executablePath:process.env.QA_CHROME,
    args:['--disable-background-networking','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1']});
  const qa=fixture();
  try{
    const devices=[['mobile',390,844],['desktop',1400,900],['small',360,740]];
    for(const [user,w,h] of process.argv.includes('--studio-only')?devices.slice(0,1):devices)
      await scenario(browser,qa,user,w,h);
  }finally{await Promise.all([qa.close(),browser.close()])}
}
main().catch(e=>{console.error(e);process.exitCode=1});
