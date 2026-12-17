const {test, expect} = require('@playwright/test');
async function open(page) {
  await page.goto('/preview/?many=1&switcher=tabs'+(test.info().project.name==='panel'?'&panel=1':''));
  const c=page.locator('workflow-timers-card,workflow-timers-panel');
  await expect(c.locator('.row')).toHaveCount(6);
  await c.evaluate(c=>{
    window.calls=[];
    for(const key of ['callService','callApi','callWS']){
      const original=c._hass[key];
      c._hass[key]=function(...args){
        if(key!=='callWS'||!['scheduler','scheduler/workflow_info','scheduler/item'].includes(args[0].type))window.calls.push([key,...args]);
        return original.apply(this,args);
      };
    }
  });
  return c;
}

test('device switch acts immediately without changing the plan, errors are visible',async({page})=>{
  const c=await open(page);
  const timers=await c.evaluate(c=>JSON.stringify(c.schedules));
  await c.locator('#edit-mode').click();
  await c.locator('.srow .name').first().click();
  await c.locator('.editor-tabs [data-step=targets]').click();
  const manual=c.locator('[data-manual="light.aquarium"]');
  await expect(manual).toHaveAttribute('aria-checked','true');
  await manual.click();
  await expect(manual).toHaveAttribute('aria-checked','false');
  await expect(c.locator('[data-target="light.aquarium"]')).toBeChecked();
  await expect(c.locator('.srow .device-signal').first()).toHaveClass(/idle/);
  await expect(c.locator('.srow .switch').first()).toHaveAttribute('aria-checked','true');
  await manual.click();
  expect(await page.evaluate(()=>window.calls)).toEqual([
    ['callService','light','turn_off',{entity_id:'light.aquarium'}],
    ['callService','light','turn_on',{entity_id:'light.aquarium'}],
  ]);
  await c.evaluate(c=>c._hass.callService=async()=>{throw Error('offline')});
  await manual.click();await expect(c.locator('.manual-note')).toContainText('did not respond');
  await expect(manual).toHaveAttribute('aria-checked','true');
  await c.locator('#target-search').fill('fan.bathroom');
  await c.locator('[data-target="fan.bathroom"]').check();
  await expect(c.locator('[data-manual="fan.bathroom"]')).toBeDisabled();
  await c.locator('#editor .icon').click();
  expect(await c.evaluate(c=>JSON.stringify(c.schedules))).toEqual(timers);
});

test('three intervals, full round trip across every view, touch-size editor and selected device count',async({page})=>{
  const c=await open(page);
  await page.setViewportSize({width:390,height:815});
  await c.locator('#edit-mode').click();
  await c.locator('.srow .name').first().click();
  await c.locator('.add-interval').click();
  await c.locator('.add-interval').click();
  const rows=c.locator('.interval-row');
  await expect(rows).toHaveCount(3);
  await expect(c.locator('[data-pairs=rows]')).toHaveAttribute('aria-pressed','true');
  await expect(c.locator('.interval-list')).toHaveClass(/as-rows/);
  await rows.nth(1).locator('input[type=time]').first().fill('08:15');
  await c.locator('button[type=submit]').click();
  await expect(c.locator('.form-error')).toContainText('overlap');
  await rows.nth(1).locator('input[type=time]').first().fill('10:00');
  await c.locator('.editor-tabs [data-step=targets]').click();
  await c.locator('#target-search').fill('switch.air_pump');
  await c.locator('[data-target="switch.air_pump"]').check();
  await expect(c.locator('#tab-count')).toHaveText('2');
  await c.locator('.editor-tabs [data-step=schedule]').click();
  await expect(rows.nth(1).locator('input[type=time]').first()).toHaveValue('10:00');
  await c.locator('button[type=submit]').click();await expect(c.locator('#editor')).toBeHidden();
  expect(await page.evaluate(()=>window.calls.map(a=>a[0]))).toEqual(['callApi']);
  await page.reload();
  await expect(c.locator('.srow').first().locator('.bar')).toHaveCount(3);
  await c.locator('[data-view=dial]').click();
  await expect(c.locator('.orbit-row').first().locator('.time')).toHaveCount(6);
  await c.locator('[data-view=groups]').click();
  await expect(c.locator('.isle-plan').first().locator('.time')).toHaveCount(6);
  await c.locator('[data-view=timeline]').click();
  await c.locator('#edit-mode').click();
  await c.locator('.srow .name').first().click();
  await expect(rows).toHaveCount(3);
  await expect(c.locator('[data-pairs=rows]')).toHaveAttribute('aria-pressed','true');
  await c.locator('[data-pairs=pairs]').click();
  await rows.first().locator('.delete-interval').click();
  await expect(rows.first().locator('input[type=time]').first()).toHaveValue('10:00');
  await expect(c.locator('#tab-count')).toHaveText('2');
  await expect(c.locator('dialog')).toBeVisible();
  expect(await c.locator('dialog').evaluate(el=>el.scrollWidth-el.clientWidth)).toBeLessThan(3);
});

