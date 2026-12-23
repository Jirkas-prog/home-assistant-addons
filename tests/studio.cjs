// Run node tests/studio.cjs with Playwright available. All HTTP is intercepted.
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const root = path.resolve(__dirname, '../install_knowledge');
const cards = JSON.parse(fs.readFileSync(path.join(root,'default-feed.json'))).articles;
const prefix = '/api/hassio_ingress/test-panel/';
const pass = 'ONLY-A-FIXTURE-321';
const identity = 'd'.repeat(32);
const defaultTitles={rf:'Pokročilá RF technika',svet:'Svět a každodenní život',starter:'Ukázková knihovna',
  'starter-rf':'Rádiová technika','starter-world':'Zajímavosti ze světa'};
const external=(id,count,parent='',issue='')=>({id,name:id,alias:'',parent,kind:'fun',count,issue,editable:false,revision:0});
const users = [
  {id:'private-id-a', name:'Eliška Veselá', folders:['starter-world','eseje'],hasPassword:true},
  {id:'private-id-b', name:'Jakub Novotný', folders:['starter-rf'],hasPassword:true},
  {id:'private-id-c', name:'Anna Králová', folders:['unavailable'],hasPassword:false},
];
const library = {cards:33,withLearning:33,withoutLearning:0,topics:18,tags:97,concepts:68,prerequisites:15,
  covered:10,unresolved:5,withoutTags:0};
const common = {library, folders:[{name:'starter',...library}],progress:{opened:11,rated:7,hearts:2,attempts:5,correct:4},
  preview:cards.slice(0,6).map(c=>({...c,folder:'starter',reason:'interest'})), model:{samples:2},
  topTags:[{term:'čas',cards:5}],tips:[{term:'poměry',cards:3}]};

