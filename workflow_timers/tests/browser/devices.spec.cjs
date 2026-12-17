const {test, expect} = require('@playwright/test');

async function open(page) {
  await page.goto('/preview/?many=1&switcher=tabs'+(test.info().project.name==='panel'?'&panel=1':''));
  const c=page.locator('workflow-timers-card,workflow-timers-panel');
  await expect(c.locator('.row')).toHaveCount(6);
  await expect(c.locator('#manage-devices')).toBeHidden();
  await c.locator('#edit-mode').click();
  await c.locator('#manage-devices').click();
  return c;
}

test('device list saves membership, counts timers once and preserves HA targets',async({page})=>{
  const c=await open(page);
  const row=id=>c.locator('[data-device="'+id+'"]');
  const box=c.locator('.device-book');
  await expect(box.locator('.book-row')).toHaveCount(7);
  const snapshot=()=>c.evaluate(c=>JSON.stringify([c.schedules,c._hass.states]));
  const before=await snapshot();
  await expect(row('light.aquarium').locator('.timers')).toHaveText('1');
  await expect(row('light.aquarium').locator('.automations')).toHaveText('2');
  await expect(row('switch.workshop').locator('.timers')).toHaveText('1');
  await row('light.aquarium').locator('button').click();
  await expect(row('light.aquarium')).toHaveCount(0);
  await box.locator('.book-toggle').click();
  await expect(box.locator('.book-row')).toHaveCount(402);
  await box.locator('input').fill('obyvak lampa');
  await expect(box.locator('.book-row')).toHaveCount(1);
  const lamp='light.0x00158d000000a1b2';
  await row(lamp).locator('button').click();
  await box.locator('.book-toggle').click();
  await expect(row(lamp).locator('.timers')).toHaveText('0');
  await expect(row(lamp).locator('.automations')).toHaveText('0');
  expect(await snapshot()).toBe(before);
  await page.reload();
  await c.locator('#language').selectOption('cs');
  await c.locator('#edit-mode').click();
  await c.locator('#manage-devices').click();
  await expect(box.locator('h2')).toContainText('Správa zařízení');
  await expect(row('light.aquarium')).toHaveCount(0);
  await box.locator('input').fill('a1b2');
  await expect(row(lamp)).toBeVisible();
  await box.locator('.book-foot button').click();
  await c.locator('#new').click();
  await c.locator('[data-step=targets]').click();
  await expect(c.locator('.target-group').first()).toContainText('Můj seznam');
  await expect(c.locator('[data-target="'+lamp+'"]')).toHaveCount(1);
  await expect(c.locator('[data-target="light.aquarium"]')).toHaveCount(1);
});

test('mobile list handles unavailable counts and failed changes without losing data',async({page})=>{
  await page.setViewportSize({width:320,height:710});
  const c=await open(page);
  await c.locator('.book-foot button').click();
  await c.evaluate(el=>{
    const original=el._hass.callWS;
    el._hass.callWS=async msg=>{
      if(['scheduler/workflow_usage','scheduler/workflow_device'].includes(msg.type))throw Error('offline');
      return original.call(el._hass,msg);
    };
  });
  await c.locator('#manage-devices').click();
  await expect(c.locator('.book-total.automations').first()).toHaveText('—');
  await expect(c.locator('.device-book .order-msg')).toContainText('unavailable');
  expect(await c.locator('.device-book').evaluate(el=>el.scrollWidth<=el.clientWidth)).toBe(true);
  await c.locator('.book-row button').first().click();
  await expect(c.locator('.device-book .order-msg')).toContainText('Could not save');
  await expect(c.locator('.book-row')).toHaveCount(7);
  await c.evaluate(el=>{el.hass={...el._hass,user:{is_admin:false}}});
  await expect(c.locator('#editor')).toBeHidden();
  await expect(c.locator('#manage-devices')).toBeHidden();
});
