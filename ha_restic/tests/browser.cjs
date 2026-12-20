// Run after scripts/test_docker.py amd64. No host drive is exposed to the app.
const {chromium}=require('playwright');
const {spawn}=require('node:child_process');
const readline=require('node:readline');
const assert=require('node:assert/strict');

(async()=>{
  const io=spawn('docker',['run','--rm','--pull=never','-i','--network','none',
    '--mount','type=bind,source='+__dirname+',target=/tests,readonly',
    '--tmpfs','/media/source:size=32m','--tmpfs','/share/dest:size=2g',
    '--tmpfs','/share/replaced:size=2g','--tmpfs','/data:size=128m',
    '-e','TZ=Europe/Prague','-e','PYTHONPATH=/app','-e','HA_RESTIC_INTEGRATION=1',
    'ha-restic-backup:test-0100-amd64','python','-B','/tests/browser_bridge.py'],
    {stdio:['pipe','pipe','inherit'],windowsHide:true});
  const waiting=[];
  const lines=readline.createInterface({input:io.stdout});
  lines.on('line',line=>waiting.shift().resolve(JSON.parse(line)));
  lines.on('close',()=>waiting.splice(0).forEach(w=>w.reject(Error('Test container stopped'))));
  function exchange(value){
    return new Promise((resolve,reject)=>{
      waiting.push({resolve,reject});
      io.stdin.write(JSON.stringify(value)+'\n');
    });
  }
  let browser;
  try{
    browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||undefined,headless:true});
    const p=await browser.newPage({locale:'cs-CZ',viewport:{width:1250,height:875}});
    const problems=[];
    let onlySource=true,missingSource=false;
    const requests=[];
    p.on('pageerror',e=>problems.push(e.message));
    p.on('console',m=>{if(m.type()==='error')problems.push(m.text())});
    await p.route('**/*',async route=>{
      const r=route.request();
      if(!r.url().startsWith('http://restic.test/ingress/test/'))return route.abort();
      if(r.method()==='POST')requests.push([r.url().split('/').pop(),r.postDataJSON()]);
      const rsp=await exchange({url:r.url(),method:r.method(),body:r.postData(),headers:r.headers()});
      if((onlySource||missingSource)&&r.url().endsWith('/api/state')){
        const data=JSON.parse(Buffer.from(rsp.body,'base64'));
        if(onlySource)data.mounts=data.mounts.filter(d=>d.path==='/media/source');
        if(missingSource){
          // Simulate the missing original without unmounting any host volume.
          data.mounts=data.mounts.filter(d=>d.path!=='/media/source');
          data.targets['/share/dest']='offline';
          data.setup='offline';
          data.ready=false;
        }
        return route.fulfill({status:rsp.status,json:data});
      }
      await route.fulfill({...rsp,body:Buffer.from(rsp.body,'base64')});
    });
    p.setDefaultTimeout(45000);
    await p.goto('http://restic.test/ingress/test/');
    const go=name=>p.locator('[data-go='+name+']:visible').last().click();
    const capture=async name=>{
      if(process.env.RESTIC_UI_PREVIEWS==='1')await p.screenshot({path:'artifacts/'+name+'.png',animations:'disabled'});
    };
    await p.getByText('První nastavení',{exact:true}).waitFor();
    await go('next');
    assert.equal(await p.inputValue('#source'),'/media/source');
    assert.equal(await p.inputValue('#target'),'');
    await p.getByRole('button',{name:'Uložit zdroj bez cíle',exact:true}).click();
    await p.locator('.status.wait').waitFor();
    const waitingState=await p.evaluate(()=>fetch('api/state').then(r=>r.json()));
    assert.deepEqual(waitingState.jobs,[{source:'/media/source',target:'',enabled:false}]);
    assert.equal(waitingState.setup,'waiting');
    assert(!waitingState.config.enabled&&!waitingState.config.accepted&&!waitingState.ready);
    onlySource=false;
    await p.reload();
    await p.locator('.status.wait').waitFor();
    assert.equal(await p.locator('.drive-pair').count(),1);
    await go('wizard');
    await go('next');
    assert.equal(await p.inputValue('#source'),'/media/source');
    assert(await p.locator('#source').isDisabled());
    assert.equal(await p.locator('[data-go=save-source]').count(),0);
    await p.selectOption('#target','/share/dest');
    await go('next');
    assert.equal(await p.inputValue('#schedule'),'01:00');
    assert.equal(await p.inputValue('#reserve_gb'),'50');
    await p.fill('#reserve_gb','1');
    await go('next');
    assert(await p.locator('[data-go=next]').isDisabled());
    await p.check('#accepted');
    await go('next');
    await p.getByText('Repozitář ověřen',{exact:true}).waitFor();
    await go('backup');
    await p.locator('.restore-btn:enabled').first().waitFor();
    await go('check');
    await p.getByText('Kontrola dokončena',{exact:true}).waitFor();
    await p.locator('#rail [data-go=plan]').click();
    await go('plan-edit');
    await p.uncheck('#rule-days input[value="7"]');
    await p.fill('#keep_daily','9');
    await p.fill('#keep_weekly','5');
    await go('save-plan');
    await p.locator('dialog').waitFor({state:'hidden'});
    await p.reload();
    await p.locator('#rail [data-go=plan]').click();
    await go('plan-edit');
    assert.equal(await p.inputValue('#keep_daily'),'9');
    assert.equal(await p.inputValue('#keep_weekly'),'5');
    assert(!await p.isChecked('#rule-days input[value="7"]'));
    await p.locator('dialog .modal-head [data-go=close]').click();
    const saved=await p.evaluate(()=>fetch('api/state').then(r=>r.json()));
    assert.deepEqual(saved.config.policy,{keep_daily:9,keep_weekly:5,weekdays:[1,2,3,4,5,6]});
    assert.equal(saved.history.length,1);
    missingSource=true;
    await p.reload();
    await p.locator('.restore-btn').first().click();
    assert(!await p.isChecked('#empty-root'));
    await p.check('#empty-root');
    await p.locator('#restore-version:visible').waitFor();
    const version=await p.inputValue('#restore-version');
    assert.match(version,/^[a-f0-9]{32}$/);
    await p.locator('dialog [data-go=close]').first().click();
    await go('drives');
    await p.locator('.drive-pair .status.bad').waitFor();
    assert.match(await p.locator('.pair-recovery').innerText(),/Poslední záloha/);
    await capture('replacement-drives-cs');
    await go('pair-replace-0');
    assert.equal(await p.inputValue('#restore-source'),'/media/source');
    assert.equal(await p.inputValue('#restore-version'),version);
    assert.deepEqual(await p.locator('#destination option').evaluateAll(opts=>opts.map(o=>o.value)),['','/share/replaced']);
    await p.selectOption('#destination','/share/replaced');
    await capture('replacement-select-cs');
    await go('restore-submit');
    await p.locator('#confirm-replacement').waitFor();
    assert.equal(requests.at(-1)[0],'plan-restore');
    const selection=requests.at(-1)[1];
    assert.equal(selection.id,version);
    assert.equal(selection.empty_root,true);
    assert.equal(selection.source,'/media/source');
    assert.equal(selection.target,'/share/dest');
    assert.equal(selection.destination,'/share/replaced');
    assert.equal(typeof selection.expected_device,'number');
    assert.equal(requests.filter(([action])=>action==='restore').length,0);
    assert.equal(await p.locator('.replacement-sizes dd').count(),4);
    assert.match(await p.locator('dialog .summary-pair').innerText(),/\/share\/replaced/);
    assert(await p.locator('[data-go=write-replacement]').isDisabled());
    await capture('replacement-review-cs');
    await p.check('#confirm-replacement');
    await go('write-replacement');
    await p.getByText('Data jsou obnovena a ověřena',{exact:true}).waitFor();
    assert.equal(requests.at(-1)[0],'restore');
    assert.deepEqual(Object.keys(requests.at(-1)[1]),['token']);
    assert(requests.at(-1)[1].token);
    assert(await p.locator('[data-go=backup]').isDisabled());
    assert(await p.locator('[data-go=finish-replacement]').isDisabled());
    assert.match(await p.locator('.replacement-panel').innerText(),/Média/);
    await capture('replacement-remount-cs');
    await p.reload();
    await p.locator('#replacement-heading').waitFor();
    const replacementState=await p.evaluate(()=>fetch('api/state').then(r=>r.json()));
    assert.equal(replacementState.replacement.status,'verified');
    assert.equal(replacementState.replacement.can_finish,false);
    assert.equal(replacementState.config.enabled,false);
    await go('language');
    await p.getByText('Data restored and verified',{exact:true}).waitFor();
    await go('drives');
    assert(await p.locator('[data-go=pair-toggle-0]').isDisabled());
    assert(await p.locator('[data-go=pair-edit-0]').isDisabled());
    assert(await p.locator('[data-go=pair-remove-0]').isDisabled());
    assert(await p.locator('[data-go=pair-add]').isDisabled());
    await p.setViewportSize({width:360,height:800});
    assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    await p.setViewportSize({width:1250,height:875});
    // The disposable bridge cannot move this volume onto the original mount.
    // Cancelling unlocks settings but must not remove data or restart scheduling.
    await go('cancel-replacement');
    await p.locator('dialog [data-go=confirm-cancel-replacement]').waitFor();
    assert.equal(requests.at(-1)[0],'restore');
    missingSource=false;
    await go('confirm-cancel-replacement');
    await p.locator('#replacement-heading').waitFor({state:'detached'});
    assert.deepEqual(requests.at(-1),['cancel-replacement',{id:replacementState.replacement.id}]);
    const cancelled=await p.evaluate(()=>fetch('api/state').then(r=>r.json()));
    assert.equal(cancelled.replacement,null);
    assert.equal(cancelled.config.enabled,false);
    // An ordinary copy remains available without the replacement workflow.
    await p.locator('.restore-btn:enabled').first().click();
    assert(!await p.isChecked('#empty-root'));
    await p.selectOption('#destination','/share/replaced');
    await go('restore-submit');
    await p.locator('.success-band').filter({hasText:'/share/replaced/restored/'}).waitFor();
    await p.getByText('Restore complete',{exact:true}).waitFor();
    assert.deepEqual(requests.at(-1),['restore',{...selection,empty_root:false}]);
    await go('drives');
    await go('pair-add');
    await p.selectOption('#pair-source','/share/replaced');
    await p.selectOption('#pair-target','/share/dest');
    assert(await p.locator('[data-go=pair-save]').isDisabled());
    await p.check('#pair-accept');
    await go('pair-save');
    await p.locator('.drive-pair .status.on').nth(1).waitFor();
    await go('pair-toggle-1');
    await p.getByText('Paused',{exact:true}).waitFor();
    await go('pair-remove-1');
    await go('pair-confirm');
    await p.locator('.drive-pair').nth(1).waitFor({state:'detached'});
    await p.reload();
    await go('drives');
    assert.equal(await p.locator('.drive-pair').count(),1);
    await p.setViewportSize({width:360,height:800});
    assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    assert.deepEqual(problems,[]);
    assert((await exchange({verify:true})).verified);
    console.log('Browser > Ingress > Restic > verified file restore OK');
  }finally{
    io.stdin.end();
    if(browser)await browser.close();
  }
})().catch(err=>{console.error(err);process.exitCode=1});
