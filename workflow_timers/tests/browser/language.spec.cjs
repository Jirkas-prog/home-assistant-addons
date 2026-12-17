const {test,expect}=require('@playwright/test');
const card=page=>page.locator('workflow-timers-card,workflow-timers-panel');
async function open(page){
  await page.goto('/preview/'+(test.info().project.name==='panel'?'?panel=1':''));await expect(card(page).locator('.row')).toHaveCount(6);
  await page.evaluate(()=>{
    const c=document.querySelector('workflow-timers-card,workflow-timers-panel');window.writes=[];
    for(const method of ['callApi','callService','callWS']){
      const original=c._hass[method];c._hass[method]=function(...args){
        if(method!=='callWS'||!['scheduler','scheduler/item','scheduler/workflow_info','config/entity_registry/list'].includes(args[0].type))window.writes.push({method,args});
        return original.apply(this,args);
      };
    }
  });
}
async function editor(page){await card(page).locator('#edit-mode').click();await card(page).locator('#new').click();}

for(const migrated of [false,true]){
  test('Czech profile, English restart and Czech return '+(migrated?'with saved data':'on a clean profile'),async({page})=>{
    await page.addInitScript(()=>Object.defineProperty(navigator,'language',{value:'cs-CZ'}));
    if(migrated){
      await open(page);
      await card(page).evaluate(c=>{
        const plans=structuredClone(c.schedules);
        plans[0].name='Zrušit';
        plans[0].tags.push('workflow-group:Časovače');
        plans[0].timeslots[0].actions[0].service_data={effect:'Východ'};
        localStorage.setItem('workflow-timers-demo',JSON.stringify(plans));
        localStorage.setItem('workflow-timers-language','cs');
      });
    }
    await open(page);
    const ui=card(page);
    await expect(ui).toHaveJSProperty('localName','workflow-timers-'+test.info().project.name);
    await expect(ui.locator('#language')).toHaveAccessibleName('Jazyk');
    await expect(ui.locator('#title')).toHaveText('Časovače');
    const saved=await page.evaluate(()=>localStorage.getItem('workflow-timers-demo'));
    await ui.locator('#language').selectOption('en');
    await page.reload();
    await expect(ui.locator('#title')).toHaveText('Timers');
    await expect(ui.locator('#language')).toHaveAccessibleName('Language');
    await expect(ui.locator('.row')).toHaveCount(6);
    await expect(ui.locator('.time.solar').first()).toHaveText('Sunset −20 min');
    await ui.locator('#language').selectOption('cs');
    await page.reload();
    await expect(ui.locator('#title')).toHaveText('Časovače');
    await expect(ui.locator('.time.solar').first()).toHaveText('Západ −20 min');
    if(migrated)await expect(ui.locator('.device-title').filter({hasText:'Zrušit'})).toHaveCount(1);
    expect(await page.evaluate(()=>localStorage.getItem('workflow-timers-demo'))).toBe(saved);
  });
}

test('invalid hidden fields do not block solar plans, progress and names survive a profile change',async({page})=>{
  await open(page);await editor(page);
  const ui=card(page),dialog=ui.locator('dialog');
  await ui.locator('[name=name]').fill('Západ – Časovače');
  await ui.locator('.editor-tabs [data-step=targets]').click();
  await ui.locator('[data-target="light.aquarium"]').check();
  await ui.locator('.editor-tabs [data-step=schedule]').click();
  await ui.locator('[data-phase=on][data-field=time]').fill('');
  for(const [phase,mode,offset] of [['on','sunset','-15'],['off','sunrise','25']]){
    await ui.locator('select[data-phase='+phase+']').selectOption(mode);
    await ui.locator('[data-phase='+phase+'][data-field=offset]').fill(offset);
  }
  await ui.locator('.editor-tabs [data-step=targets]').click();
  await ui.locator('#parameters summary').click();
  await ui.locator('[data-param=on]').fill('{');
  await ui.locator('[type=submit]').click();
  await expect(ui.locator('.form-error')).toHaveText('Parameters must be valid JSON.');
  await ui.locator('[data-param=on]').fill('{"effect":"Zrušit","brightness_pct":45}');
  await ui.evaluate(c=>{
    const send=c._hass.callApi;
    c._hass.callApi=async(...args)=>{await new Promise(resolve=>window.finishSave=resolve);return send.apply(c._hass,args);};
  });
  await ui.locator('[type=submit]').click();
  await expect(dialog.locator('form')).toHaveAttribute('aria-busy','true');
  await expect(ui.locator('[type=submit]')).toHaveText('Saving…');
  await ui.evaluate(c=>{c.hass={...c._hass,language:'cs'};});
  await expect(ui.locator('#dialog-title')).toHaveText('New timer');
  await page.evaluate(()=>window.finishSave());
  await expect(dialog).not.toBeVisible();
  await expect(ui.locator('.toast')).toHaveText('Časovač uložen.');
  expect(await page.evaluate(()=>window.writes.map(w=>w.args[1]))).toEqual(['scheduler/add']);
  await page.reload();
  const row=ui.locator('.row').filter({hasText:'Západ – Časovače'});
  await expect(row.locator('.time')).toHaveText(['Sunset −15 min','Sunrise +25 min']);
  await ui.locator('#edit-mode').click();
  await row.locator('.row-edit [data-action=edit]').click();
  expect(JSON.parse(await ui.locator('[data-param=on]').inputValue())).toEqual({effect:'Zrušit',brightness_pct:45});
  await ui.locator('[type=submit]').click();
  await expect(dialog).not.toBeVisible();
  await expect(ui.locator('.row')).toHaveCount(7);
});

