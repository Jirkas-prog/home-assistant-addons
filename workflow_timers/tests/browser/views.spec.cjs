const {test,expect}=require('@playwright/test');
const ui=page=>page.locator('workflow-timers-card,workflow-timers-panel');
test('switcher preference is editable locally and restored on reload',async({page})=>{
  await page.goto('/preview/'+(test.info().project.name==='panel'?'?panel=1':''));
  const c=ui(page);
  await c.locator('#edit-mode').click();
  await expect(c.locator('#switcher-style')).toBeVisible();
  for(const style of ['menu','gallery','dock','tabs','menu']){
    await c.locator('#switcher-style').selectOption(style);
    await expect(c.locator('.app')).toHaveAttribute('data-switcher',style);
  }
  await c.locator('#view-menu').selectOption('groups');
  await page.reload();
  await expect(c.locator('#view-menu')).toHaveValue('groups');
  await expect(c.locator('#title')).toHaveText('My timers');
  await expect(c.locator('#switcher-style')).toBeHidden();
  await c.locator('#edit-mode').click();
  await expect(c.locator('#switcher-style')).toHaveValue('menu');
  expect(await page.evaluate(()=>localStorage.getItem('workflow-timers-demo'))).toBeNull();
});
async function open(page,switcher='tabs'){
  const panel=test.info().project.name==='panel'?'&panel=1':'';
  await page.goto('/preview/?switcher='+switcher+panel);
  await expect(ui(page).locator('.row')).toHaveCount(6);
  await ui(page).evaluate(c=>{
    window.snapshot=JSON.stringify(c.schedules);
    window.effects=[];
    for(const key of ['callApi','callWS','callService']){
      const original=c._hass[key];
      c._hass[key]=function(...args){
        if(key!=='callWS'||!['scheduler','scheduler/workflow_info','scheduler/item'].includes(args[0].type))window.effects.push(key);
        return original.apply(this,args);
      }
    }
  });
}
async function select(page,kind,view){
  const c=ui(page);
  if(kind==='menu')await c.locator('#view-menu').selectOption(view);
  else{
    if(kind==='gallery')await c.locator('.view-open').click();
    await c.locator('[data-view="'+view+'"]').click();
  }
}
for(const kind of ['tabs','menu','dock','gallery']){
  test('view switching is local, searchable and remembered / '+kind,async({page})=>{
    await page.setViewportSize({width:390,height:850});
    await open(page,kind);
    const c=ui(page);
    await select(page,kind,'dial');
    await c.locator('#search').fill('osvetleni akvaria');
    for(const view of ['dial','groups','timeline','dial']){
      await select(page,kind,view);
      await expect(c.locator('.row')).toHaveCount(view==='timeline'?6:1);
      if(view==='timeline') await expect(c.locator('#search')).toHaveCount(0);
      else await expect(c.locator('#search')).toHaveValue('osvetleni akvaria');
      expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
    }
    await c.locator('#language').selectOption('cs');
    await expect(c.locator('.dial')).toBeVisible();
    await expect(c.locator('#language')).toHaveValue('cs');
    await expect(c.locator('#search')).toHaveValue('osvetleni akvaria');
    expect(await c.evaluate(c=>JSON.stringify(c.schedules)===window.snapshot)).toBe(true);
    expect(await page.evaluate(()=>window.effects)).toEqual([]);
    await page.reload();await expect(c.locator('.dial')).toBeVisible();
    await select(page,kind,'groups');await expect(c.locator('.isles')).toBeVisible();
    await c.locator('#language').selectOption('en');
    await expect(c.locator('.isles')).toBeVisible();
  });
}
test('viewing as a non-admin, no writes even with unavailable storage',async({page})=>{
  await page.addInitScript(()=>{Storage.prototype.getItem=Storage.prototype.setItem=()=>{throw Error('Storage disabled')};});
  await open(page);const c=ui(page);
  await c.evaluate(c=>{c.hass={...c._hass,user:{is_admin:false}}});
  for(const view of ['dial','groups','timeline']){
    await select(page,'tabs',view);
    await expect(c.locator('#new')).toBeHidden();
    await expect(c.locator('#edit-mode')).toBeHidden();
    await expect(c.locator('[data-action=edit]')).toHaveCount(0);
    await expect(c.locator('[role=switch]:enabled')).toHaveCount(0);
    await expect(c.locator('.skip:enabled')).toHaveCount(0);
  }
  expect(await page.evaluate(()=>window.effects)).toEqual([]);
});
test('a group, an edited plan and skip status are shared by all three views',async({page})=>{
  await open(page);const c=ui(page);
  await c.locator('#edit-mode').click();
  await c.locator('.srow .name').first().click();
  await c.locator('[name=name]').fill('Shared <timer>');
  await c.locator('[name=group]').selectOption('new');
  await c.locator('[name=new-group]').fill('Aquarium & house');
  await c.locator('[type=submit]').click();
  await expect(c.locator('#editor')).toBeHidden();
  await select(page,'tabs','groups');
  await c.locator('.isle').filter({hasText:'Aquarium & house'}).click();
  await expect(c.locator('.row')).toHaveCount(1);
  await expect(c.locator('.device-title')).toHaveText('Shared <timer>');
  await c.locator('.row .skip').click();
  await expect(c.locator('.row .skip')).toContainText('Restore today');
  await select(page,'tabs','dial');await c.locator('.pick').filter({hasText:'Shared <timer>'}).click();
  await expect(c.locator('.focus-card .skip')).toContainText('Restore today');
  await select(page,'tabs','timeline');
  await expect(c.locator('.row').filter({hasText:'Shared <timer>'}).locator('.bar')).toHaveClass(/omitted/);
  expect(await page.evaluate(()=>window.effects)).toEqual(['callApi','callWS']);
});

test('full-day timeline ignores other filters and editing is clearly marked in every view',async({page})=>{
  await open(page);
  const c=ui(page);
  await select(page,'tabs','dial');
  await c.locator('[data-filter=off]').click();
  await select(page,'tabs','timeline');
  await expect(c.locator('.srow')).toHaveCount(6);
  await expect(c.locator('.toolbar, [data-zoom], #group-select, #search')).toHaveCount(0);
  await expect(c.locator('.times span').first()).toHaveText('00:00');
  await expect(c.locator('.times span').last()).toHaveText('24:00');
  await expect(c.locator('#timeline-style')).toBeHidden();
  const background=()=>c.locator('.app').evaluate(el=>getComputedStyle(el).backgroundColor);
  for(const [width,view] of [[1200,'timeline'],[320,'timeline'],[390,'dial'],[390,'groups']]){
    await page.setViewportSize({width,height:800});
    await select(page,'tabs',view);
    if(view==='dial') await expect(c.locator('[data-filter=off]')).toHaveAttribute('aria-pressed','true');
    const before=await background();
    await c.locator('#edit-mode').click();
    await expect(c.locator('.mode-label')).toBeVisible();
    await expect(c.locator('.mode-label')).toHaveText('Edit mode');
    await expect(c.locator('#edit-mode')).toHaveAccessibleName('Finish editing');
    expect(await background()).not.toBe(before);
    if(view==='timeline'){
      await expect(c.locator('#timeline-style')).toBeVisible();
      await expect(c.locator('#organize')).toBeVisible();
    }
    expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    await c.locator('#edit-mode').click();
    await expect(c.locator('#edit-note')).toBeHidden();
    expect(await background()).toBe(before);
  }
  expect(await page.evaluate(()=>window.effects)).toEqual([]);
});
