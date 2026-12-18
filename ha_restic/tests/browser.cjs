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
    'ha-restic-backup:test-amd64','python','-B','/tests/browser_bridge.py'],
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
    let onlySource=true;
    p.on('pageerror',e=>problems.push(e.message));
    p.on('console',m=>{if(m.type()==='error')problems.push(m.text())});
    await p.route('**/*',async route=>{
      const r=route.request();
      if(!r.url().startsWith('http://restic.test/ingress/test/'))return route.abort();
      const rsp=await exchange({url:r.url(),method:r.method(),body:r.postData(),headers:r.headers()});
      if(onlySource&&r.url().endsWith('/api/state')){
        const data=JSON.parse(Buffer.from(rsp.body,'base64'));
        data.mounts=data.mounts.filter(d=>d.path==='/media/source');
        return route.fulfill({status:rsp.status,json:data});
      }
      await route.fulfill({...rsp,body:Buffer.from(rsp.body,'base64')});
    });
    p.setDefaultTimeout(45000);
    await p.goto('http://restic.test/ingress/test/');
    const go=name=>p.locator('[data-go='+name+']:visible').last().click();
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
    await p.reload();
    await p.locator('.restore-btn').first().click();
    await p.selectOption('#destination','/share/replaced');
    await p.check('#empty-root');
    await go('restore-submit');
    await p.getByText('Obnova dokončena',{exact:true}).waitFor();
    await go('language');
    await p.getByText('Restore complete',{exact:true}).waitFor();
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
