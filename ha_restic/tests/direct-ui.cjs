// All HTTP requests, including the Home Assistant API, are served from fixtures.
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const { chromium } = require('playwright');

const root = path.resolve(__dirname, '..');
const assets = path.join(root, fs.existsSync(path.join(root, 'ha_restic')) ? 'ha_restic' : '', 'app', 'static');
const source = '/media/Photos', target = '/share/Backup', other = '/share/Second';
function fixture() {
  const jobs = [{ source, target, enabled: true }];
  const local = {mode:'local', location:'', server:'', share:'', error:''};
  return {
    format:'files',file_backup_ready:true,jobs, config:{source,target,jobs,accepted:true,enabled:false,schedule:'01:00',reserve_gb:50},
    targets:{[target]:'ready'},direct:{[target]:local},history:[],setup:'ready',ready:true,
    mounts:[{path:source,total:4e12,free:1e12,dev:1,writable:false},{path:target,total:6e12,free:5e12,dev:2,writable:true}],
    system:{total:1e12,free:2e11},now:'2026-12-19T13:00:00Z',version:'0.15.4',
    job:{running:false,action:'idle',status:'idle',logs:[]},discovery:{status:'ok',drives:[]}
  };
}
async function fits(page) {
  const overflow = await page.evaluate(() => [document.documentElement, ...document.querySelectorAll('dialog[open], #workspace, .rule-row[data-kind=archive], .backup-phases, .backup-phase')]
    .filter(el => el.scrollWidth > el.clientWidth + 1).map(el => [el.tagName,el.scrollWidth,el.clientWidth]));
  assert.deepEqual(overflow, []);
}
async function smartAndStorage(p, state, cs) {
  const legacy='Backup disk unavailable. Mount it as a writable Share.';
  const targetError='Backup disk unavailable or read-only.';
  const healthy={entity:'binary_sensor.drive',status:'ok',reason:'',checked:state.now};
  const noShare=/jako Sdílení|jako zapisovatelné Sdílení|zvolte Sdílení|as a writable Share|as a Share|choose Share/i;
  const workspace=p.locator('#workspace');
  const refresh=()=>p.evaluate(()=>refresh(true));
  const open=name=>p.evaluate(name=>navigate(name),name);
  const reset=fixture();
  for(const key of Object.keys(state))delete state[key];
  Object.assign(state,reset,{setup:'offline',ready:false,warning:target+': '+legacy,
    maintenance:{config:{smart:true,integrity:true,sample:true,notify:true},last:{smart:{status:'partial',time:reset.now}},
      disks:{system:healthy,[source]:healthy,[target]:{...healthy,reason:'offline',status:'unknown'}}},
    job:{action:'check-smart',status:'success',running:false,message:'SMART check complete',logs:['SMART check complete']}});
  const disk=state.mounts.pop();
  state.targets[target]='offline';
  Object.assign(state.direct[target],{mode:'direct',location:'Backup',transport:'usb'});
  await refresh();
  await open('home');
  const summary=workspace.locator('.smart-summary');
  const notice=workspace.locator('.target-notice');
  assert.equal(await notice.count(),1);
  assert.match(await notice.innerText(),/\/share\/Backup/);
  assert.match(await notice.innerText(),cs?/na SSD.*účelem Zálohy.*druhé připojení/:/SSD fallback.*assigned to Backup.*second writable mount/);
  assert.match(await summary.innerText(),cs?/stav disků není známý/:/drive health unknown/);
  assert.doesNotMatch(await workspace.innerText(),/SMART check complete|SMART dokončena|Zatím zde nejsou|No complete backups yet/);
  assert.equal(await workspace.locator('.success-band').count(),0);
  assert.equal(await workspace.locator('[data-go=backup]').isDisabled(),true);
  await fits(p);
  await summary.locator('[data-go=logs]').click();
  assert.match(await p.locator('#job-log').innerText(),cs?/Dotaz na senzory SMART skončil/:/SMART sensor query finished/);
  await p.locator('dialog .modal-head [data-go=close]').click();
  state.warning=target+': '+targetError;
  state.job.smart='partial';
  state.job.message='SMART data incomplete.';
  await refresh();
  assert.match(await summary.innerText(),cs?/neúplné údaje/:/incomplete readings/);
  await summary.locator('[data-go=maintenance]').click();
  assert.match(await workspace.locator('[data-check=smart] .status').innerText(),cs?/Neúplné údaje/:/Incomplete readings/);
  assert.equal(await workspace.locator('.smart-row').last().locator('.status.on').count(),0);
  for(const section of ['maintenance','drives','plan','recover','history','home']){
    await open(section);
    assert.equal(await notice.count(),1,section);
    assert.doesNotMatch(await workspace.innerText(),noShare,section);
    await fits(p);
  }
  // An old successful SMART query can coexist with a current storage outage.
  state.job.smart='ok';
  state.job.message='SMART check complete';
  state.warning='';
  await refresh();
  assert.equal(await notice.count(),1);
  assert.equal(await workspace.locator('.success-band').count(),0);
  assert.match(await summary.innerText(),cs?/Obsah záloh se neověřoval/:/Backup contents were not verified/);
  state.job.smart='problem';
  state.job.status='error';
  state.job.message='SMART reported a drive problem.';
  await refresh();
  assert.equal(await workspace.locator('.smart-summary.danger').count(),1);
  assert.match(await summary.innerText(),cs?/problém s diskem/:/drive problem/);
  state.job={action:'check',running:false,status:'error',message:target+': '+legacy,logs:[target+': '+legacy]};
  state.warning=target+': '+targetError;
  state.direct[target]={mode:'local'};
  state.mounts.push({...disk,writable:false});
  await refresh();
  assert.match(await notice.innerText(),cs?/Na cíl nelze zapisovat/:/Destination is read-only/);
  assert.doesNotMatch(await workspace.innerText(),/USB|SSD fallback/);
  assert.doesNotMatch(await workspace.innerText(),noShare);
  await workspace.locator('[data-go=logs]:visible').first().click();
  assert.doesNotMatch(await p.locator('#job-log').innerText(),noShare);
  assert.match(await p.locator('#job-log').innerText(),cs?/na něj nelze zapisovat/:/unavailable or read-only/);
  await p.locator('dialog .modal-head [data-go=close]').click();
  state.mounts[1].writable=true;
  state.warning='Wrong backup disk or key. No operation was performed.';
  await refresh();
  assert.equal(await notice.count(),0);
  assert.match(await workspace.innerText(),cs?/Nesprávný zálohovací disk/:/Wrong backup disk/);
}
async function quickChecks(p,state,cs){
  const calls=[];
  await p.route(/\/api\/(quick-check|check)$/,route=>{
    const req=route.request(),action=req.url().split('/').pop(),body=req.postDataJSON();
    calls.push([action,body,req.headers()['x-restic-ui']]);
    state.job={action,running:true,status:'running',target:body.target,logs:[],
      message:action==='quick-check'?'Checking backup structure and samples':''};
    return route.fulfill({json:{ok:true}});
  });
  const reset=fixture();
  for(const key of Object.keys(state))delete state[key];
  const maintenance={config:{integrity:true,sample:true,smart:true,notify:true},last:{},disks:{}};
  Object.assign(state,reset,{maintenance});
  const refresh=()=>p.evaluate(()=>refresh(true));
  const open=name=>p.evaluate(name=>navigate(name),name);
  const go=name=>p.locator('[data-go="'+name+'"]:visible').last().click();
  const result=p.locator('.quick-result');
  await refresh();
  await open('home');
  // A ready destination is enough, even before a history entry is cached.
  await go('quick-check');
  await p.locator('.quick-result[data-status=running]').waitFor();
  assert.deepEqual(calls,[['quick-check',{},'1']]);
  assert.doesNotMatch(await result.innerText(),/SHA-256|integrit/i);
  assert.equal(await result.locator('progress[value]').count(),0);
  const partial={status:'partial',sets:1,archives:1,samples:0,bytes:0,unfinished:1,skipped:6,missing:2,limited:true};
  state.job={action:'quick-check',running:false,status:'partial',quick:partial,message:'Quick check incomplete',logs:[]};
  maintenance.last.integrity={...partial,time:state.now,mode:'quick'};
  await refresh();
  assert.equal(await p.locator('.quick-result.warn[data-status=partial]').count(),1);
  assert.match(await result.innerText(),cs?/neúplná.*|Vynecháno 6/:/incomplete.*|Skipped 6/);
  assert.match(await result.innerText(),cs?/Vynecháno 6.*Chybí 2.*limit kontroly/:/Skipped 6.*Missing 2.*limit reached/);
  assert.equal(await p.locator('.success-band').count(),0);
  await fits(p);
  await open('maintenance');
  const auto=p.locator('[data-check=integrity]');
  assert.match(await auto.innerText(),cs?/Rychlá kontrola/:/Quick check/);
  assert.doesNotMatch(await auto.innerText(),/SHA-256/);
  assert.match(await auto.locator('.status').innerText(),cs?/Neúplná kontrola/:/Incomplete check/);
  assert.ok(await p.isDisabled('[data-go=full-check]'));
  state.job={action:'test-restore',status:'partial',sample:partial,message:'Quick check incomplete',running:false,logs:[]};
  await refresh();
  assert.match(await result.innerText(),cs?/Zkušební obnova je neúplná/:/Restore test incomplete/);
  state.job={action:'quick-check',running:false,status:'error',message:'Quick check failed.',logs:[]};
  await refresh();
  assert.equal(await p.locator('.quick-result.danger[data-status=error]').count(),1);
  assert.match(await result.innerText(),cs?/nezdařila/:/failed/);
  state.job={action:'quick-check',running:false,status:'success',logs:[],message:'Quick check complete',
    quick:{status:'ok',sets:1,archives:1,samples:2,bytes:512000,limited:false}};
  await refresh();
  assert.match(await result.innerText(),cs?/Vzorků 2.*512 kB/:/Samples 2.*512 kB/);
  assert.doesNotMatch(await result.innerText(),/SHA-256|integrit/i);
  await open('drives');
  await go('disk2');
  await fits(p);
  await go('quick-check-0');
  await p.locator('.quick-result[data-status=running]').waitFor();
  assert.deepEqual(calls.at(-1),['quick-check',{target},'1']);
  state.job=fixture().job;
  state.history=[{id:'a'.repeat(32),format:'files',sources:[source],source,target,bytes:1234,time:state.now,size:1}];
  await refresh();
  await open('history');
  await go('quick-check');
  await p.locator('.quick-result[data-status=running]').waitFor();
  assert.deepEqual(calls.at(-1),['quick-check',{},'1']);
  state.job=fixture().job;
  await refresh();
  await open('maintenance');
  await p.evaluate(()=>{go('check');go('confirm-full-check')});
  await go('full-check');
  const accept=p.locator('#full-check-consent'),launch=p.locator('[data-go=confirm-full-check]');
  assert.match(await p.locator('dialog').innerText(),cs?/hodiny až dny/:/hours or days/);
  assert.ok(await launch.isDisabled());
  await accept.check();
  await fits(p);
  await p.keyboard.press('Escape');
  assert.equal(calls.length,3);
  await go('full-check');
  assert.ok(await launch.isDisabled());
  await accept.check();
  await launch.click();
  await p.locator('.qb-verify').waitFor();
  assert.deepEqual(calls,[['quick-check',{},'1'],['quick-check',{target},'1'],['quick-check',{},'1'],['check',{full:true},'1']]);
}
async function run(browser, locale, width) {
  const p = await browser.newPage({locale, offline:true, viewport:{width, height:760}});
  p.setDefaultTimeout(4500);
  p.setDefaultNavigationTimeout(20000);
  const cs = locale.startsWith('cs'), state = fixture(), entry = state.direct[target];
  const requests = [], errors = [];
  p.on('pageerror', e => errors.push(e.message));
  p.on('console', message => { if (message.type() === 'error' && !message.text().includes('400')) errors.push(message.text()); });
  let first = true, usbPresent = false;
  const values = {location:'Archive_A',server:'192.0.2.15',share:'share/Backup/Archive_A'};
  await p.route('**/*', route => {
    const req = route.request(), url = new URL(req.url()), file = url.pathname.slice(1);
    if (url.hostname !== 'drive.invalid') return route.abort();
    if (file === 'api/state') return route.fulfill({json:state});
    if (file === 'api/direct') {
      const payload = req.postDataJSON();
      requests.push({payload,header:req.headers()['x-restic-ui'],method:req.method()});
      if (payload.action === 'prepare') {
        Object.assign(entry, values, {mode:'pending'});
        state.ready = false;
      } else if (payload.action === 'usb' || (payload.action === 'verify' && entry.transport === 'usb')) {
        if (!usbPresent) return route.fulfill({status:400,json:{error:'USB backup requires the same local disk at both paths.'}});
        Object.assign(entry,{mode:'direct',transport:'usb',location:'Backup',server:'',share:'',error:''});
        state.ready = true;
      } else if (payload.action === 'verify' && first) {
        first = false;
        const error = 'The external archive location is unavailable or points to another folder.';
        return route.fulfill({status:400,json:{error}});
      } else {
        entry.mode = payload.action === 'local' ? 'local' : 'direct';
        state.ready = true;
      }
      return route.fulfill({json:{ok:true}});
    }
    if (file === '' || /^[a-z-]+\.(?:js|css|woff2|svg)$/.test(file))
      return route.fulfill({path:path.join(assets,file || 'index.html')});
    errors.push(file);
    return route.abort();
  });
  const go = action => p.locator('[data-go="archive-'+action+'"]');
  const dialog = mode => p.locator('#archive-setup[data-mode="'+mode+'"]');
  const refresh = () => p.evaluate(()=>refresh(true));
  const usbSetup = p.locator('#archive-setup[data-view=usb]');
  async function reviewUSB() {
    const before = requests.length;
    await go('usb-setup').click();
    const text = await usbSetup.innerText();
    for (const piece of ['USB','Supervisor','bind mount',target,'SSD',cs?'dočasné':'temporary',cs?'heslo':'password',cs?'neformátuje':'will not format'])
      assert.ok(text.includes(piece),piece);
    assert.deepEqual(await usbSetup.locator('li code').allTextContents(),['Backup',target]);
    assert.doesNotMatch(text,/CIFS|Samb|síťové úložiště|network storage/i);
    assert.equal(await p.locator('dialog input,dialog a,[data-go=archive-local],[data-go=archive-prepare]').count(),0);
    assert.equal(requests.length,before);
    await fits(p);
  }
  async function checkScope(locator) {
    const text=await locator.innerText();
    for (const piece of ['Home Assistant Core','SSL','/share','/media',cs?'výchozí databázi':'default database',cs?'mimo archiv':'outside the archive'])
      assert.ok(text.includes(piece),piece);
    assert.doesNotMatch(text,/plný archiv|full (?:Home Assistant |HA )?archive/i);
  }
  await p.goto('http://drive.invalid/');
  await p.locator('#rail [data-go=plan]').waitFor({state:'attached'});
  assert.equal(await go('open-0').count(),0);
  await p.evaluate(()=>navigate('plan'));
  await p.locator('.rule-row[data-kind=archive] > summary').click();
  await go('open-0').waitFor();
  const warnings=await p.evaluate(()=>[
    'Previous unencrypted Drive Backup archive demo is still on the system disk. In Settings > System > Backups, save it elsewhere and remove its local copy before retrying.',
    'The archived backup recovery key does not match.',
    'The configured Restic repository has changed.'
  ].map(localized));
  assert.match(warnings[0],cs?/nešifrovaný archiv Drive Backup demo.*uložte jinam/:/unencrypted Drive Backup archive demo.*save it elsewhere/);
  assert.match(warnings[1],cs?/Klíč k obnově v archivu neodpovídá/:/recovery key does not match/);
  assert.match(warnings[2],cs?/Původní úložiště se změnilo/:/repository has changed/);
  assert.match(await p.locator('.rule-row[data-kind=archive]').innerText(), cs ? /Aktivní/ : /Active/);
  await fits(p);
  await go('open-0').click();
  await dialog('local').waitFor();
  assert.match(await dialog('local').innerText(), /Zalohy\/Home_Assistant\//);
  await checkScope(dialog('local'));
  assert.match(await dialog('local').innerText(),cs?/až po přenosu a ověření/:/after the archive has been transferred and verified/);
  await reviewUSB();
  await go('back').click();
  await go('prepare').evaluate(b => {b.click(); b.click();});
  await dialog('pending').waitFor();
  assert.equal(requests.length, 1);
  assert.ok(await p.evaluate(()=>!canBackUp()));
  assert.deepEqual(await p.locator('.archive-steps dd code').allTextContents(),
    [values.location, cs ? 'Zálohy' : 'Backup', 'CIFS', values.server, values.share]);
  assert.equal(await p.locator('.archive-steps a').getAttribute('href'), '/config/storage');
  assert.equal(await p.locator('#archive-setup input[data-archive-folder]').count(), 2);
  assert.equal(await p.locator('#archive-setup input:checked').count(), 0);
  await fits(p);
  await reviewUSB();
  await go('back').click();
  assert.equal(requests.length,1);
  await go('verify').click();
  await p.locator('#modal-error .danger').waitFor();
  const error = await p.locator('#modal-error').innerText();
  assert.equal(error.includes('The external archive location'), !cs);
  assert.ok(error.trim());
  assert.equal(entry.mode, 'pending');
  await go('verify').click();
  await dialog('direct').waitFor();
  await checkScope(dialog('direct'));
  assert.match(await dialog('direct').innerText(),cs?/obě zálohy souběžně/:/both backups in parallel/);
  await p.locator('dialog .modal-head [data-go=close]').click();
  await p.evaluate(()=>navigate('settings'));
  assert.equal(await p.locator('#archive-options').count(),0);
  await p.locator('#backup-options>summary').click();
  await p.locator('#backup-options [data-go=plan]').click();
  await p.locator('.rule-row[data-kind=archive] > summary').click();
  await go('open-0').click();
  await go('revert').click();
  assert.equal(requests.length, 3);
  await fits(p);
  await go('back').click();
  await go('revert').click();
  await go('local').click();
  await dialog('local').waitFor();
  assert.deepEqual(requests,['prepare','verify','verify','local'].map(action=>({payload:{action,target},method:'POST',header:'1'})));
  assert.equal(await p.locator('.plan-target').count(), 1);
  await reviewUSB();
  state.mounts[1].dev++;
  await refresh();
  assert.ok(await go('usb').isDisabled());
  await p.locator('dialog .modal-head [data-go=close]').click();
  await go('open-0').click();
  state.mounts[1].dev++;
  await refresh();
  assert.ok(await go('prepare').isDisabled());
  await p.locator('dialog .modal-head [data-go=close]').click();
  Object.assign(entry,values,{mode:'direct'});
  await refresh();
  await go('open-0').click();
  await reviewUSB();
  await go('usb').click();
  const usbError = p.locator('#modal-error .danger');
  await usbError.waitFor();
  assert.match(await usbError.innerText(),cs?/stejný místní disk/:/same local disk/);
  assert.equal(entry.location,values.location);
  assert.equal(entry.mode,'direct');
  usbPresent=true;
  await go('usb').evaluate(b=>{b.click(); b.click();});
  await p.locator('#archive-setup[data-view=main] details').waitFor();
  assert.match(await dialog('direct').innerText(),/USB/);
  assert(await p.isDisabled('#archive-share'));
  assert.equal(await p.isChecked('#archive-share'),false);
  assert.match(await dialog('direct').innerText(),cs?/záloha se zastaví/:/backup stops/);
  // Samba labels in the independent archive contents are not storage instructions.
  const usbInstructions = await dialog('direct').evaluate(el=>{
    const copy=el.cloneNode(true);
    copy.querySelector('.archive-content').remove();
    return copy.textContent;
  });
  assert.doesNotMatch(usbInstructions,/CIFS|Samb|síťové úložiště|network storage/i);
  assert.equal(await go('usb-setup').count(),0);
  assert.equal(await go('local').count(),0);
  await dialog('direct').locator('summary').click();
  await fits(p);
  await go('revert').click();
  assert.doesNotMatch(await dialog('direct').innerText(),/CIFS|Samb|síťové úložiště|network storage/i);
  await go('back').click();
  usbPresent=false;
  await go('verify').click();
  await usbError.waitFor();
  assert.equal(entry.transport,'usb');
  assert.deepEqual(requests.slice(4),['usb','usb','verify'].map(action=>({payload:{action,target},method:'POST',header:'1'})));
  await p.locator('dialog .modal-head [data-go=close]').click();
  state.job.running=true;
  await refresh();
  assert.ok(await go('open-0').isDisabled());
  state.job.running=false;
  state.targets[target]='offline';
  await refresh();
  assert.ok(await go('open-0').isDisabled());
  assert.match(await p.locator('.rule-row[data-kind=archive]').innerText(),cs?/SSD se nepoužije/:/No SSD fallback/);
  state.jobs.push({source,target:other,enabled:true});
  state.targets[other]='ready';
  state.mounts.push({...state.mounts[1],path:other,dev:4});
  state.direct[other]={...values,mode:'error',error:'<img src=x onerror=alert(1)>'};
  await refresh();
  await p.locator('.rule-row[data-kind=archive] > summary').nth(1).click();
  await go('open-1').click();
  await dialog('error').waitFor();
  assert.equal(await p.locator('dialog img').count(), 0);
  assert.match(await dialog('error').innerText(), /<img src=x/);
  await fits(p);
  await p.locator('dialog .modal-head [data-go=close]').click();
  await p.evaluate(()=>navigate('home'));
  state.job={action:'backup',running:true,status:'running',target,logs:['Creating Home Assistant system backup','Scanning source files','Verified standalone archive: Home_Assistant/example.tar'],phases:{
    archive:{status:'running',message:'Creating Home Assistant backup (home_assistant)',progress:null},
    data:{status:'running',message:'Copying data files',sources:[source,'/media/'+'LongDrive'.repeat(10)],progress:37.8}
  }};
  await refresh();
  const panel=p.locator('.success-band'), log=p.locator('#job-log');
  const phases=p.locator('#job-log .backup-phases, .success-band.danger .backup-phases');
  await panel.locator('.rv-stats').waitFor();
  assert.equal(await panel.locator('progress').count(),1);
  assert.equal(await panel.locator('.backup-phases').count(),0);
  await panel.locator('[data-go=logs]:visible').first().click();
  await phases.waitFor();
  assert.equal(await phases.locator('progress').count(),2);
  assert.equal(await phases.locator('progress:not([value])').count(),1);
  assert.equal(await phases.locator('[data-phase=data] progress').getAttribute('value'),'37');
  state.job.elapsed_seconds=3711;
  const dataPhase=state.job.phases.data;
  const metrics=dataPhase.metrics={basis:'copy',elapsed_seconds:3665,bytes_done:42e9,bytes_per_second:1.75e6,eta_reason:'scanning'};
  dataPhase.progress=null;
  await refresh();
  assert.match(await phases.innerText(),/1 h 1 min 5 s/);
  assert.match(await phases.innerText(),cs?/1,75 MB\/s/:/1.75 MB\/s/);
  assert.match(await phases.innerText(),cs?/celkovou velikost/:/total size/);
  assert.equal(await phases.locator('progress[value]').count(),0);
  Object.assign(metrics,{total_bytes:111e9,eta_reason:null,eta_seconds:80,files_done:4,total_files:10});
  dataPhase.progress=37.8;
  await refresh();
  assert.match(await phases.innerText(),cs?/Odhad dokončení/:/Estimated finish/);
  assert.match(await phases.innerText(),/2 min/);
  Object.assign(metrics,{eta_reason:'stalled',bytes_per_second:0});
  await refresh();
  assert.doesNotMatch(await phases.innerText(),/Odhad dokončení|Estimated finish/);
  assert.match(await phases.innerText(),/0 B\/s/);
  for(const s of [target,source,'37 %',cs?'Vytvářím zálohu Home Assistantu':'Creating Home Assistant backup',cs?'Kopíruji datové soubory':'Copying data files'])
    assert.ok((await phases.innerText()).includes(s),s);
  await fits(p);
  await log.waitFor();
  assert.match(await log.innerText(),cs?/Vytvářím systémovou zálohu Home Assistantu/:/Creating Home Assistant system backup/);
  assert.match(await log.innerText(),cs?/Procházím zdrojové soubory/:/Scanning source files/);
  assert.match(await log.innerText(),cs?/Ověřený archiv Home Assistantu · Home_Assistant\/example\.tar/:/Verified standalone archive: Home_Assistant\/example\.tar/);
  state.job.logs.push('Scanned 15000 items','Copying files: 1000000000 / 3000000000 bytes');
  await refresh();
  assert.match(await log.innerText(),cs?/počet položek 15\s000/:/items checked 15,000/);
  assert.match(await log.innerText(),cs?/Kopíruji soubory · 1 GB \/ 3 GB/:/Copying files · 1 GB \/ 3 GB/);
  state.job.phases.data.progress=100;
  state.job.phases.archive={status:'success',message:'Home Assistant archive verified',progress:100};
  await refresh();
  assert.equal(await log.locator('[data-status=success]').count(),1);
  assert.equal(await log.locator('progress').getAttribute('value'),'99');
  assert.ok(!(await log.innerText()).includes('100 %'));
  await fits(p);
  state.job.phases.data={...state.job.phases.data,status:'success',message:'File copy verified'};
  await refresh();
  assert.equal(await log.locator('progress').count(),0);
  assert.match(await log.innerText(),cs?/Dokončuji kontrolu/:/Finishing verification/);
  assert.match(await log.innerText(),cs?/Kopie souborů je ověřená/:/File copy verified/);
  assert.doesNotMatch(await panel.innerText(),/Záloha dokončena|Backup complete/);
  await p.locator('dialog .modal-head [data-go=close]').click();
  state.job.running=false;
  state.job.status='error';
  state.job.message='A disk changed during the operation.';
  state.job.phases.archive={status:'error',message:'<img src=x onerror=alert(1)>'};
  state.job.phases.data.status='running';
  await refresh();
  assert.equal(await phases.locator('img,progress').count(),0);
  assert.match(await phases.innerText(),cs?/Přerušeno/:/Interrupted/);
  assert.match(await phases.innerText(),cs?/Chyba/:/Failed/);
  await fits(p);
  const file='/media/Photos/private-<img src=x onerror=alert(1)> & "á" '+ 's'.repeat(200);
  const incomplete='Incomplete backup. Could not read all source files.';
  state.job.phases.archive={status:'success',message:'Home Assistant archive verified'};
  state.job.phases.data={status:'error',message:incomplete,sources:[source]};
  state.job.message=incomplete;
  state.job.read_errors=[{
    target,dry_run:false,counts:{io:3,missing:1},
    examples:[{reason:'io',path:file,during:'copy'},{reason:'missing',path:file,during:'scan'}]
  }];
  await refresh();
  const dataFailure=panel.locator('[data-phase=data]');
  assert.match(await dataFailure.innerText(),cs?/Chyby čtení · 4.*Protokol úlohy/:/Read errors · 4.*Job log/);
  assert.doesNotMatch(await p.locator('#workspace').innerText(),/private-|ab12cd34ef56/);
  await panel.locator('[data-go=logs]:visible').first().click();
  const reports=log.locator('.read-report');
  await reports.first().waitFor();
  assert.equal(await reports.count(),1);
  assert.equal(await log.locator('img,script').count(),0);
  assert.deepEqual(await reports.locator('li code').allTextContents(),[file,file]);
  assert.deepEqual(await reports.locator('dt b').allTextContents(),['3','1']);
  assert.match(await reports.innerText(),cs?/Kopii souborů se nepodařilo dokončit/:/The file copy did not finish/);
  assert.doesNotMatch(await reports.innerText(),/snímek|snapshot/i);
  state.job.read_errors[0].snapshot='ab12cd34ef56';
  await refresh();
  assert.doesNotMatch(await reports.innerText(),/ab12cd34ef56|snímek|snapshot/i);
  delete state.job.read_errors[0].snapshot;
  assert.match(await reports.innerText(),cs?/napájení a stav disku/:/power and health/);
  assert.match(await reports.innerText(),cs?/Jeden soubor může způsobit více chyb/:/One file may cause multiple errors/);
  await fits(p);
  // The job log stays open when another destination finishes its dry run.
  state.job.target=other;
  state.job.phases.data={status:'waiting',message:'',sources:[source]};
  state.job.read_errors.push({target:other,dry_run:true,
    counts:{denied:1,changed:2,unsupported:3,corrupt:4,other:3,invalid:2},
    examples:Array.from({length:10},(_,i)=>({reason:'denied',path:file+i,during:'scan'}))});
  await refresh();
  assert.equal(await reports.count(),2);
  assert.ok((await reports.nth(1).innerText()).includes(other));
  assert.equal(await reports.nth(1).locator('li').count(),8);
  assert.equal(await reports.nth(1).locator('dt').count(),6);
  assert.match(await reports.nth(1).innerText(),cs?/Neplatný argument \(EINVAL\)/:/Invalid argument \(EINVAL\)/);
  assert.match(await reports.nth(1).innerText(),cs?/Kopírování souborů nezačalo/:/File copying did not start/);
  assert.doesNotMatch(await reports.nth(1).innerText(),/ab12cd34ef56|Neúplný snímek|Incomplete snapshot/);
  assert.match(await dataFailure.innerText(),cs?/odhadu místa · 15/:/space estimate · 15/);
  assert.match(await panel.innerText(),cs?/Chyby čtení · 19/:/Read errors · 19/);
  assert.doesNotMatch(await p.locator('#workspace').innerText(),/private-|ab12cd34ef56/);
  await fits(p);
  state.job.read_errors=[{target:other,dry_run:false,counts:{},examples:[]}];
  await refresh();
  assert.equal(await reports.locator('li').count(),0);
  assert.match(await reports.innerText(),cs?/Kopii souborů se nepodařilo dokončit/:/The file copy did not finish/);
  assert.doesNotMatch(await dataFailure.innerText(),/· 0/);
  await p.locator('dialog .modal-head [data-go=close]').click();
  await reports.first().waitFor({state:'detached'});
  delete state.job.read_errors;
  delete state.job.phases;
  state.job.running=true;
  state.job.status='running';
  state.job.message='Preparing the Home Assistant archive';
  await refresh();
  assert.equal(await panel.locator('.rv-stats').count(),1);
  assert.equal(await panel.locator('progress[value]').count(),0);
  assert.equal(await panel.locator('.rv-amount span').count(),0);
  assert.doesNotMatch(await panel.innerText(),/NaN|undefined|%/);
  await p.evaluate(()=>navigate('drives'));
  await p.locator('.dbx-card[data-go=disk0]').click();
  await checkScope(p.locator('dialog[open]'));
  await p.locator('dialog .modal-head [data-go=close]').click();
  await fits(p);
  await p.evaluate(()=>navigate('guide'));
  await checkScope(p.locator('.pane.guide'));
  await fits(p);
  await smartAndStorage(p,state,cs);
  await quickChecks(p,state,cs);
  assert.deepEqual(errors,[]);
  await p.close();
  console.log(locale,width,'OK');
}
(async()=>{
  const browser = await chromium.launch({executablePath:process.env.CHROMIUM_PATH});
  try {
    for (const [locale,width] of [['cs-CZ',320],['en-US',390],['cs-CZ',1250]]) await run(browser,locale,width);
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
