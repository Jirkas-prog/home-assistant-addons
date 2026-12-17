import {
  escapeHTML as e,
  timeLabel,
  dayLabel,
  groupName,
  entityIds,
  editable,
} from './model.js?v=1.2.4';
import { clockIn, hm, position, scheduledToday, intervals } from './clock.js?v=1.2.4';
import { I, sketch } from './artwork.js?v=1.2.4';
import { orderedGroups } from './organizer.js?v=1.2.4';
const enabledStates = ['on', 'opening', 'open'];
const normalize = (v) => v.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
const action = (a, txt, cls = '', attrs = '') =>
  `<button type="button" class="${cls}" data-action="${a}" ${attrs}>${txt}</button>`;
const tag = (p) => `data-id="${e(p.id)}"`;
const tone = (i) => `var(--c${i % 5})`;
const symbol = (id) =>
  ({ light: 'lamp', fan: 'fan', switch: 'plug', input_boolean: 'clock', cover: 'blind' })[id.split('.')[0]] ||
  'clock';
function artwork(group, index) {
  const label = normalize(group);
  if (/akvar|rybi|fish|aqua/.test(label)) return 0;
  if (/dum|domov|home|house|byt|chodba|puda/.test(label)) return 1;
  if (/garden|zahrad|terasa|zavlah/.test(label)) return 2;
  if (/dilna|garaz|workshop|garage/.test(label)) return 3;
  return group ? 4 + (index % 4) : 5;
}