test('empty filter, long names and pending confirmation on mobile',async({page})=>{
  await page.setViewportSize({width:360,height:800});
  await open(page);
  const ui=card(page);
  await ui.locator('[data-view=dial]').click();
  await ui.locator('#search').fill('zz-no-match');
  await expect(ui.locator('.empty h2')).toHaveText('No matching timer');
  await ui.locator('#search').fill('');
  await ui.locator('[data-view=timeline]').click();
  await ui.evaluate(c=>{c.schedules[0].name='Ž'.repeat(100);c._hass.states['light.aquarium'].attributes.friendly_name='Á'.repeat(100);c.render();});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
  await ui.locator('#edit-mode').click();
  await ui.locator('[data-action=delete]').first().click();
  await ui.evaluate(c=>{c.hass={...c._hass,language:'cs'};});
  await expect(ui.locator('#dialog-title')).toHaveText('Delete timer?');
  await ui.locator('dialog .form-actions [data-action=close]').click();
  await expect(ui.locator('#title')).toHaveText('Časovače');
  expect(await page.evaluate(()=>window.writes)).toEqual([]);
});

test('changes labels, preserves exact user names and filters, and sends no commands',async({page})=>{
  await open(page);
  const before=await page.evaluate(()=>{
    const c=document.querySelector('workflow-timers-card,workflow-timers-panel');c.schedules[0].name='Časovače';c.schedules[0].tags.push('workflow-group:Nová skupina');c._hass.states['light.aquarium'].attributes.friendly_name='Zrušit';c.render();return JSON.stringify(c.schedules);
  });
  await card(page).locator('[data-view=dial]').click();
  await card(page).locator('#search').fill('Časovače');
  await card(page).locator('#language').selectOption('cs');
  await expect(card(page).locator('#title')).toHaveText('Rytmus dne');
  await expect(card(page).locator('.device-title')).toHaveText('Časovače');
  await expect(card(page).locator('.group-head .group-name > span')).toHaveText('Nová skupina');
  await expect(card(page).locator('.entity-state')).toContainText('Zrušit');
  await card(page).locator('#language').selectOption('en');
  await expect(card(page).locator('#title')).toHaveText('Rhythm of the day');
  await expect(card(page).locator('#search')).toHaveValue('Časovače');
  await expect(card(page).locator('.device-title')).toHaveText('Časovače');
  await card(page).locator('[data-view=timeline]').click();
  await expect(card(page).locator('.srow')).toHaveCount(6);
  const renamed=card(page).locator('.srow').filter({hasText:'Časovače'});
  await expect(renamed.locator('.day')).toHaveText('Every day');
  expect(await page.evaluate(()=>JSON.stringify(document.querySelector('workflow-timers-card,workflow-timers-panel').schedules))).toBe(before);
  expect(await page.evaluate(()=>window.writes)).toEqual([]);
  await card(page).locator('#language').selectOption('cs');await page.reload();
  await expect(card(page).locator('#language')).toHaveValue('cs');
  await expect(card(page).locator('#title')).toHaveText('Časovače');
});

