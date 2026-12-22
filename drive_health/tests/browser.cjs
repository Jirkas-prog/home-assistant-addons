// Run with Node and Playwright. Chromium sees only locally fulfilled requests and sample data.
// Set DRIVE_HEALTH_ASSETS=1 to export the English catalog and the original app icon as well.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {chromium}=require('playwright');
const root=path.resolve(__dirname,'..');
const base='https://drive-health.invalid/ingress/demo/';
const assets=path.join(root,'app','static');
const output=path.resolve(root,'..','artifacts');
const fixture=()=>({
  version:'0.1.1',interval:60,running:false,mqtt:true,
  drives:[
    {label:'System SSD',model:'Samsung 970 EVO Plus',device:'/dev/nvme0n1',transport:'NVMe',capacity:1e12,status:'ok',
      temperature:37,hours:6240,cycles:182,attributes:{wear_percent:6,spare_percent:100,spare_threshold_percent:10,unsafe_shutdowns:2,
        media_errors:0,error_log_entries:0,data_read_bytes:12.36e12,data_written_bytes:8.19e12}},
    {label:'Media library',model:'WD Red Plus',device:'/dev/sda',transport:'SATA',capacity:4e12,status:'ok',
      temperature:32,hours:8317,cycles:95,attributes:{reallocated_sectors:0,pending_sectors:0,offline_uncorrectable:0,
        reported_uncorrectable:0,crc_errors:0,ata_errors:0}},
    {label:'Backup drive',model:'Seagate IronWolf',device:'/dev/sdb',transport:'USB',capacity:6e12,status:'standby',reason:'standby',
      temperature:null,hours:null,cycles:null,attributes:{}}
  ].map((d,i)=>{
    const id=String(i+1).repeat(20);
    return {reason:'',...d,id,entity:'binary_sensor.drive_health_'+id+'_smart',checked:'2026-12-17T09:18:00Z',
      attributes:Object.entries(d.attributes).map(([name,value])=>({name,value}))};
  })
});
async function screenshot(page,lang){
  fs.mkdirSync(output,{recursive:true});
  await page.evaluate(()=>document.fonts.ready);
  const height=Math.ceil(await page.locator('#main').evaluate(el=>el.getBoundingClientRect().bottom));
  await page.setViewportSize({width:1480,height});
  const cdp=await page.context().newCDPSession(page);
  for(const format of (lang==='en'?['png','jpeg','webp']:['png'])){
    const file=path.join(output,'Drive-Health-catalog-'+lang+'.'+(format==='jpeg'?'jpg':format));
    const {data}=await cdp.send('Page.captureScreenshot',{format,...format==='png'?{}:{quality:93}});
    const content=Buffer.from(data,'base64');
    assert(content.length<3_000_000);
    fs.writeFileSync(file,content);
    console.log(path.basename(file),1480,height,content.length);
  }
  await cdp.detach();
  if(lang!=='en')return;
  const svg=await page.locator('.brand svg').evaluate(svg=>{
    const source=svg.cloneNode(true);
    source.setAttribute('width','256');
    source.setAttribute('height','256');
    return new XMLSerializer().serializeToString(source);
  });
  fs.writeFileSync(path.join(output,'Drive-Health-icon.svg'),svg);
  const render=await page.context().newPage();
  await render.setViewportSize({width:256,height:256});
  await render.setContent('<style>body{margin:0}svg{display:block}</style>'+svg);
  await render.screenshot({path:path.join(root,'icon.png'),omitBackground:true});
  await render.close();
}
async function check(browser,lang,width){
  const cs=lang==='cs', mobile=width<=880;
  const context=await browser.newContext({locale:cs?'cs-CZ':'en-GB',timezoneId:'Europe/Prague',
    viewport:{width,height:900},offline:true,serviceWorkers:'block'});
  context.setDefaultTimeout(25000);
  const page=await context.newPage();
  const problems=[],writes=[];
  let model=fixture(),failure=null,offline=false;
  if(cs)model.drives.forEach((drive,i)=>{drive.label=['Systémové SSD','Média','Zálohovací disk'][i]});
  page.on('pageerror',e=>problems.push(e.message));
  await page.route('**/*',async route=>{
    const req=route.request(), url=req.url();
    if(!url.startsWith(base)){problems.push('Unexpected request');return route.abort()}
    const endpoint=url.slice(base.length);
    if(endpoint==='api/state')return offline?route.abort():route.fulfill({json:model});
    if(endpoint.startsWith('api/')){
      const action=endpoint.slice(4),data=req.postDataJSON();
      writes.push({action,data,header:req.headers()['x-drive-health'],method:req.method()});
      if(failure)return route.fulfill({status:failure==='save_failed'?503:409,json:{error:failure}});
      if(action==='settings')model.interval=data.interval;
      else if(action==='refresh'||action==='rebind')model.running=true;
      else problems.push('Unexpected API action: '+action);
      return route.fulfill({json:{ok:true}});
    }
    const filename=endpoint||'index.html';
    if(!/^(?:index\.html|app\.js|styles\.css|dm-sans-latin(?:-ext)?\.woff2)$/.test(filename)){
      problems.push('Unexpected asset: '+filename);return route.abort();
    }
    return route.fulfill({path:path.join(assets,filename),headers:{
      'content-security-policy':"default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'"
    }});
  });
  const click=name=>page.locator(`button[data-action="${name}"]:visible`).first().click();
  const nav=async name=>{
    if(mobile)await click('menu');
    await page.locator(`#rail nav [data-action="${name}"]`).click();
    assert.equal(await page.locator('#rail [aria-current=page]').getAttribute('data-action'),name);
  };
  const sync=()=>page.evaluate(()=>refresh(true));
  const fits=async step=>assert.deepEqual(await page.evaluate(()=>[
    document.documentElement,...document.querySelectorAll('#mast,#main,#view,.panel,.drive-card,dialog[open]')
  ].filter(el=>el.scrollWidth>el.clientWidth+1).map(el=>[el.id||el.className,el.clientWidth,el.scrollWidth])),[],step);
  const posted=(action,data)=>assert.deepEqual(writes.at(-1),{action,data,header:'1',method:'POST'});
  try{
    await page.goto(base);
    await page.waitForSelector('#detail');
    assert.equal(await page.title(),'Drive Health');
    assert.equal(await page.locator('html').getAttribute('lang'),lang);
    const cards=page.locator('.drive-card');
    assert.equal(await cards.count(),3);
    assert.equal(await page.locator('.drive-card .badge.ok').count(),2);
    assert.equal(await page.locator('.drive-card .badge.standby').count(),1);
    assert.match(await page.locator('#detail').innerText(),/37 °C/);
    assert.match(await page.locator('.attributes').innerText(),cs?/Opotřebení/:/Percentage used/);
    assert.match(await page.locator('.attributes').innerText(),cs?/12,36 TB/:/12\.36 TB/);
    await fits('overview');
    if(process.env.DRIVE_HEALTH_ASSETS==='1'&&width===1480)await screenshot(page,lang);
    await cards.nth(1).click();
    await sync();
    assert.match(await page.locator('#detail').innerText(),/WD Red Plus/);
    model.drives.unshift(model.drives.pop());await sync();
    assert.match(await page.locator('#detail').innerText(),/WD Red Plus/);
    model.drives.push(model.drives.shift());await sync();
    await cards.nth(2).click();
    assert.match(await page.locator('#detail').innerText(),cs?/klidovém režimu/:/standby/i);
    assert.equal(await page.locator('.metrics dd').first().textContent(),'—');
    assert.equal(writes.length,0);
    await nav('connect');
    assert.match(await page.locator('#view').innerText(),/binary_sensor\.drive_health_11111111111111111111_smart/);
    assert.match(await page.locator('#view').innerText(),/Drive Backup/);
    await fits('integration');
    await nav('guide');
    assert.match(await page.locator('#view').innerText(),cs?/Ochranný režim/:/protection mode/);
    await fits('guide');
    await nav('settings');
    const input=page.locator('#interval'),save=page.locator('[data-save]');
    for(const n of ['14','15.5','1441','']){
      await input.fill(n);assert.ok(await save.isDisabled());
    }
    for(const interval of [15,1440]){
      await input.fill(String(interval));
      await sync();
      assert.equal(await input.inputValue(),String(interval));
      assert.ok(await save.isEnabled());
      await save.click();
      await page.waitForFunction(n=>state.interval===n&&!pending,interval);
      posted('settings',{interval});
    }
    await input.fill('80');model.interval=90;await sync();
    assert.equal(await input.inputValue(),'80');assert.ok(await save.isDisabled());
    await nav('settings');
    assert.equal(await input.inputValue(),'90');
    failure='save_failed';await input.fill('94');await save.click();
    await page.waitForSelector('#feedback .problem');
    assert.equal(model.interval,90);failure=null;
    await fits('settings');
    await nav('overview');
    await click('refresh');
    await page.waitForFunction(()=>state.running);
    posted('refresh',{});
    assert.ok(await page.locator('[data-action=refresh]').isDisabled());
    model.running=false;await sync();
    if(width<=570)await click('search');
    await page.fill('#search','red plus');
    assert.equal(await cards.count(),1);
    await page.fill('#search','missing');
    await page.locator('#view [data-action=reset-search]').click();
    assert.equal(await cards.count(),3);
    await click('theme');await click('language');
    assert.equal(await page.locator('html').getAttribute('lang'),cs?'en':'cs');
    assert.ok(await page.locator('body.light').count());
    await page.reload();await page.waitForSelector('#detail');
    assert.equal(await page.locator('html').getAttribute('lang'),cs?'en':'cs');
    assert.ok(await page.locator('body.light').count());
    await click('language');
    model.drives[0]={...model.drives[0],status:'unknown',reason:'unsupported',label:'<img src=x onerror=alert(1)>',
      attributes:[{name:'<script>bad</script>',value:5}],entity:'<img src=secret>'};
    await sync();
    assert.equal(await page.locator('#main img,#main script,aside img').count(),0);
    assert.equal(await cards.first().locator('.unknown').count(),1);
    assert.equal(await page.locator('[data-action=rebind]').count(),0);
    await fits('unknown');
    model.drives[0].status='problem';model.drives[0].reason='critical_warning';await sync();
    assert.equal(await cards.first().locator('.problem').count(),1);
    assert.match(await page.locator('#detail').innerText(),cs?/kritické varování/:/critical warning/);
    model.drives[0].reason='identity_changed';model.drives[0].status='unknown';await sync();
    const before=writes.length;
    await click('rebind');
    assert.ok(await page.locator('[data-action=accept]').isDisabled());
    await page.check('#verified');
    await fits('replacement');
    // The disk changed after the last poll. Confirmation must check the state once more.
    model.drives[0].device='/dev/sdz';await click('accept');
    await page.waitForFunction(()=>document.querySelector('#verified')?.checked===false);
    assert.ok(await page.locator('[data-action=accept]').isDisabled());
    assert.equal(await page.isChecked('#verified'),false);
    await click('cancel');
    assert.equal(writes.length,before);
    await click('rebind');await page.check('#verified');await click('accept');
    await page.waitForFunction(()=>state.running);
    posted('rebind',{id:model.drives[0].id,confirm:true});
    model.running=false;model.drives=[];await sync();
    await page.waitForSelector('.empty');
    await fits('empty');
    assert.match(await page.locator('.empty').innerText(),cs?/Přidejte první disk/:/Add your first drive/);
    await page.locator('#view [data-action=guide]').click();
    await page.waitForSelector('.legend');
    offline=true;await sync();await page.waitForSelector('#connection .problem');
    model=fixture();offline=false;await sync();
    assert.equal(await page.locator('#connection .problem').count(),0);
    assert.deepEqual(problems,[]);
    console.log('Drive Health UI OK',lang,width);
  }catch(error){console.error(lang,width,error.message,problems);throw error}
  finally{await context.close()}
}
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||undefined,headless:true});
  try{
    for(const lang of ['en','cs'])for(const width of [1480,390,320])await check(browser,lang,width);
  }finally{await browser.close()}
})().catch(error=>{console.error(error);process.exitCode=1});