export function renderViews(ui) {
  const t = (key, values) => ui.t(key, values),
    clock = clockIn(ui.info?.time_zone || ui._hass?.config?.time_zone || 'Europe/Prague'),
    now = clock.now;
  const timeline = ui.view === 'timeline';
  const filter = timeline ? 'all' : ui.filter;
  const query = normalize(timeline ? '' : ui.search).trim().split(/\s+/).filter(Boolean);
  const all = orderedGroups(ui.schedules, ui.info?.layout).map(([group, items], index) => {
    const idx = artwork(group, index);
    return {
      group,
      index,
      idx,
      color: tone(idx < 4 ? idx : index),
      title: group || t('Bez skupiny'),
      items: items.map((s) => {
        const ids = entityIds(s),
          id = s.schedule_id,
          skip = ui.status(s) === 'skip';
        const targets = ids.map((id) => {
          const state = ui.state(id),
            on = enabledStates.includes(state),
            missing = ['unavailable', 'unknown'].includes(state);
          const label = on
            ? t('zapnuto')
            : state === 'off'
              ? t('vypnuto')
              : state === 'closed'
                ? t('zavřeno')
                : missing
                  ? t('nedostupné')
                  : state;
          return { id, name: ui.name(id), label, on, missing };
        });
        const times = s.timeslots || [];
        const moments = times.map((_,i) => position(s, i, clock, ui._hass?.states?.['sun.sun']?.attributes));
        const pairs = [];
        for(let i=0;i+1<moments.length;i+=2) {
          const start=moments[i].minute, end=moments[i+1].minute;
          pairs.push({start,end,estimated:moments[i].estimate||moments[i+1].estimate,segments:intervals(start,end)});
        }
        const segments=pairs.flatMap(pair=>pair.segments);
        const planned = s.enabled !== false && !skip && scheduledToday(s, clock);
        const name = s.name || t('Bez názvu');
        const haystack = normalize([name, group, ...targets.flatMap((d) => [d.id, d.name])].join(' '));
        return {
          id,
          name,
          group,
          s,
          targets,
          skip,
          pairs,
          segments,
          planned,
          days: dayLabel(s, ui.language),
          icon: symbol(ids[0] || ''),
          color: tone(idx < 4 ? idx : index),
          managed: editable(s),
          matches:
            query.every((word) => haystack.includes(word)) &&
            (filter === 'all' || filter === ui.status(s)),
          labels: times.map((item) => timeLabel(item.start, ui.language)),
          estimated: moments.some((m) => m.estimate),
          active: planned && segments.some(([a, b]) => a <= now && now < b),
        };
      }),
    };
  });
  const groups = all
    .map((g) => ({ ...g, items: g.items.filter((p) => p.matches) }))
    .filter((g) => g.items.length || (!query.length && filter === 'all'));
  const plans = groups.flatMap((g) => g.items);
  const empty = () =>
    `<div class="empty">${I('clock')}<h2>${!ui.loaded ? t('Čekám na Home Assistant') : ui.schedules.length ? t('Žádný odpovídající časovač') : t('Dejte svému domovu rytmus.')}</h2><p>${!ui.loaded ? t('Po připojení se zde zobrazí vaše plány.') : ui.schedules.length ? t('Změňte hledání nebo vybraný filtr.') : t('Zapněte režim úprav a vytvořte první časovač.')}</p>${ui.schedules.length ? action('reset-filters', t('Obnovit zobrazení'), 'secondary') : ''}</div>`;
  const title = (p) => `<span class="device-title">${e(p.name)}</span>`;
  const time = (p, i) =>
    `<span class="time when ${p.s.timeslots?.[i]?.start?.startsWith('sun') ? 'solar' : ''}">${e(p.labels[i] || '—')}</span>`;
  const hours = (p) => p.pairs.map((_,i)=>time(p,2*i) + ' – ' + time(p,2*i+1)).join('<br>');
  const timeSet = (p,i) => p.pairs.map((_,j)=>time(p,2*j+i)).join('<br>');
  const devices = (p) =>
    p.targets
      .map(
        (d) =>
          `<span class="entity-state ${d.on ? 'live' : d.missing ? 'missing' : ''}" title="${e(d.id)}">${e(d.name)} · ${e(d.label)}</span>`,
      )
      .join(' · ');
  const toggle = (p) =>
    action(
      'toggle',
      '',
      'switch',
      `role="switch" aria-checked="${p.s.enabled !== false}" aria-label="${t('Povolit časovač')} ${e(p.name)}" ${ui.canWrite ? '' : 'disabled'}`,
    );
  const skip = (p, compact = false) => {
    const label = p.skip ? t('Obnovit dnes') : t('Dnes vynechat');
    return action(
      'skip',
      compact ? I(p.skip ? 'undo' : 'skip') : label,
      (compact ? 'square quiet ' : '') + 'skip ' + (p.skip ? 'undo' : ''),
      `${!ui.canWrite || !p.managed || p.s.enabled === false ? 'disabled' : ''} title="${p.skip ? label : t('Vynechá dnešní zapnutí. Naplánované vypnutí zůstane aktivní.')}" aria-label="${label} · ${e(p.name)}"`,
    );
  };
  const edits = (p) =>
    !ui.editMode
      ? ''
      : `<div class="row-edit">${p.managed ? '' : `<small>${t('Rozšířený formát · upravte v původní kartě Scheduler')}</small>`}${action('edit', I('edit') + t('Upravit'), 'secondary', !ui.canWrite || !p.managed ? 'disabled' : '')}${action('delete', I('trash') + t('Odstranit'), 'danger secondary', ui.canWrite ? '' : 'disabled')}</div>`;
  const pen = (p) =>
    !ui.canEdit || !p.managed
      ? ''
      : action('edit', I('edit'), 'square quiet pencil', `aria-label="${t('Upravit')} ${e(p.name)}"`);
  const pic = (p) => `<span class="pic">${I(p.icon)}</span>`;
  const groupHead = (g) =>
    `<h2 class="group-head">${action('fold', `<span>${e(g.title)}</span><small>${g.items.length}</small>` + I('chevron', 'arrow'), 'group-name', `data-group="${e(g.group)}" aria-expanded="${!ui.folded.has(g.group)}"`)}</h2>`;
  const hint = plans.some((p) => p.estimated)
    ? `<p class="hint solar-hint">≈ ${t('Odhad podle nejbližší sluneční události')}</p>`
    : '';
  if (timeline) {
    const a = 0, b = 1440, step = 180, x = (m) => m * 100 / b;
    const ticks = Array.from({ length: (b - a) / step + 1 }, (_, i) => a + i * step);
    const grid = `<div class="grid-hours">${ticks.map((m) => `<i style="left:${x(m)}%"></i>`).join('')}</div>`;
    const device = p => {
      const state = !p.targets.length || p.targets.some(d=>d.missing) ? 'lost' :
        p.targets.every(d=>d.on) ? 'lit' : p.targets.some(d=>d.on) ? 'mixed' : 'idle';
      const text = {lit:t('Zapnuto'),idle:t('Vypnuto'),mixed:t('Částečně'),lost:t('Nedostupné')}[state];
      const id='device-'+e(p.id);
      const short = {lit:t('ZAP'),idle:t('VYP'),mixed:'±',lost:'?'}[state];
      const help=p.targets.map(d=>d.name+' · '+d.label).join(', ') || text;
      return `<button type="button" class="device-signal ${state}" aria-label="${e(p.name)} · ${e(help)}" title="${e(help)}" popovertarget="${id}">${I(ui.timelineStyle==='bands'?'power':p.icon)}<span>${short}</span></button>
        <div popover id="${id}" class="device-info" aria-label="${e(p.name)}"><div class="between"><strong>${e(p.name)}</strong><button class="square" popovertarget="${id}" popovertargetaction="hide" aria-label="${t('Zavřít')}">${I('close')}</button></div><div class="info-time">${hours(p)}</div><span class="day">${e(p.days)}</span>
        <div class="device-states">${p.targets.map(d=>`<div class="quick-device">
          <span class="entity-state ${d.on?'live':d.missing?'missing':''}" title="${e(d.id)}">${e(d.name)} · ${e(d.label)}</span>
          ${ui._hass?.user?.is_admin?`<button type="button" class="quick-switch" role="switch" aria-checked="${d.on}" data-quick="${e(d.id)}" aria-label="${t('Ruční ovládání')} · ${e(d.name)}" title="${t('Ovládá zařízení ihned. Plán zůstane beze změny.')}"></button>`:''}
        </div>`).join('')}</div>
        ${ui._hass?.user?.is_admin && p.targets.length?`<p class="quick-note" role="status">${t('Ruční změna platí do další akce.')}</p>`:''}</div>`;
    };
    const lane = (p) => {
      if (!p.segments.length) return `<span class="no-time">${t('Čas není dostupný')}</span>`;
      const centers=p.segments.filter(([s,f])=>s<b&&f>a).map(([s,f])=>(x(Math.max(a,s))+x(Math.min(b,f)))/2);
      const tight=centers.some((mid,i)=>centers.some((other,j)=>i!==j && Math.abs(mid-other)<18));
      return p.pairs.flatMap((pair,index) => pair.segments
        .filter(([s, f]) => s < b && f > a)
        .map(([s, f]) => {
          const left = x(Math.max(a, s)),
            width = x(Math.min(f, b)) - left;
          const style = `style="left:${left}%;width:${width}%"`,
            caption = `${pair.estimated ? '≈ ' : ''}${hm(s)} – ${hm(f)}`;
          const cls = 'bar ' + (p.skip ? 'omitted' : p.planned ? (s<=now&&now<f?'current-period':'') : 'mutedbar');
          const detail = e([p.name,p.labels.slice(index*2,index*2+2).join(' – '),p.days].join(' · '));
          const bar = ui.canEdit && p.managed
            ? action('edit','',cls,`${style} title="${detail}" aria-label="${t('Upravit')} ${detail}"`)
            : `<span class="${cls}" ${style} title="${detail}"></span>`;
          const roomRight=left+width/2<50;
          const mid=left+width/2;
          const pos = width>=27 ? `${mid}%` : roomRight ? `calc(${left+width}% + 62px)` : `calc(${left}% - 62px)`;
          const time=pair.segments.length>1 ? (pair.estimated?'≈ ':'')+(s===0?'→ '+hm(f):hm(s)+' →') : caption;
          return bar+`<span class="lane-time ${p.pairs.length>1?(tight?'multi tight':'multi'):''} ${width>=27?'inside':''}" style="--label:${pos};--mid:${mid}%" title="${detail}">${time}</span>`;
        }))
        .join('');
    };
    if (!groups.length) return empty();
    const marker = now >= a && now < b;
    return `<div class="tracks" aria-label="${t('Časová osa dne')}" tabindex="0"><div class="matrix">
   <div class="col-head"><div class="eyebrow">${t('Časovač')}</div><div class="times">${ticks.map((m) => `<span style="left:${x(m)}%">${hm(m)}</span>`).join('')}</div><div class="eyebrow">${t('Plán')}</div></div>
   <div class="matrix-body" style="--cursor:${x(now)}%">${marker ? `<div class="now-guide"><div style="left:${x(now)}%"><span>${hm(now)}</span></div></div>` : ''}
   ${groups
     .map(
       (
         g,
       ) => `<section class="score-group" style="--tone:${g.color}"><header><div class="score-label"><span class="cat-pic">${I(['fish','home','sprout','plug'][g.idx]||'list')}</span>${groupHead(g)}</div><div class="lanes">${grid}</div><div>${marker ? `<span class="slim-time">${hm(now)}</span>` : ''}</div></header>
   ${
     ui.folded.has(g.group)
       ? ''
       : g.items
           .map(
             (p) => `<article class="row srow ${p.pairs.length>1?'several':''} ${p.active?'running':''} ${p.s.enabled === false ? 'off' : ''}" ${tag(p)}>
    <div class="score-label">${device(p)}<div class="name-block">${ui.canEdit && p.managed ? action('edit', title(p), 'name') : `<span class="name">${title(p)}</span>`}</div></div>
    <div class="lanes">${grid}${lane(p)}</div><div class="sctl">${skip(p, true)}${toggle(p)}</div>${edits(p)}</article>`,
           )
           .join('')
   }</section>`,
     )
     .join('')}
   </div></div></div><div class="legend"><div class="flex"><span><i></i>${t('Naplánováno')}</span><span><i></i>${t('Vynecháno')}</span><span><i></i>${t('Mimo dnešní plán')}</span></div></div>${hint}`;
  }
  if (ui.view === 'dial') {
    const chosen = plans.find((p) => p.id === ui.highlight) || plans.find((p) => p.active) || plans[0];
    const dateLabel = new Intl.DateTimeFormat(ui.locale, {
      timeZone: clock.zone,
      weekday: 'short',
      day: 'numeric',
      month: 'numeric',
    }).format(new Date());
    function point(radius, m) {
      let t = (m * Math.PI) / 720;
      return [240 + Math.sin(t) * radius, 240 - Math.cos(t) * radius];
    }
    function arc(r, a, b) {
      let delta = (b - a + 1440) % 1440;
      return `M${point(r, a).join(' ')} A ${r} ${r} 0 ${delta > 720 ? 1 : 0} 1 ${point(r, b).join(' ')}`;
    }
    const ticks = Array.from(
      { length: 96 },
      (_, i) =>
        `<path d="M${point(i % 4 ? 196 : 191, i * 15).join(' ')} L${point(201, i * 15).join(' ')}" stroke="${i % 4 ? '#454459' : '#9694a9'}" stroke-width="${i % 4 ? 1 : 1.6}"/>`,
    ).join('');
    const numbers = Array.from(
      { length: 12 },
      (_, i) =>
        `<text x="${point(220, 120 * i)[0]}" y="${point(220, 120 * i)[1] + 5}" text-anchor="middle" fill="${i % 3 ? '#a29eb7' : '#fcfbff'}" font-size="${i % 3 ? 13 : 15}" font-family="var(--mono)">${String(i * 2).padStart(2, '0')}</text>`,
    ).join('');
    const visible = plans.filter((p) => p.planned && p.segments.length);
    const ringList = visible.slice(0, 12);
    if (chosen?.segments.length && !ringList.includes(chosen)) {
      if (ringList.length === 12) ringList.pop();
      ringList.push(chosen);
    }
    const radius = (i) => 178 - i * Math.min(13, 86 / Math.max(1, ringList.length - 1));
    const marks = ringList
      .map((p, i) => {
        const r = radius(i),
          selected = p === chosen;
        return `<circle cx="240" cy="240" r="${r}" fill="none" stroke="#333144" stroke-width="${selected ? 6 : 1.4}"/><g data-action="pick" ${tag(p)} style="cursor:pointer;color:${p.color}" opacity="${selected ? 1 : 0.76}"><title>${e(p.name)} · ${e(p.labels.join(' – '))}</title>${p.pairs.filter(pair=>pair.segments.length).map(({start:s,end})=>`<path d="${arc(r, s, end)}" fill="none" stroke="currentColor" stroke-linecap="round" stroke-width="${selected ? 9 : 5.7}" ${!p.planned ? 'stroke-dasharray="3 7"' : ''}/><path d="${arc(r, s, end)}" fill="none" stroke="transparent" stroke-width="10"/>${selected ? [s, end].map((m) => `<circle cx="${point(r, m)[0]}" cy="${point(r, m)[1]}" r="6" fill="#14121e" stroke="currentColor" stroke-width="3"/>`).join('') : ''}`).join('')}</g>`;
      })
      .join('');

    const p = chosen;
    return `<div class="orbit-layout"><section class="orbit-left"><div class="dial"><svg viewBox="0 0 480 480" role="img" aria-label="${t('Kruhová časová osa na 24 hodin')}"><defs><radialGradient id="glow"><stop offset="0" stop-color="#292539"/><stop offset="1" stop-color="#191725"/></radialGradient></defs>
 <circle cx="240" cy="240" r="188" fill="url(#glow)"/>${ticks}${numbers}
 ${marks}<path d="M${point(82, now).join(' ')} L${point(191, now).join(' ')}" stroke="#ffc984" stroke-width="1.7" stroke-dasharray="3 3"/><circle cx="${point(191, now)[0]}" cy="${point(191, now)[1]}" r="4.5" fill="#ffd49d"/>
 </svg><div class="dial-now">${I(ui._hass?.states?.['sun.sun']?.state === 'below_horizon' ? 'moon' : 'sun')}<strong>${hm(now)}</strong><small>${e(dateLabel)}</small></div></div>

 ${
   p
     ? `<div class="focus-card" ${tag(p)} style="--tone:${p.color}"><div class="between"><div class="flex">${pic(p)}<div class="name-block"><b>${e(p.name)}</b><small>${devices(p)}</small></div></div>${pen(p)}</div>
 <div class="focus-time"><div><small>${t('Zapnutí')}</small>${timeSet(p, 0)}</div>${I('next')}<div><small>${t('Vypnutí')}</small>${timeSet(p, 1)}</div></div>
 <div class="between fc-bottom"><small>${e(p.days)}</small><div class="control">${skip(p)}${toggle(p)}</div></div></div>`
     : ''
 }${hint}</section>
 <section class="orbit-right"><div class="between"><h2>${t('Časovače')} <small>${plans.length}</small></h2></div>
 ${
   groups.length
     ? groups
         .map(
           (
             g,
           ) => `<div class="og" style="--tone:${g.color}"><header class="between"><div class="flex"><i class="dot"></i>${groupHead(g)}</div>${ui.canEdit ? action('new', I('plus'), 'quiet', `data-group="${e(g.group)}" aria-label="${t('Přidat do skupiny')} ${e(g.title)}"`) : ''}</header>
 ${ui.folded.has(g.group) ? '' : g.items.map((p) => `<div class="orbit-item" ${tag(p)}><article class="row orbit-row ${p === chosen ? 'current' : ''} ${p.s.enabled === false ? 'off' : ''}">${action('pick', I(p.icon) + `<span><b>${title(p)}</b><small>${p.skip ? t('Dnes vynecháno') : p.s.enabled === false ? t('Pozastaveno') : e(p.days)}</small></span><span class="o-hours ${p.pairs.length>1?'stack-hours':''}">${p.pairs.map((_,i)=>`<span>${time(p,2*i)} <i>→</i> ${time(p,2*i+1)}</span>`).join('')}</span>`, 'pick', `aria-pressed="${chosen === p}"`)}${toggle(p)}${pen(p)}</article>${edits(p)}</div>`).join('')}</div>`,
         )
         .join('')
     : empty()
 }
 </section></div>`;
  }
  const current = groups.find((g) => g.group === ui.island) || groups[0];
  const shown = ui.search.trim() ? plans : current?.items || [];
  return `<div class="isles">${all.map((g) => action('isle', `<span class="isle-name">${e(g.title)}</span><span class="isle-count">${t('Aktivní')} · ${g.items.filter((p) => ui.status(p.s) === 'active').length} / ${g.items.length}</span>${sketch(g.idx)}<span class="go">${I(g.group === current?.group ? 'check' : 'right')}</span>`, 'isle', `data-group="${e(g.group)}" style="--tone:${g.color}" aria-pressed="${g.group === current?.group && !ui.search.trim()}"`)).join('')}</div>
 <div class="isle-title"><div class="flex"><h2>${ui.search.trim() ? t('Výsledky hledání') : e(current?.title || t('Časovače'))}</h2><span class="count">${shown.length}</span></div>${action('compact', I(ui.compact ? 'grid' : 'list'), 'square', `aria-label="${ui.compact ? t('Zobrazit jako karty') : t('Zobrazit jako seznam')}"`)}</div>
 <div class="isle-board ${ui.compact ? 'compact' : ''}">${
   shown.length
     ? shown
         .map(
           (
             p,
           ) => `<article class="row isle-plan ${p.active ? 'hot' : ''} ${p.s.enabled === false ? 'off' : ''}" ${tag(p)} style="--tone:${p.color}">
 <div class="iptop"><div class="flex">${pic(p)}<div class="name-block">${ui.canEdit && p.managed ? action('edit', title(p), 'name') : `<span class="name">${title(p)}</span>`}<small>${devices(p)}</small></div></div>${pen(p)}</div>
 <div class="iptime"><div>${timeSet(p, 0)}<small>${t('Zapnutí')}</small></div>${I('next')}<div>${timeSet(p, 1)}<small>${t('Vypnutí')}</small></div></div>
 <div class="ipdays"><span>${I('calendar')}${e(p.days)}</span></div>
 <div class="ipbottom">${skip(p)}<div class="flex"><small>${p.s.enabled === false ? t('Pozastaveno') : p.skip ? t('Vynecháno') : t('Aktivní')}</small>${toggle(p)}</div></div>${edits(p)}</article>`,
         )
         .join('')
     : empty()
 }
 ${current && !ui.search.trim() && ui.canEdit ? action('new', I('plus') + t('Nový časovač'), 'addtile', `data-group="${e(current.group)}"`) : ''}</div>${hint}`;
}
