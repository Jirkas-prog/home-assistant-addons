// Generate the offline fixtures with python -B scripts/preview.py first.
const assert = require('node:assert/strict');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright');

const preview = name => pathToFileURL(
  path.join(__dirname, '..', 'artifacts', `Drive-Backup-${name}.html`)
).href;
const menu = '[data-go=menu].menu-button';

async function current(page, section) {
  const active = page.locator('#rail [aria-current=page]');
  await active.waitFor({ state: 'attached' });
  assert.equal(await active.getAttribute('data-go'), section);
  assert.equal(await page.locator('#workspace').getAttribute('aria-busy'), 'false');
  await fits(page, section);
}

async function fits(page, step) {
  const overflow = await page.evaluate(() => {
    const root = document.documentElement;
    return [root, ...document.querySelectorAll('dialog[open], #workspace, #rail')]
      .filter(el => el.scrollWidth > el.clientWidth + 1)
      .map(el => [el.id || el.tagName, el.scrollWidth, el.clientWidth]);
  });
  assert.deepEqual(overflow, [], `${step} overflows: ${JSON.stringify(overflow)}`);
}

async function expanded(page, expected) {
  assert.equal(await page.locator(menu).getAttribute('aria-expanded'), String(expected));
  assert.equal(await page.locator('body.menu-open').count(), Number(expected));
}

async function openMenu(page) {
  await expanded(page, false);
  await page.locator(menu).click();
  await expanded(page, true);
}

async function search(page, value, section) {
  await page.keyboard.press('Control+k');
  const input = page.locator('.find input');
  await input.waitFor();
  assert(await input.evaluate(el => el === document.activeElement));
  await input.fill(value);
  await input.press('Enter');
  await current(page, section);
}

async function dashboard(page, lang, mobile) {
  await page.goto(preview('demo'));
  await current(page, 'home');
  assert.equal(await page.locator('html').getAttribute('lang'), lang);
  assert.equal(await page.locator(menu).isVisible(), mobile);
  if (mobile) {
    await openMenu(page);
    await page.keyboard.press('Escape');
    await expanded(page, false);
  }
  for (const section of ['drives', 'plan', 'history', 'recover', 'maintenance', 'guide', 'home', 'settings']) {
    if (mobile) await openMenu(page);
    await page.locator(`#rail button[data-go="${section}"]`).click();
    if (mobile) await expanded(page, false);
    await current(page, section);
  }
  const details = page.locator('#workspace details').first();
  const wasOpen = await details.evaluate(el => el.open);
  await details.locator('summary').first().click();
  assert.equal(await details.evaluate(el => el.open), !wasOpen);
  await fits(page, 'settings disclosure');

  const choice = id => page.locator('#workspace [data-go="' + id + '"]');
  await choice(lang === 'cs' ? 'language-en' : 'language-cs').click();
  assert.equal(await page.locator('html').getAttribute('lang'), lang === 'cs' ? 'en' : 'cs');
  await choice('language-' + lang).click();
  await page.locator('#theme-options summary').click();
  await choice('theme-light').click();
  assert.equal(await choice('theme-light').getAttribute('aria-pressed'), 'true');
  await choice('theme-dark').click();
  await page.keyboard.press('Control+k');
  const finder = page.locator('.find input');
  await finder.fill(lang === 'cs' ? 'zalo' : 'back');
  await finder.press('ArrowDown');
  assert(await page.locator('#matches button').first().evaluate(el => el === document.activeElement));
  await page.keyboard.press('Escape');
  assert(await page.locator('#matches').isHidden());
  await current(page, 'settings');

  if (lang === 'cs') await search(page, 'spravce', 'drives');
  await search(page, 'ha-20261218', 'history');
  const rows = page.locator('#workspace .hbx-row');
  assert.equal(await rows.count(), 1);
  assert.match(await rows.textContent(), /18/);
  await rows.locator('.hbx-open').click();
  assert.match(await page.locator('dialog[open]').innerText(),/Home_Assistant\/ha-20261218/);
  await page.locator('dialog[open] .modal-head [data-go=close]').click();
  await page.locator('.filter-line [data-go=history]').click();
  assert.equal(await rows.count(), 8);

  const other = lang === 'cs' ? 'en' : 'cs';
  await page.locator('#mast [data-go=language]').click();
  await page.locator('#mast [data-go=theme]').click();
  assert.equal(await page.locator('html').getAttribute('lang'), other);
  assert(await page.locator('body.light').count());
  const context = page.context();
  await page.close();
  const reopened = await context.newPage();
  await reopened.goto(preview('demo'));
  await current(reopened, 'home');
  assert.equal(await reopened.locator('html').getAttribute('lang'), other);
  assert(await reopened.locator('body.light').count());
  await reopened.locator('#mast [data-go=language]').click();
  await reopened.locator('#mast [data-go=theme]').click();
  assert.equal(await reopened.locator('html').getAttribute('lang'), lang);
  assert(await reopened.locator('body.dark').count());
  return reopened;
}