test('a Home Assistant language change preserves the active editor until it closes',async({page})=>{
  await open(page);await editor(page);
  await card(page).locator('[name=name]').fill('Časovače <draft>');
  await card(page).locator('[name=group]').selectOption('new');
  await card(page).locator('[name=new-group]').fill('Zrušit');
  await card(page).locator('.editor-tabs [data-step=targets]').click();
  await card(page).locator('[data-target="light.aquarium"]').check();
  await card(page).locator('#parameters details').locator('summary').click();
  await card(page).locator('[data-param=on]').fill('{"note":"Zrušit"}');
  await page.evaluate(()=>{const c=document.querySelector('workflow-timers-card,workflow-timers-panel');c.hass={...c._hass,language:'cs'};});
  await expect(card(page).locator('dialog')).toBeVisible();
  await expect(card(page).locator('[name=name]')).toHaveValue('Časovače <draft>');
  await expect(card(page).locator('[name=new-group]')).toHaveValue('Zrušit');
  await expect(card(page).locator('[data-param=on]')).toHaveValue('{"note":"Zrušit"}');
  await expect(card(page).locator('[data-target="light.aquarium"]')).toBeChecked();
  await expect(card(page).locator('#dialog-title')).toHaveText('New timer');
  await card(page).locator('dialog .form-actions [data-action=close]').click();
  await expect(card(page).locator('#title')).toHaveText('Časovače');
  expect(await page.evaluate(()=>window.writes)).toEqual([]);
});

test('both editors translate weekdays and model validation, without saving invalid plans',async({page})=>{
  await open(page);await editor(page);
  await expect(card(page).locator('[data-day=mon]')).toHaveText('Mon');
  await card(page).locator('[name=name]').fill('A plan');await card(page).locator('[type=submit]').click();
  await expect(card(page).locator('.form-error')).toHaveText('Select at least one device.');
  await card(page).locator('dialog .form-actions [data-action=close]').click();
  await card(page).locator('#language').selectOption('cs');await card(page).locator('#new').click();
  await expect(card(page).locator('[data-day=mon]')).toHaveText('Po');
  await card(page).locator('[name=name]').fill('A plan');await card(page).locator('[type=submit]').click();
  await expect(card(page).locator('.form-error')).toHaveText('Vyberte alespoň jedno zařízení.');
  expect(await page.evaluate(()=>window.writes)).toEqual([]);
});

test('language switching preserves disconnected state and disabled actions',async({page})=>{
  await open(page);
  await page.evaluate(async()=>{const c=document.querySelector('workflow-timers-card,workflow-timers-panel');c._hass.callWS=async()=>{throw new Error('Offline test');};await c.refresh();});
  await expect(card(page).locator('#connection')).toHaveText('Disconnected');
  await card(page).locator('#language').selectOption('cs');
  await expect(card(page).locator('#connection')).toHaveText('Nepřipojeno');
  await expect(card(page).locator('#error')).toContainText('Časovače nelze načíst.');
  await expect(card(page).locator('#edit-mode')).toBeDisabled();
  await expect(card(page).locator('.skip').first()).toBeDisabled();
  expect(await page.evaluate(()=>window.writes)).toEqual([]);
});

test('works with blocked storage and a Czech Home Assistant profile',async({page})=>{
  await page.addInitScript(()=>{Storage.prototype.getItem=Storage.prototype.setItem=function(){throw new Error('Storage disabled');};});
  await open(page);
  await page.evaluate(()=>{const c=document.querySelector('workflow-timers-card,workflow-timers-panel');c.hass={...c._hass,language:'cs-CZ'};});
  await expect(card(page).locator('#title')).toHaveText('Časovače');
  await card(page).locator('#language').selectOption('en');
  await expect(card(page).locator('#title')).toHaveText('Timers');
  await expect(page.locator('#demo-notice')).toContainText('INTERACTIVE DEMO');
  expect(await page.evaluate(()=>window.writes)).toEqual([]);
});

test('the selector stays visible on a narrow screen and custom titles are unchanged',async({page})=>{
  await page.setViewportSize({width:360,height:800});await open(page);
  await page.evaluate(()=>document.querySelector('workflow-timers-card,workflow-timers-panel').setConfig({title:'Časovače – my own title'}));
  for(const lang of ['cs','en']){
    await card(page).locator('#language').selectOption(lang);
    await expect(card(page).locator('#title')).toHaveText('Časovače – my own title');
    const box=await card(page).locator('#language').boundingBox();expect(box.x).toBeGreaterThanOrEqual(0);expect(box.x+box.width).toBeLessThanOrEqual(360);
  }
});
