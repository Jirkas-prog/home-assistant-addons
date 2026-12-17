export const VIEWS = ['timeline', 'dial', 'groups'];
export const SWITCHERS = ['tabs', 'menu', 'dock', 'gallery'];
export function readView() {
  try {
    const id = localStorage.getItem('workflow-timers-view');
    if (VIEWS.includes(id)) return id;
  } catch {}
  return 'timeline';
}
export function rememberView(id) {
  if (VIEWS.includes(id))
    try {
      localStorage.setItem('workflow-timers-view', id);
    } catch {}
}

export function readSwitcher() {
  try {
    const mode = localStorage.getItem('workflow-timers-switcher');
    if (SWITCHERS.includes(mode)) return mode;
  } catch {}
  return 'tabs';
}
export function saveSwitcher(mode) {
  if (!SWITCHERS.includes(mode)) return;
  try { localStorage.setItem('workflow-timers-switcher', mode); } catch {}
}

const symbols = [
  '<path d="M3 4v16M7 6h7M12 12h9M6 18h11" stroke-width="2.4"/>',
  '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2M6.5 12a5.5 5.5 0 0 1 5.5-5.5"/>',
  '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
];
const symbol = (i) => `<svg class="i" aria-hidden="true" viewBox="0 0 24 24">${symbols[i]}</svg>`;
export function switcher(ui) {
  const t = (k) => ui.t(k);
  const labels = [t('Časová osa'), t('Ciferník'), t('Skupiny')],
    descriptions = [t('Časovače na společné ose'), t('Celý den v kruhu'), t('Karty podle skupin')];
  const at = VIEWS.indexOf(ui.view),
    mode = ui.switcher;
  const choices = VIEWS.map(
    (key, i) =>
      `<button type="button" data-view="${key}" aria-pressed="${i === at}">${mode === 'gallery' ? `<span class="mini m${i}"><i></i><i></i><i></i></span>` : ''}${symbol(i)}<span>${labels[i]}${mode === 'gallery' ? `<small>${descriptions[i]}</small>` : ''}</span></button>`,
  ).join('');
  if (mode === 'gallery')
    return `<button type="button" class="view-open" aria-haspopup="dialog" data-action="choose-view">${symbol(at)}${labels[at]}<span>⌄</span></button><dialog class="view-gallery" aria-label="${t('Vyberte zobrazení')}"><header class="between"><h2>${t('Vyberte zobrazení')}</h2><button class="square" type="button" data-action="dismiss-view" aria-label="${t('Zavřít')}">×</button></header><div>${choices}</div></dialog>`;
  if (mode === 'menu')
    return `<label class="view-menu">${symbol(at)}<select aria-label="${t('Změnit zobrazení')}" id="view-menu">${VIEWS.map((k, i) => `<option value="${k}" ${i === at ? 'selected' : ''}>${labels[i]}</option>`).join('')}</select></label>`;
  return `<nav class="switcher ${mode}" aria-label="${t('Rozložení')}">${choices}</nav>`;
}