async function setup(page) {
  await page.goto(preview('setup'));
  await current(page, 'wizard');
  await page.locator('.wizard-manager').click();
  await current(page, 'plan');
  await page.locator('#workspace [data-go=wizard]').click();
  await current(page, 'wizard');
  const next = page.locator('#workspace [data-go=next]');
  await next.click();
  assert.equal(await page.inputValue('#source'), '/media/Data_4TB');
  assert.equal(await page.inputValue('#target'), '/share/Backup_6TB');
  assert(await page.isChecked('#wizard-media'));
  assert(await page.isChecked('#wizard-share'));
  await page.uncheck('#wizard-share');
  await page.evaluate(()=>refresh(true));
  assert(!await page.isChecked('#wizard-share'));
  await fits(page, 'drive selection');
  await next.click();
  assert.equal(await page.inputValue('#schedule'), '01:00');
  assert.equal(await page.inputValue('#reserve_gb'), '50');
  await next.click();
  assert(await next.isDisabled());
  assert.match(await page.locator('.wizard-box').innerText(),/Zalohy\//);
  assert.match(await page.locator('.consent').innerText(),/bez šifrování|without encryption/);
  await page.check('#accepted');
  assert(await next.isEnabled());
  await fits(page, 'setup review');
}

async function plans(page, lang) {
  const cs=lang==='cs';
  await page.goto(preview('progress'));
  const liveBand=page.locator('.backup-live');
  await liveBand.locator('.rv-stats').waitFor();
  assert.match(await liveBand.locator('[data-metric=speed]').innerText(),cs?/43,8 MB\/s/:/43.8 MB\/s/);
  assert.match(await liveBand.locator('[data-metric=elapsed]').innerText(),/10 h/);
  assert.match(await liveBand.locator('[data-metric=remaining]').innerText(),/7 h/);
  assert.equal(await liveBand.locator('h2 strong').innerText(),'58 %');
  assert.equal((await liveBand.innerText()).split('%').length,2);
  assert.equal(await liveBand.locator('progress').getAttribute('value'),'58');
  assert.equal(await liveBand.locator('.rv-amount').count(),2);
  const amounts=await liveBand.locator('.rv-amount strong').allTextContents();
  assert.match(amounts[0],/1[.,]62 TB/);
  assert.match(amounts[1],/1[.,]18 TB/);
  const counts=await liveBand.locator('.rv-amount span').allTextContents();
  assert.equal(counts.reduce((sum,text)=>sum+Number(text.replace(/\D/g,'')),0),375000);
  assert.equal(await liveBand.locator('.backup-phases,.job-progress,.job-estimate').count(),0);
  assert(await liveBand.evaluate(el=>Math.abs(el.getBoundingClientRect().bottom-el.querySelector('progress').getBoundingClientRect().bottom)<=1));
  await liveBand.locator('[data-go=logs]:visible').click();
  assert.match(await page.locator('#job-log').innerText(),/22/);
  await page.locator('dialog .modal-head [data-go=close]').click();
  await fits(page,'partial backup metrics');
  await page.goto(preview('manage'));
  await current(page,'plan');
  assert.deepEqual(await page.locator('.rule-state .status').allTextContents(),Array(4).fill(cs?'Aktivní':'Active'));
  assert.equal(await page.locator('.rule-row[open]').count(),0);
  await page.locator('.rule-row[data-kind=archive] > summary').press('Enter');
  await page.locator('[data-go=archive-open-0]').click();
  assert(!await page.isChecked('#archive-media'));
  assert(!await page.isChecked('#archive-share'));
  assert(await page.isDisabled('#archive-share'));
  await page.check('#archive-media');
  await page.locator('[data-go=archive-folders]').click();
  await page.waitForFunction(()=>state.direct['/share/Backup_6TB'].folders.includes('media'));
  assert.equal(await page.evaluate(()=>state.jobs.filter(j=>j.enabled).length),3);
  await fits(page,'archive contents');
  await page.goto(preview('live'));
  await liveBand.locator('.rv-stats').waitFor();
  assert.match(await liveBand.innerText(),cs?/34,5 MB\/s/:/34.5 MB\/s/);
  assert.match(await liveBand.innerText(),cs?/Zbývá přibližně/:/Estimated time left/);
  assert.equal((await liveBand.innerText()).split('%').length,2);
  assert.equal(await liveBand.locator('.rv-amount span').count(),2);
  await fits(page,'live metrics');
  await page.evaluate(()=>navigate('plan'));
  assert(await page.isDisabled('[data-go=plan-edit]'));
  assert(await page.isDisabled('[data-go=pair-toggle-0]'));
  await page.locator('.demo .soft').click();
  await page.locator('[data-go=plan-edit]:enabled').waitFor();
  assert.doesNotMatch(await page.locator('.plan-target').innerText(),/Zalohy\/Home_Assistant\//);
  assert.equal(await page.locator('h1').first().textContent(),cs?'Správa záloh':'Manage backups');
  const group=page.locator('.plan-target');
  assert.equal(await group.locator('.rule-row').count(),4);
  for(const kind of ['archive','drive','media','share']){
    const row=group.locator('.rule-row[data-kind='+kind+']');
    assert.equal(await row.count(),1);
    assert.ok(await row.locator('.rule-source').innerText());
    assert.ok(await row.locator('.rule-dest').innerText());
    await row.locator('summary').click();
    assert.equal(await group.locator('[open]').count(),1);
    const destination=await row.locator('[data-field=path] bdi').innerText();
    assert.ok(destination.startsWith('/share/Backup_6TB/Zalohy/'));
    if(kind==='archive')assert.ok(destination.endsWith('/Home_Assistant/'));
    await fits(page,'route '+kind);
    assert.equal(await row.locator('.rule-state').count(),1);
  }
  await fits(page,'manage backups');
  assert.doesNotMatch(await page.locator('.plan-target').innerText(),/ResticBackup\/repository\//);
  const go=async name=>{
    const detail=page.locator('.rule-row:not([open])').filter({has:page.locator(`[data-go="${name}"]`)});
    if(await detail.count())await detail.locator('summary').click();
    await page.locator(`[data-go="${name}"]:visible`).first().click();
  };
  for(const kind of ['media','share']){
    await go('folder-'+kind+'-0');
    assert.equal(await page.inputValue('#pair-source'),'/'+kind);
    assert.equal(await page.inputValue('#pair-target'),'/share/Backup_6TB');
    assert.ok(await page.locator('#folder-scope').isVisible());
    assert.ok(await page.isDisabled('[data-go=pair-save]'));
    await page.check('#pair-accept');
    assert.ok(await page.isEnabled('[data-go=pair-save]'));
    await fits(page,'optional folder '+kind);
    await page.locator('dialog .modal-head [data-go=close]').click();
  }
  await go('plan-edit');
  await fits(page,'edit rules');
  for(const item of await page.locator('#rule-days input').all())await item.uncheck();
  assert(await page.isDisabled('#save-plan'));
  await page.check('#rule-days input[value="1"]');
  await page.fill('#schedule','06:15');
  await page.fill('#keep_weekly','105');
  assert(await page.isDisabled('#save-plan'));
  await page.fill('#keep_weekly','0');
  await page.fill('#keep_daily','3');
  assert(await page.isDisabled('#save-plan'));
  await page.check('#rule-confirm');
  await go('save-plan');
  await page.locator('dialog').waitFor({state:'hidden'});
  await current(page,'plan');
  assert.match(await page.locator('.plan-summary').innerText(),/06:15/);
  await go('pair-toggle-0');
  await page.locator('[data-kind=drive] .rule-state').getByText(cs?'Neaktivní':'Inactive',{exact:true}).waitFor();
  const data=await page.evaluate(()=>fetch('api/state').then(r=>r.json()));
  assert.equal(data.config.enabled,false);
  assert.equal(data.jobs[0].enabled,false);
  assert.deepEqual(data.config.policy,{weekdays:[1],keep_daily:3,keep_weekly:0});
  await go('plan-add-0');
  assert.equal(await page.inputValue('#pair-target'),'/share/Backup_6TB');
  await page.locator('dialog .modal-head [data-go=close]').click();
  await go('pair-edit-0');
  assert.equal(await page.inputValue('#pair-source'),'/media/Data_4TB');
  await page.locator('dialog .modal-head [data-go=close]').click();
  await fits(page,'destination rules');
  await go('folder-media-0');
  await page.check('#pair-accept');
  await go('pair-save');
  await page.locator('dialog').waitFor({state:'hidden'});
  await current(page,'plan');
  assert.equal(await group.locator('[data-kind=media]').count(),1);
  assert.equal(await group.locator('[data-kind=media] [data-go^=pair-replace-]').count(),0);
  assert.equal(await group.locator('[data-kind=media] [data-go^=pair-edit-]').count(),1);
  const updated=await page.evaluate(()=>fetch('api/state').then(r=>r.json()));
  assert.deepEqual(updated.jobs.at(-1),{source:'/media',target:'/share/Backup_6TB',enabled:true});
  assert.equal(updated.config.enabled,false);
  await page.evaluate(()=>navigate('drives'));
  assert.equal(await page.locator('.drive-pair,.rule-row,[data-go^=archive-open-]').count(),0);
  assert.equal(await page.locator('.dbx-card').count(),3);
  assert.equal(await page.locator('.volume-row').count(),updated.mounts.length-2);
  await page.locator('.dbx-card').nth(1).click();
  assert.match(await page.locator('dialog[open]').innerText(),/Data_4TB/);
  await fits(page,'drive card detail');
  await page.locator('dialog .modal-head [data-go=close]').click();
  await fits(page,'physical drives only');
}

// Inspect the offline demo's requests without giving the page access to a network.
async function observe(page) {
  await page.evaluate(()=>{
    const demo=window.fetch;
    window.writes=[];
    window.fetch=async (url,options={})=>{
      if(options.method==='POST')window.writes.push({url,body:JSON.parse(options.body),ui:options.headers['X-Restic-UI']});
      const response=await demo(url,options);
      if(url!=='api/state')return response;
      const result=await response.json();
      if(window.swapDrive)result.mounts.find(d=>d.path===result.config.target).dev++;
      if(window.pausePlan)result.config.enabled=false;
      if(window.clearBackup)result.history=[];
      if(window.liveRoute&&result.job.action==='rescue'){
        result.job={action:'rescue',running:true,status:'running',logs:[],
          message:'Rescuing readable files: 37 files, 4096 bytes, 2 skipped',...window.liveRoute.job};
        if(window.liveRoute.jobs)result.jobs=window.liveRoute.jobs;
      }
      if(window.mockRescueTargets){
        result.rescue_targets=window.mockRescueTargets;
        result.last_rescue=null;
      }
      if(window.restarted)result.job={action:'idle',status:'idle',logs:[],running:false};
      if(window.staleSensor){
        result.maintenance.disks.system={entity:'<img src=x onerror=alert(1)>',status:'ok',reason:'stale',checked:null};
        result.maintenance.suggestions.push('sensor.x"><script>fail</script>');
      }
      if(window.newChanges&&result.job.review)result.job.review.changeset='b'.repeat(64);
      if(window.unsupportedRow)result.history.unshift({id:'ignored',format:'restic',source:result.config.source,target:result.config.target,archive:'HA/example.tar'});
      return Response.json(result);
    };
  });
}
async function checks(page,lang) {
  const cs=lang==='cs', source='/media/Data_4TB';
  const go=name=>page.locator(`[data-go="${name}"]:visible`).first().click();
  const writes=()=>page.evaluate(()=>window.writes);
  const editor=page.locator('#smart-entity'), save=page.locator('[data-go=smart-save]');
  await page.goto(preview('checks'));
  await page.waitForSelector('#auto-integrity');
  await current(page,'maintenance');
  await observe(page);
  const panel=page.locator('.maintenance');
  assert.equal(await panel.locator('[role=switch]').count(),4);
  assert.match(await panel.innerText(),cs?/První neděli v měsíci po 03:00/:/First Sunday of the month after 03:00/);
  assert.match(await panel.innerText(),cs?/První den v měsíci po 03:00/:/First day of the month after 03:00/);
  assert.match(await panel.innerText(),cs?/na dokončení příští zálohy/:/next backup to finish/);
  assert.match(await panel.innerText(),cs?/Úplná kontrola SHA-256/:/Full SHA-256 check/);
  const config={integrity:true,sample:true,smart:true,notify:true};
  for(const key of Object.keys(config)){
    await go('auto-'+key);
    await page.waitForSelector('#auto-'+key+'[aria-checked=false]');
    config[key]=false;
    assert.deepEqual((await writes()).at(-1),{url:'api/maintenance',ui:'1',body:config});
  }
  await page.evaluate(()=>{window.pausePlan=true;return refresh(true)});
  assert.equal(await panel.locator('[aria-checked=false]').count(),4);
  const drives=panel.locator('.smart-row');
  assert.equal(await drives.count(),3);
  assert.match(await drives.nth(1).innerText(),cs?/Neznámý stav/:/Unknown/);
  await go('smart-edit-1');
  assert.equal(await page.locator('#smart-suggestions option').count(),3);
  await editor.fill('switch.not_allowed');
  assert.ok(await save.isDisabled());
  await editor.fill('binary_sensor.data_smart');
  await page.evaluate(()=>refresh(true));
  assert.equal(await editor.inputValue(),'binary_sensor.data_smart');
  await fits(page,'SMART assignment');
  await save.click();
  await editor.waitFor({state:'hidden'});
  assert.deepEqual((await writes()).at(-1),{url:'api/smart',ui:'1',body:{path:source,entity:'binary_sensor.data_smart'}});
  await go('smart-edit-2');
  await editor.fill('sensor.alternative');
  await page.evaluate(()=>{window.swapDrive=true;return refresh(true)});
  assert.ok(await save.isDisabled());
  assert.ok(await page.locator('[data-go=smart-unlink]').isDisabled());
  await page.locator('dialog[open] .modal-head [data-go=close]').click();
  await page.evaluate(()=>{window.swapDrive=false;window.staleSensor=true;return refresh(true)});
  assert.equal(await drives.locator('img,script').count(),0);
  assert.match(await drives.first().innerText(),cs?/zastaralý/:/out of date/);
  assert.equal(await drives.first().locator('.status.on').count(),0);
  await go('smart-edit-1');
  assert.equal(await page.locator('#smart-suggestions option').count(),3);
  await go('smart-unlink');
  await editor.waitFor({state:'hidden'});
  assert.deepEqual((await writes()).at(-1),{url:'api/smart',ui:'1',body:{path:source,entity:''}});
  await page.evaluate(()=>{window.staleSensor=false;return refresh(true)});
  for(const action of ['quick-check','test-restore','check-smart']){
    await go(action);
    await page.waitForFunction(a=>state.job.action===a&&state.job.running,action);
    assert.ok(await page.locator('#auto-smart').isDisabled());
    await page.waitForFunction(a=>state.job.action===a&&!state.job.running,action);
    await current(page,'maintenance');
    assert.deepEqual((await writes()).at(-1),{url:'api/'+action,ui:'1',body:{}});
  }
  assert.match(await panel.locator('[data-check=sample]').innerText(),/14 MB/);
  await page.evaluate(()=>{window.clearBackup=true;return refresh(true)});
  assert.ok(await panel.locator('[data-go=test-restore]').isDisabled());
  assert.ok(await panel.locator('[data-go=quick-check]').isEnabled());
  assert.ok(await panel.locator('[data-go=full-check]').isDisabled());
}

async function rescue(page,lang) {
  const cs=lang==='cs';
  const start=page.locator('#rescue-offer [data-go=rescue-open-0]');
  const confirm=page.locator('[data-go=rescue-confirm]');
  await page.goto(preview('rescue'));
  await current(page,'home');
  await observe(page);
  const history=await page.evaluate(()=>state.history);
  await start.click();
  assert.ok(await confirm.isDisabled());
  assert.match(await page.locator('dialog[open]').innerText(),/Zalohy\/Obnova\/Zachrana-/);
  await page.check('#rescue-consent');
  assert.ok(await confirm.isEnabled());
  await page.evaluate(()=>{window.swapDrive=true;return refresh(true)});
  assert.ok(await confirm.isDisabled());
  await page.locator('dialog[open] .modal-head [data-go=close]').click();
  assert.deepEqual(await page.evaluate(()=>window.writes),[]);
  await page.evaluate(()=>{window.swapDrive=false;return refresh(true)});
  await start.click();
  await page.check('#rescue-consent');
  // Keep the live banner visible while checking both old and new job records.
  await page.evaluate(()=>{window.liveRoute={}});
  await confirm.click();
  const route=page.locator('.success-band.running .partial-route');
  await route.waitFor();
  assert.match(await page.locator('.success-band.running h2').innerText(),cs?/Zálohování/:/Backing up/);
  assert.equal(await page.locator('.success-band.running [data-metric=remaining] .rv-amount span').count(),0);
  assert.deepEqual(await route.locator('bdi').allTextContents(),['/media/Data_4TB','/share/Backup_6TB']);
  assert.match(await route.innerText(),cs?/Zdroj · [\s\S]+→[\s\S]+Cíl · /:/Source · [\s\S]+→[\s\S]+Destination · /);
  const jobs=await page.evaluate(()=>[...state.jobs,{source:'/media/Other',target:'/share/Second',enabled:true}]);
  await page.evaluate(jobs=>{window.liveRoute={jobs};return refresh(true)},jobs);
  assert.equal(await route.locator('bdi').count(),0);
  assert.match(await route.innerText(),cs?/Zdrojové disky[\s\S]+→[\s\S]+Zálohovací disk/:/Source drives[\s\S]+→[\s\S]+Backup drive/);
  const job={sources:['/media/'+'W'.repeat(110),'/media/<img src=x>'],target:'/share/Backup_&_'+'Y'.repeat(90)};
  await page.evaluate(data=>{window.liveRoute=data;return refresh(true)},{jobs,job});
  assert.deepEqual(await route.locator('bdi').allTextContents(),[...job.sources,job.target]);
  assert.equal(await route.locator('img').count(),0);
  await fits(page,'live backup route');
  await page.evaluate(()=>{window.liveRoute=null;return refresh(true)});
  const result=page.locator('#rescue-summary');
  await result.waitFor();
  assert.equal(await route.count(),0);
  assert.deepEqual(await page.evaluate(()=>window.writes),[{url:'api/rescue',ui:'1',body:{target:'/share/Backup_6TB',accepted:true}}]);
  assert.equal(await page.evaluate(()=>state.job.status),'error');
  assert.match(await result.innerText(),cs?/Neúplná záloha/:/Incomplete backup/);
  assert.match(await result.innerText(),/Chyby\.jsonl.*Soubory\.jsonl.*Vysledek\.json/);
  assert.match(await result.innerText(),/Home_Assistant\/ha-example\.tar/);
  assert.deepEqual(await page.evaluate(()=>state.history),history);
  await fits(page,'rescue report');
  await page.evaluate(()=>{window.restarted=true;return refresh(true)});
  assert.match(await result.textContent(),/Chyby\.jsonl/);
  assert.equal(await start.count(),0);
  // A finished rescue can be the only copy, even with no complete history.
  await page.evaluate(()=>{window.clearBackup=true;window.restarted=false;return refresh(true)});
  const log=await page.evaluate(()=>state.last_rescue.folder+'/Chyby.jsonl');
  await page.locator('#workspace [data-go=quick-check]').click();
  await page.waitForFunction(()=>state.job.action==='quick-check'&&!state.job.running);
  assert.ok((await page.locator('#workspace').innerText()).includes(log));
  assert.deepEqual(await page.evaluate(()=>state.history),[]);
  await page.evaluate(()=>navigate('maintenance'));
  await current(page,'maintenance');
  const panel=page.locator('.maintenance');
  assert.ok((await panel.innerText()).includes(log));
  assert.match(await panel.innerText(),cs?/Záloha zůstává neúplná\./:/The backup remains incomplete\./);
  assert.ok(await panel.locator('[data-go=test-restore]').isEnabled());
  await page.evaluate(()=>{window.mockRescueTargets=[state.config.target];return refresh()});
  assert.match(await panel.innerText(),/Zalohy\/Obnova\/Zachrana-…\/Chyby\.jsonl/);
  for(const action of ['quick-check','full-check','test-restore'])assert.ok(await panel.locator(`[data-go=${action}]`).isEnabled());
  await page.evaluate(()=>{window.mockRescueTargets=[];return refresh()});
  for(const action of ['full-check','test-restore'])assert.ok(await panel.locator(`[data-go=${action}]`).isDisabled());
  assert.ok(await panel.locator('[data-go=quick-check]').isEnabled());
}

async function fileCopies(page,lang) {
  const cs=lang==='cs';
  const fileLabel=cs?'Souborová kopie':'File copy';
  const go=name=>page.locator(`[data-go="${name}"]:visible`).first().click();
  const dialog=page.locator('dialog[open]');
  const close=()=>dialog.locator('.modal-head [data-go=close]').click();
  const confirm=dialog.locator('[data-go=confirm-files]');
  const writes=()=>page.evaluate(()=>window.writes);
  const destination='/share/Backup_6TB';
  await page.goto(preview('demo'));
  await current(page,'home');
  assert.equal(await page.title(),'Drive Backup');
  assert.equal(await page.locator('#mast .brand').getAttribute('aria-label'),'Drive Backup');
  assert.equal(await page.evaluate(()=>'restic' in state),false);
  await page.locator('.row-detail').first().click();
  const details=await dialog.innerText();
  assert.ok(details.includes(fileLabel));
  assert.match(details,/Zalohy\/Home_Assistant\/ha-.*\.tar/);
  assert.match(details,/Zalohy\/Data_4TB\/Aktualni\//);
  assert.match(details,/Zalohy\/Data_4TB\/Historie\//);
  assert.doesNotMatch(details,/d4b8d1c2|snímek|snapshot/i);
  await fits(page,'file details');
  await close();
  await page.evaluate(()=>{
    const r=state.history[0];
    r.folders[r.source]='<img src=x onerror=alert(1)>';
  });
  await page.locator('.row-detail').first().click();
  assert.equal(await dialog.locator('img').count(),0);
  assert.match(await dialog.innerText(),/<img src=x/);
  await close();
  await page.locator('.restore-btn').first().click();
  await page.check('#empty-root');
  const versions=await page.locator('#restore-version').innerText();
  assert.ok(versions.includes(fileLabel));
  assert.equal(await page.locator('#restore-version option').count(),8);
  assert.doesNotMatch(versions,/restic/i);
  assert.doesNotMatch(versions,/d4b8d1c2/);
  await close();

  await page.goto(preview('legacy'));
  await current(page,'home');
  await observe(page);
  assert.match(await page.locator('#file-mode-panel').innerText(),cs?/bez šifrování/:/without encryption/);
  assert.ok(await page.locator('[data-go=backup]').isDisabled());
  assert.match(await page.locator('#file-mode-panel').innerText(),cs?/neumí obnovovat.*automaticky nesmaže/:/cannot restore.*will not automatically delete/);
  assert.equal(await page.locator('.success-band').count(),0);
  assert.ok(await page.locator('[data-go=quick-check]').isDisabled());
  await page.evaluate(async()=>{window.unsupportedRow=true;await refresh(true);state.ready=true;showPage();go('backup');go('quick-check');go('check')});
  assert.ok(await page.locator('[data-go=backup]').isDisabled());
  assert.equal(await page.locator('.row-detail, .restore-btn').count(),0);
  assert.deepEqual(await page.evaluate(()=>state.history),[]);
  assert.deepEqual(await writes(),[]);
  await go('file-mode');
  assert.ok(await confirm.isDisabled());
  await page.check('#file-confirm');
  assert.ok(await confirm.isEnabled());
  await fits(page,'file mode consent');
  await close();
  assert.deepEqual(await writes(),[]);
  await go('file-mode');
  assert.ok(await confirm.isDisabled());
  await page.check('#file-confirm');
  await confirm.click();
  await page.locator('#file-mode-panel').waitFor({state:'detached'});
  assert.deepEqual(await writes(),[{url:'api/file-mode',ui:'1',body:{accepted:true}}]);
  assert.equal(await page.evaluate(()=>state.config.enabled),false);
  assert.doesNotMatch(await page.locator('.success-band h2').innerText(),/Záloha dokončena|Backup complete/);
  assert.ok(await page.locator('[data-go=backup]').isEnabled());
  assert.equal(await page.locator('.restore-btn').count(),0);
  assert.equal(await page.locator('[data-go=quick-check]').isEnabled(),true);

  await page.goto(preview('demo'));
  await current(page,'home');
  await observe(page);
  await go('quick-check');
  assert.deepEqual(await writes(),[{url:'api/quick-check',ui:'1',body:{}}]);
  await page.goto(preview('demo'));
  await current(page,'home');
  await observe(page);
  await page.locator('.restore-btn').first().click();
  await page.selectOption('#destination','/share/Restore_4TB');
  await page.locator('[data-go=restore-submit]').click();
  const [restore]=await writes();
  assert.equal(restore.url,'api/restore');
  assert.equal(restore.body.empty_root,false);
  assert.equal(restore.body.target,destination);
  assert.equal(restore.body.destination,'/share/Restore_4TB');
  assert.equal(restore.body.source,'/media/Data_4TB');

  await page.goto(preview('review'));
  await current(page,'home');
  await observe(page);
  const panel=page.locator('#change-review');
  assert.ok((await panel.innerText()).includes(destination));
  assert.deepEqual((await panel.locator('dd').allTextContents()).map(s=>s.replace(/\D/g,'')),['128','342','2104']);
  for(const name of ['swapDrive','newChanges']){
    await go('review-changes');
    await page.check('#file-confirm');
    assert.ok(await confirm.isEnabled());
    await page.evaluate(async name=>{window[name]=true;await refresh(true)},name);
    assert.ok(await confirm.isDisabled());
    assert.ok(!await page.isChecked('#file-confirm'));
    await page.evaluate(async name=>{window[name]=false;await refresh(true)},name);
    assert.ok(await confirm.isDisabled());
    await close();
  }
  assert.deepEqual(await writes(),[]);
  await go('review-changes');
  assert.ok(await confirm.isDisabled());
  assert.doesNotMatch(await dialog.innerText(),/a{64}/);
  await fits(page,'large changes');
  await page.check('#file-confirm');
  await confirm.click();
  await dialog.waitFor({state:'hidden'});
  assert.deepEqual(await writes(),[{url:'api/backup',ui:'1',body:{target:destination,changeset:'a'.repeat(64)}}]);
}

async function operationPanels(page,lang) {
  for(const action of ['check','restore']){
    const restore=action==='restore';
    await page.goto(preview('manage'));
    await current(page,'plan');
    await page.evaluate(action=>{
      clearTimeout(poll);
      state.job={action,running:true,status:'running',logs:[],progress:58.3,elapsed_seconds:18876,
        metrics:{basis:'operation',bytes_done:1.62e12,total_bytes:2.8e12,files_done:217500,total_files:375000,
          bytes_per_second:76900000,eta_seconds:15300},
        operation:{target:'/share/Backup_6TB',source:'/media/Photo & <img src=x>',destination:'/share/Restore_4TB',
          free:3.92e12,required:2.84e12,time:'2026-12-18T01:00:00+01:00',errors:0}};
      state.maintenance.next_integrity='2027-01-03T03:00:00';
      navigate(action==='restore'?'recover':'maintenance');
    },action);
    const panel=page.locator(restore?'.rv.qb-restore':'.rv.qb-verify');
    assert.equal(await panel.locator('h2 strong').innerText(),'58 %');
    assert.equal(await panel.locator('progress').getAttribute('value'),'58');
    assert.equal(await panel.locator('.partial-route img').count(),0);
    assert.match(await panel.locator('.partial-route').innerText(),restore?/Restore_4TB/:/SHA-256/);
    assert.match(await panel.locator('[data-metric=speed]').innerText(),/76[.,]9 MB\/s/);
    assert.match(await panel.locator('[data-metric=remaining]').innerText(),/1[.,]18 TB/);
    assert.equal(await page.locator('.op-steps>div').count(),3);
    assert.equal(await panel.locator('.rv-amount span').count(),2);
    await fits(page,action+' panel');
    await panel.locator('[data-go=logs]:visible').click();
    await page.locator('dialog .modal-head [data-go=close]').click();
    await page.locator('#operation-options>summary').click();
    await page.evaluate(()=>showPage());
    assert.ok(await page.locator('#operation-options[open]').isVisible());
    await fits(page,action+' options');
    await page.evaluate(()=>{
      state.job.metrics={};state.job.progress=null;
      state.job.operation.target='/share/'+'a'.repeat(160);
      showPage();
    });
    assert.equal(await panel.locator('progress[value]').count(),0);
    assert.doesNotMatch(await panel.innerText(),/NaN|undefined|%/);
    await fits(page,action+' collecting metrics');
  }
}

async function replacement(page) {
  await page.goto(preview('replacement'));
  await page.locator('.rule-row[data-kind=drive] > summary').click();
  await page.locator('#workspace [data-go=pair-replace-0]').click();
  const dialog = page.locator('dialog[open]');
  const write = dialog.locator('[data-go=write-replacement]');
  for (const target of ['/share/Small_2TB', '/share/Restore_4TB']) {
    await dialog.locator('#destination').selectOption(target);
    await dialog.locator('[data-go=restore-submit]').click();
    await dialog.locator('.replacement-sizes').waitFor();
    assert((await dialog.locator('.summary-pair').textContent()).includes(target));
    await fits(page, target);
    if (target === '/share/Small_2TB') {
      assert.equal(await write.count(), 0);
      assert.equal(await dialog.locator('#confirm-replacement').count(), 0);
      await dialog.locator('[data-go=change-replacement]').click();
    } else {
      assert(await write.isDisabled());
      await dialog.locator('#confirm-replacement').check();
      assert(await write.isEnabled());
    }
  }
}

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || undefined, headless: true });
  try {
    for (const locale of ['cs-CZ', 'en-US']) for (const width of [1366, 390, 320]) {
      const context = await browser.newContext({ locale, viewport: { width, height: 820 }, offline: true });
      context.setDefaultTimeout(6000);
      context.setDefaultNavigationTimeout(20000);
      const errors = [];
      context.on('page', page => {
        page.on('pageerror', err => errors.push(err.message));
        page.on('console', msg => { if (msg.type() === 'error') errors.push(msg.text()); });
      });
      try {
        const page = await dashboard(await context.newPage(), locale.slice(0, 2), width < 600);
        await setup(page);
        await replacement(page);
        await plans(page,locale.slice(0,2));
        await operationPanels(page,locale.slice(0,2));
        await fileCopies(page,locale.slice(0,2));
        await checks(page,locale.slice(0,2));
        await rescue(page,locale.slice(0,2));
        assert.deepEqual(errors, []);
        console.log(`Offline navigation, setup, recovery, file copies, consent, checks, SMART and rescue OK (${locale}, ${width}px)`);
      } catch (error) {
        console.error(locale, width, errors, error.message);
        throw error;
      } finally {
        await context.close();
      }
    }
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