test('organizer reorders, transfers, adds and removes without touching any timing data',async({page})=>{
  const c=await open(page);
  const timing=()=>c.evaluate(c=>JSON.stringify(c.schedules.map(s=>[s.schedule_id,s.timeslots,s.weekdays,s.enabled,s.tags.filter(t=>!t.startsWith('workflow-group:'))])));
  const before=await timing();
  const arrange=async()=>{await c.locator('#edit-mode').click();await c.locator('#organize').click();};
  await arrange();
  const add=async name=>{await c.locator('.order-tools input').fill(name);await c.locator('[data-move=add]').click()};
  await add('Pond');await add('Spare');
  const g=c.locator('.order-group');
  await g.first().locator('.order-row select').first().selectOption({label:'Pond'});
  await g.first().locator('.order-row select').first().selectOption({label:'Pond'});
  await g.nth(1).locator('.order-head .up').click();
  await expect(g.first().locator('.order-head strong')).toHaveText('Pond');
  await g.first().locator('.order-row .down').first().click();
  await expect(g.first().locator('.order-row strong').first()).toContainText('vzduchování');
  await c.locator('[data-move=save]').click();
  await expect(c.locator('#editor')).toBeHidden();
  expect(await page.evaluate(()=>window.calls.map(a=>[a[0],a[1].type]))).toEqual([['callWS','scheduler/workflow_layout']]);
  await page.reload();
  await expect(c.locator('.group-name>span').first()).toHaveText('Pond');
  await expect(c.locator('.srow .name').first()).toContainText('vzduchování');
  await expect(c.locator('.group-name>span').last()).toHaveText('Spare');
  expect(await timing()).toBe(before);
  await arrange();
  await g.first().locator('.remove').click();await expect(c.locator('.order-row')).toHaveCount(6);
  await c.locator('[data-move=undo]').click();await expect(g.first().locator('.order-head strong')).toHaveText('Pond');
  await g.first().locator('.remove').click();await c.locator('[data-move=save]').click();
  await expect(c.locator('.group-name>span').first()).toHaveText('Ungrouped');
  await expect(c.locator('.srow')).toHaveCount(6);
  expect(await timing()).toBe(before);
});

test('drag a row onto another row, cancel and change style without side effects',async({page})=>{
  const c=await open(page);
  await c.locator('#edit-mode').click();
  for(const style of ['paper','bands','night']){
    await c.locator('#timeline-style').selectOption(style);
    await expect(c.locator('.app')).toHaveAttribute('data-style',style);
    await expect(c.locator('.name-block small')).toHaveCount(0);
  }
  await c.locator('.device-signal').first().click();
  await expect(c.locator('.device-info').first()).toBeVisible();
  await page.keyboard.press('Escape');
  await c.locator('#organize').click();
  const rows=c.locator('.order-row');
  const src=await rows.first().locator('.grip').boundingBox(), dest=await rows.nth(2).boundingBox();
  await page.mouse.move(src.x+10,src.y+10);await page.mouse.down();
  await page.mouse.move(dest.x+80,dest.y+dest.height-5,{steps:10});await page.mouse.up();
  await expect(rows.nth(2).locator('strong')).toContainText('ranní světlo');
  await c.locator('.order-box .icon').click();
  await expect(c.locator('.srow .name').first()).toContainText('ranní světlo');
  expect(await page.evaluate(()=>window.calls)).toEqual([]);
});