async function check(browser,width,admin=true) {
  const origin = (width===320 ? 'http':'https') + '://fixture.invalid';
  const base = origin + prefix;
  const context = await browser.newContext({viewport:{width,height:width>700?825:765},serviceWorkers:'block'});
  const faults = [], calls = [], writes = [], issued = new Map(), revoked = [];
  const aliasWrites=[];
  const directory = {version:'test',users:structuredClone(users),folders:[
    external('starter',33),external('starter-rf',8,'starter'),external('starter-world',25,'starter'),
    external('rf',3),external('svet',4),external('eseje',22),external('unavailable',0,'','missing'),
    {id:'qa-top',name:'Přírodní vědy',count:0,kind:'fun',editable:true,parent:'',revision:1,issue:''},
    {id:'qa-study',name:'Pokusné otázky',count:0,kind:'study',editable:true,parent:'qa-top',revision:1,issue:''}]};
  let n=0, release, delay=false;
  await context.route('**/*',async route=>{
    const req=route.request(), url=new URL(req.url()), raw=req.postData()||'';
    const ok=(data, status=200)=>route.fulfill({status,json:data}).catch(()=>{});
    if (url.origin !== origin || !url.pathname.startsWith(prefix) || url.search || raw.includes(pass)) {
      faults.push('Unexpected request');return route.abort();
    }
    const asset=url.pathname.slice(prefix.length);
    if(asset==='password.js')return route.fulfill({contentType:'text/javascript',
      body:'window.knowledgePassword=async value=>{ if(value!=='+JSON.stringify(pass)+')throw Error("Normalization");return {fixture:true} }'});
    if (['','client.js','panel.js','editor.js','panel.css','dock.jpg'].includes(asset) || /^reader\/[\w.-]+$/.test(asset))
      return route.fulfill({path:path.join(root,asset||'panel.html')});
    const body=JSON.parse(raw||'{}');
    calls.push(asset);
    if (asset==='api/status') return ok(admin?{version:'test',admin:true,pin:'b'.repeat(64)}:{version:'test',linked:true,haUserId:identity});
    if (!admin && asset.startsWith('api/studio')) {faults.push('Unauthorized admin request');return ok({},403);}
    if (asset==='api/studio') return ok(directory);
    if (asset==='api/studio/folders') {
      aliasWrites.push(body);
      const source=directory.folders.find(f=>f.id===body.id);
      if (body.op!=='rename'||!source||source.editable||body.revision!==source.revision||typeof body.name!=='string') {
        faults.push('Invalid folder operation');return ok({},409);
      }
      source.alias=body.name.trim();
      source.name=source.alias||source.id;
      source.revision++;
      return ok({id:source.id,folders:directory.folders});
    }
    if (asset==='api/studio/cards' && body.op==='list') {
      const folder=directory.folders.find(f=>f.id===body.folder);
      if (!folder?.editable) {faults.push('External source opened in editor');return ok({},403);}
      return ok({folder:body.folder,cards:[],revision:folder.revision});
    }
    if (asset==='api/studio/users') {
      writes.push(body);
      if (body.op==='create') {
        if (directory.users.some(u=>u.name===body.name)) return ok({},409);
        directory.users.push({id:'private-id-new', name:body.name,folders:body.folders,hasPassword:!!body.verifier});
      } else if (body.op==='remove') directory.users=directory.users.filter(u=>u.id!==body.id);
      else Object.assign(directory.users.find(u=>u.id===body.id),{name:body.name,folders:body.folders});
      return ok(directory);
    }
    if (asset==='api/studio/select') {
      const session='test-session-'+(++n), usr=directory.users.find(u=>u.id===body.account);
      const result={session,ttl:900,name:usr.name,...body};
      issued.set(session,result);
      return ok(result);
    }
    if (asset==='api/logout') {
      revoked.push(body.session);issued.delete(body.session);return ok({ok:true});
    }
    const who = admin ? issued.get(body.session) : {account:users[0].id,name:users[0].name,invisible:false};
    if (!who || body.mode!==(admin?'session':'linked') || asset!=='api/overview' && body.account!==who.account) {
      faults.push('Wrong reader');return ok({},401);
    }
    const a=who.account;
    if (asset==='api/overview') {
      if (a===users[2].id) return ok({issue:'missing',folder:'unavailable'},503);
      return ok({...common, mode:body.mode,...(admin?{}:{haUserId:identity}),name:who.name,account:a,invisible:who.invisible,
        feedback:[{text:'<i data-fault>message</i> '+who.name,receivedAt:1700000000000,context:{topic:'Umění'}}]});
    }
    if (asset==='api/reader') {
      if (delay) {delay=false;await new Promise(r=>release=r);}
      const articles=cards.map(c=>({...c,folder:'starter',title:who.name+' · '+c.title}));
      return ok({account:a,articles,last:articles[0].id,marks:Object.fromEntries(articles.map((c,i)=>[c.id,
        {heart:i===0,vote:'',seen:i===0,level:0,due:0}]))});
    }
    if (asset==='api/summary') return ok({rows:{}});
    if (asset==='api/events' || asset==='api/reader/feedback') {
      if (who.invisible) faults.push('Unexpected invisible write');
      writes.push({asset,...body});
      return ok({ok:true,id:body.feedback?.id});
    }
    faults.push('Unknown route '+asset);return route.abort();
  });
  const page=await context.newPage();
  page.setDefaultTimeout(15000);
  page.on('pageerror',err=>faults.push(err.message));
  const el=css=>page.locator(css), click=css=>el(css).click(), show=css=>el(css).first().waitFor();
  const inside=css=>page.frameLocator('#readerFrame').locator(css);
  const tab=name=>click('[data-tab="'+name+'"]');
  const layout=async()=>{
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth+1),'Page overflow at '+width);
    assert.ok(await page.evaluate(()=>{
      const r=document.querySelector('#viewSwitch').getBoundingClientRect();
      return Math.abs(r.x+r.width/2-innerWidth/2)<=2 && r.top>=0 && r.bottom<=innerHeight;
    }),'Mode switch is not centered');
    assert.doesNotMatch(await page.locator('body').innerText(),/private-id-|test-session-|ONLY-A-FIXTURE/);
  };
  const ready=async name=>{
    await inside('#nav button[data-act="page:settings"]').waitFor();
    await inside('body').evaluate((body,expected)=>{
      const state=JSON.parse(body.ownerDocument.defaultView.Reader.status());
      if (state.displayName!==expected) throw Error('Wrong display name');
    },name);
    await layout();
  };
  try {
    await page.goto(base);
    if(!admin){
      await click('#linked');await show('#overview .metric');
      assert.equal(await el('[data-tab=users]').isVisible(),false);
      assert.equal(await el('[data-tab=content]').isVisible(),false);
      await click('#openReader');await ready(users[0].name);
      await click('#closeReader');await show('#overview .metric');
      assert.deepEqual(faults,[]);return;
    }
    await show('#users .person');
    assert.equal(await el('#loading').isVisible(),false);
    assert.equal(await el('.person').count(),users.length);
    await layout();
    assert.equal(await el('#invisible').getAttribute('aria-pressed'),'true');
    assert.deepEqual(calls,['api/status','api/studio']);
    // The title is localizable and editable. Every request must still use the
    // stable source ID, even when a filter hides the current detail in the tree.
    const pick=id=>el('#content button[data-folder-id="'+id+'"]');
    const link=id=>el('.person button[data-open-folder="'+id+'"]').first();
    const search=el('#folderSearch');
    const rename=async value=>{
      await click('#renameSource');
      if(value===null) {
        await click('#resetSourceName');
        assert.equal(await el('#folderName').inputValue(),'');
      }else await el('#folderName').fill(value);
      await click('#toolSubmit');
      await el('#toolDialog').waitFor({state:'hidden'});
    };
    assert.match(await el('[data-tab=content]').innerText(),/Složky/);
    await link('starter-world').click();
    await show('#renameSource');await show('#newFolder');
    assert.equal(await el('[data-tab=content]').getAttribute('aria-current'),'page');
    assert.equal(await el('#newCard').isVisible(),false);
    assert.equal(await el('#importCards').isVisible(),false);
    for(const [id,title] of Object.entries(defaultTitles)) {
      const row=pick(id);
      await row.waitFor({state:'attached'});
      assert.ok((await row.textContent()).includes(title),'Missing friendly name for '+id);
    }
    await search.fill('pokrocila');
    assert.equal(await pick('rf').isVisible(),true,'Search ignores diacritics');
    assert.equal(await pick('svet').isVisible(),false);
    await search.fill('prirodni');
    assert.equal(await pick('qa-study').isVisible(),true,'Search includes ancestors');
    await search.fill('qa-study');
    assert.equal(await pick('qa-study').isVisible(),true,'Stable IDs are searchable');
    await search.fill('no-matching-folder');
    await show('#newFolder');await show('#renameSource');
    assert.equal(await el('#content [data-folder-id]:visible').count(),0);
    await layout();
    await tab('users');
    await link('starter-rf').click();
    await show('#renameSource');
    assert.equal(await search.inputValue(),'','A shortcut clears a previous filter');
    await pick('starter-world').click();
    await show('#renameSource');
    const alias='Cestopisy <i data-fault>';
    await rename(alias);
    assert.deepEqual(aliasWrites.at(-1),{op:'rename',name:alias,id:'starter-world',revision:0});
    assert.ok((await pick('starter-world').textContent()).includes(alias));
    await tab('users');
    assert.ok((await link('starter-world').textContent()).includes(alias));
    assert.deepEqual(directory.users,users,'Renaming must never modify grants');
    assert.equal(await el('[data-fault]').count(),0,'An alias became markup');
    await link('starter-world').click();
    await click('#renameSource');await click('#resetSourceName');await click('#toolCancel');
    assert.equal(aliasWrites.length,1,'Cancel must leave the saved alias alone');
    await rename(null);
    assert.deepEqual(aliasWrites.at(-1),{op:'rename',name:'',id:'starter-world',revision:1});
    assert.ok((await pick('starter-world').textContent()).includes(defaultTitles['starter-world']));
    assert.equal(aliasWrites.length,2);
    await tab('users');
    for (const name of ['overview','library','model','feedback','setup','users']) {
      await tab(name);
      await show('#'+name+' > :first-child');
      await layout();
    }
    if (width===320) {
      await tab('content');await pick('qa-study').click();await show('#newCard');await layout();
      await click('#importCards');await click('#promptBuilder summary');
      await el('#promptTopic').fill('Optika <i data-fault>pokus</i>');
      const before=calls.length;
      await click('#makePrompt');await click('#copyPrompt');
      assert.ok(await el('#promptText').evaluate(node=>node.value.length>200 &&
        node.selectionStart===0 && node.selectionEnd===node.value.length),'Fallback selects text for manual copy');
      assert.equal(calls.length,before,'Preparing a prompt must not trigger any network request');
      await click('#toolCancel');await tab('users');
    }
    assert.equal(await el('[data-fault]').count(),0);
    await click('#openReader');await ready(users[0].name);
    assert.equal(await inside('[data-act=feedback]').count(),0);
    assert.deepEqual(await inside('body').evaluate(body=>{
      const r=body.ownerDocument.defaultView.Reader;
      r.log('{"kind":"open"}');
      const first=Object.values(JSON.parse(r.marks()))[0];
      return [JSON.parse(r.status()).metrics,first.heart,first.seen,r.sendFeedback('','{}'),r.saveFeedback('','{}')];
    }),[false,true,true,false,false]);
    await inside('#nav [data-act="page:stats"]').click();
    await inside('#nav [data-act="page:settings"]').click();
    assert.match(await inside('#main').innerText(),/Neviditeln/);
    await click('#lang');
    assert.match(await inside('#main').innerText(),/Invisible/);
    await click('#lang');
    assert.equal(writes.length,0);
    const oldFrame=page.frames().find(f=>f.url().includes('reader/index'));
    await click('#visible');
    await show('#visible[aria-pressed=true]');
    await ready(users[0].name);
    assert.ok(oldFrame.isDetached());
    await inside('#head [data-act="feedback"]').click();
    await inside('#noteText').fill('Námět pouze pro první účet');
    await inside('#noteText').press('Escape');
    await el('#readerSelect').selectOption({label:users[1].name});
    await show('#invisible[aria-pressed=true]');
    await ready(users[1].name);
    assert.ok(writes.some(w=>w.asset==='api/events' && w.account===users[0].id));
    assert.ok(!writes.some(w=>w.account===users[1].id));
    assert.equal(await inside('body').evaluate(b=>JSON.parse(b.ownerDocument.defaultView.Reader.feedbackDraft()).draft),null);
    assert.ok(revoked.length>=2);
    await click('#closeReader');await show('#users .person');
    delay=true;
    const slow=page.waitForRequest(base+'api/reader');
    await click('#openReader');await slow;
    await el('#readerSelect').selectOption({label:users[0].name});
    await ready(users[0].name);release();release=null;
    await click('#closeReader');await show('#users .person');
    await el('#readerSelect').selectOption({label:users[2].name});
    await tab('overview');await show('#reportIssue');
    await tab('users');await show('#users .person');
    await click('#addUser');await show('#userDialog');
    assert.equal(await el('#passwordHelp').evaluate(e=>e.classList.contains('warn')),width===320);
    await el('#userName').fill('  Ｋlára  ');
    await el('#userPassword').fill('short');await click('#saveUser');await show('#formIssue');
    await el('#userPassword').fill(pass);
    const rootGrant=el('#folderOptions [value=starter]'), rf=el('#folderOptions [value=starter-rf]'), world=el('#folderOptions [value=starter-world]');
    await rf.check();await rootGrant.check();
    for(const child of [rf,world]) {
      assert.equal(await child.isChecked(),true);
      assert.equal(await child.isDisabled(),true);
      assert.ok((await child.boundingBox()).x>(await rootGrant.boundingBox()).x);
    }
    await rootGrant.uncheck();
    assert.equal(await world.isChecked(),false);
    assert.equal(await rf.isChecked(),true);
    assert.equal(await world.isEnabled(),true);
    assert.equal(await rf.isEnabled(),true);
    await click('#saveUser');await el('#userDialog').waitFor({state:'hidden'});
    assert.deepEqual(writes.at(-1),{op:'create',name:'Klára',folders:['starter-rf'],verifier:{fixture:true}});
    await el('.person').last().locator('button.soft:not([data-open-folder])').click();
    await el('#userName').fill('Daniela');
    await click('#saveUser');await el('#userDialog').waitFor({state:'hidden'});
    assert.ok(!('verifier' in writes.at(-1)));
    await el('.person').last().locator('button.soft:not([data-open-folder])').click();await click('#removeUser');await click('#cancel');
    assert.equal(await el('.person').count(),4);
    await el('.person').last().locator('button.soft:not([data-open-folder])').click();await click('#removeUser');await click('#saveUser');
    await el('#userDialog').waitFor({state:'hidden'});
    assert.equal(await el('.person').count(),3);
    if (width===1366) {
      // Permission edits must also work for migrated accounts without a password.
      await el('.person').last().locator('button.soft:not([data-open-folder])').click();
      await el('#userPassword').fill(pass);
      await el('#folderOptions [value=unavailable]').uncheck();
      await click('#saveUser');await el('#userDialog').waitFor({state:'hidden'});
      assert.deepEqual(writes.at(-1),{op:'update',id:users[2].id,name:users[2].name,folders:[],verifier:{fixture:true}});
      assert.equal(await el('#openReader').isEnabled(),false);
      for (let count=3;count;count--) {
        await el('.person').last().locator('button.soft:not([data-open-folder])').click();
        await click('#removeUser');await click('#saveUser');
        await el('#userDialog').waitFor({state:'hidden'});
        assert.equal(await el('.person').count(),count-1);
      }
      await show('#users .emptyUsers');
      assert.equal(await el('#readerSelect').isVisible(),false);
      assert.equal(await el('#openReader').isEnabled(),false);
      assert.equal(await el('[data-tab=overview]').isEnabled(),false);
      await click('#addUser');await el('#userName').fill('Další čtenář');
      await el('#userPassword').fill(pass);await el('#folderOptions [value=starter]').check();
      await click('#saveUser');await el('#userDialog').waitFor({state:'hidden'});
      assert.equal(await el('#openReader').isEnabled(),true);
      assert.equal(await el('#invisible').getAttribute('aria-pressed'),'true');
    }
    await tab('setup');
    for (const choice of ['desk','dock','studio']) {await click('[data-skinchoice='+choice+']');await layout();}
    assert.doesNotMatch(await page.evaluate(()=>JSON.stringify([localStorage,sessionStorage])),/private-id-|Klára|ONLY-A-FIXTURE|test-session-|Námět/);
    assert.deepEqual(faults,[]);
    console.log('Studio passed at '+width);
  } catch (error) {
    console.error('Studio failed at '+width, faults, calls.slice(-10), error.message);
    throw error;
  } finally {release?.();await context.close();}
}
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.QA_CHROME||undefined});
  try {
    for (const width of [1366,390,320]) await check(browser,width);
    await check(browser,900,false);
  } finally {await browser.close();}
})().catch(err=>{console.error(err);process.exitCode=1;});