test('only Edit overview can open a timer editor or create a timer in any view',async({page})=>{
  const c=await open(page);
  for(const view of ['timeline','dial','groups']){
    await c.locator('[data-view='+view+']').click();
    await expect(c.locator('#edit-mode')).toHaveAttribute('aria-pressed','false');
    await expect(c.locator('#new')).toBeHidden();
    await expect(c.locator('#organize')).toBeHidden();
    await expect(c.locator('[data-action=edit], [data-action=delete], [data-action=new]:visible')).toHaveCount(0);
    if(view==='timeline'){
      await c.locator('.srow .name').first().click();
      await c.locator('.srow .bar').first().click();
    }else if(view==='dial') await c.locator('.pick').first().click();
    else await c.locator('.isle-plan .name').first().click();
    await c.evaluate(el=>{
      el.openEditor(el.schedules[0]);el.openEditor();el.shadowRoot.querySelector('#new').click();
    });
    await expect(c.locator('#editor')).toBeHidden();
    await c.locator('#edit-mode').click();
    await expect(c.locator('#new')).toBeVisible();
    await c.locator('.row-edit [data-action=edit]').first().click();
    await expect(c.locator('#editor .editor-tabs')).toBeVisible();
    await expect(c.locator('#editor .editor-targets')).toBeHidden();
    await expect(c.locator('#editor [data-pairs=rows]')).toHaveAttribute('aria-pressed','true');
    await expect(c.locator('#editor')).toBeVisible();
    expect((await c.locator('#editor').boundingBox()).width).toBeLessThanOrEqual(551);
    await page.keyboard.press('Escape');
    await c.locator('#edit-mode').click();
    await expect(c.locator('[data-action=edit]')).toHaveCount(0);
  }
  expect(await page.evaluate(()=>window.calls)).toEqual([]);
});

test('quick switches target individual devices in view mode and preserve the open popover across refresh',async({page})=>{
  const c=await open(page);
  await page.setViewportSize({width:360,height:780});
  const snapshot=await c.evaluate(el=>JSON.stringify(el.schedules));
  const row=c.locator('.srow').nth(2);
  await row.locator('.device-signal').click();
  const pop=row.locator('.device-info');
  await expect(pop).toBeVisible();
  await expect(pop.locator('[data-quick]')).toHaveCount(2);
  const a=pop.locator('[data-quick="light.hall"]'),b=pop.locator('[data-quick="light.porch"]');
  await expect(b).toHaveAttribute('aria-checked','true');
  await b.click();
  await expect(b).toHaveAttribute('aria-checked','false');
  await c.evaluate(el=>el.refresh());
  await expect(pop).toBeVisible();
  await expect(a).toHaveAttribute('aria-checked','false');
  await expect(row.locator('.sctl .switch')).toHaveAttribute('aria-checked','true');
  await expect(c.locator('#editor')).toBeHidden();
  await expect(c.locator('#edit-mode')).toHaveAttribute('aria-pressed','false');
  await a.click();
  await expect(a).toHaveAttribute('aria-checked','true');
  await expect(b).toHaveAttribute('aria-checked','false');
  await expect(pop.locator('.quick-note')).toContainText('next scheduled action');
  expect(await c.evaluate(el=>JSON.stringify(el.schedules))).toEqual(snapshot);
  expect(await page.evaluate(()=>window.calls)).toEqual([
    ['callService','light','turn_off',{entity_id:'light.porch'}],
    ['callService','light','turn_on',{entity_id:'light.hall'}],
  ]);
  await pop.locator('button[popovertargetaction=hide]').click();
  await expect(pop).toBeHidden();
  await c.locator('.srow .device-signal').nth(4).click();
  await expect(c.locator('[data-quick="fan.bathroom"]')).toBeDisabled();
  await page.keyboard.press('Escape');
  await c.evaluate(el=>el.hass={...el._hass,user:{is_admin:false}});
  await expect(c.locator('[data-quick]')).toHaveCount(0);
});

test('quick switch handles a delayed failure and rejects repeat requests',async({page})=>{
  const c=await open(page);
  await c.evaluate(el=>el._hass.callService=()=>new Promise((resolve,reject)=>{
    window.calls.push('manual');window.rejectQuick=()=>reject(Error('offline'));
  }));
  const row=c.locator('.srow').first();
  await row.locator('.device-signal').click();
  const control=row.locator('[data-quick]');
  await control.click();
  await expect(control).toBeDisabled();
  await expect(row.locator('.quick-note')).toContainText('Waiting');
  await control.evaluate(b=>b.click());
  await page.evaluate(()=>window.rejectQuick());
  await expect(control).toBeEnabled();
  await expect(control).toHaveAttribute('aria-checked','true');
  await expect(row.locator('.quick-note')).toContainText('did not respond');
  expect(await page.evaluate(()=>window.calls)).toEqual(['manual']);
});
