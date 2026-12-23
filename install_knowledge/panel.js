'use strict';
const $ = id => document.getElementById(id);
const tabs = ['overview', 'library', 'model', 'setup'];
const strings = {
  appearance: ['Vzhled', 'Appearance'], studio: ['Studio', 'Studio'], desk: ['Pracovní stůl', 'Desktop'], dock: ['Dok', 'Dock'],
  navigation: ['Navigace', 'Navigation'], sample: ['Ukázka', 'Demo'], covered: ['Vysvětlené', 'Covered'],
  missingConcepts: ['Chybějící', 'Missing'], selection: ['Důvody v tomto výběru', 'Reasons in this selection'],
  detail: ['Proč je karta ve výběru', 'Why this card was picked'],
  adminSubtitle: ['Telefon a přístup ke knihovně', 'Phone and library access'],
  webRead: ['Číst', 'Read'],
  linkedRead: ['Číst přes Home Assistant', 'Read with Home Assistant'],
  toPanel: ['Přehled', 'Dashboard'],
  reading: ['Čtečka článků', 'Article reader'],
  saving: ['Ukládám…', 'Saving…'],
  savedWeb: ['Uloženo', 'Saved'],
  unsaved: ['Neuloženo', 'Unsaved'],
  saveFailed: ['Změny ještě nejsou uložené. Zkontrolujte připojení a zkuste to znovu.', 'Your changes are still pending. Check the connection and try again.'],
  loadFailed: ['Čtečku se nepodařilo načíst. Zkontrolujte připojení a zkuste to znovu.', 'The reader could not load. Check the connection and try again.'],
  discardReader: ['Zavřít bez uložení', 'Discard and close'],
  demoState: ['Ukázka bez historie čtení', 'Demo without reading history'],
  fullLibrary: ['Celá knihovna', 'Full library'], orderHelp: ['Pořadí podle vašich odpovědí a zájmů', 'Order based on your answers and interests'],
  intro: ['Osobní knihovna', 'Personal library'],
  welcome: ['Co si přečtete příště?', 'What will you read next?'],
  description: ['Čtěte karty, ověřujte si znalosti a sledujte, jak se podle vašich odpovědí mění další výběr.', 'Read cards, check your knowledge and see how your feedback shapes the next selection.'],
  demo: ['Otevřít ukázku', 'Explore demo'],
  signin: ['Můj přehled', 'My dashboard'],
  privacy: ['Uvidíte jen články a historii svého čtenářského účtu. Ukázku si můžete prohlédnout i bez něj.', 'Your dashboard shows only your own articles and history. Explore the demo without a reader account.'],
  linked: ['Otevřít přehled přes Home Assistant', 'Dashboard with Home Assistant'],
  tokenLabel: ['Osobní token čtenáře', 'Personal reader token'],
  hint: ['Použijte stejný token jako v telefonu. Přístup platí 15 minut.', 'Use the same token as on your phone. Access expires after 15 minutes.'],
  login: ['Otevřít můj přehled', 'Open my dashboard'],
  secure: ['Pro zadání tokenu otevřete Home Assistant přes HTTPS. Na této adrese můžete použít propojený účet nebo ukázku.', 'Open Home Assistant over HTTPS to enter a token. You can use a linked account or the demo here.'],
  identity: ['Jak propojit účet s Home Assistantem?', 'How do I link my Home Assistant account?'],
  identityHelp: ['Toto je vaše ID v Home Assistantu. Správce ho po ověření vlastníka vyplní do pole ha_user_id u vašeho čtenářského účtu v nastavení doplňku. Po restartu můžete vstupovat bez tokenu.', 'This is your Home Assistant ID. After checking who owns the account, an administrator can put it in ha_user_id for your reader in the app options. Restart the app to enable token-free access.'],
  noIdentity: ['Home Assistant nepředal ověřené ID. Znovu otevřete panel z Home Assistantu. K dispozici je ukázka.', 'Home Assistant did not supply a verified ID. Reopen this panel from Home Assistant. The demo is available.'],
  first: ['Jak přidat čtenáře?', 'How do I add a reader?'],
  firstHelp: ['Správce v konfiguraci doplňku přidá do accounts jedinečné ID, náhodný osobní token a povolené složky. Pro začátek stačí složka starter. Podrobný postup najdete v ukázce na kartě Připojení.', 'In the app configuration, an administrator adds a unique ID, a random personal token and allowed folders under accounts. Start with the starter folder. Open Connection in the demo for a walkthrough.'],
  overview: ['Přehled', 'Overview'], library: ['Knihovna', 'Library'], model: ['Doporučení', 'For you'], setup: ['Připojení', 'Connection'],
  overviewTitle: ['Moje čtení', 'My reading'], libraryTitle: ['Obsah knihovny', 'Library coverage'],
  modelTitle: ['Proč právě tyto karty?', 'Why these cards?'], setupTitle: ['Připojení telefonu', 'Connect your phone'],
  refresh: ['Obnovit', 'Refresh'], exit: ['Zavřít', 'Sign out'], retry: ['Zkusit znovu', 'Try again'],
  reader: ['Čtenář', 'Reader'], days: ['posledních 90 dní', 'last 90 days'],
  read: ['Otevřené karty', 'Cards opened'], of: ['z celkem', 'out of'], available: ['dostupných', 'available'],
  rated: ['Ohodnocené', 'Rated'], votes: ['hodnocení palcem', 'cards with a thumb rating'],
  saved: ['Se srdíčkem', 'With a heart'], savedHint: ['zvlášť užitečné karty', 'especially useful cards'],
  recall: ['Úspěšnost vybavení', 'Successful recall'], attempts: ['pokusů', 'attempts'], empty: ['zatím bez odpovědí', 'no answers yet'],
  queue: ['Další na řadě', 'Up next'], queueHelp: ['Aktuální pořadí na serveru. Otevření přehledu do historie nic nepřidá.', 'Current server order. Opening this dashboard adds no reading events.'],
  showMore: ['Vysvětlit pořadí', 'Explain this order'], showLibrary: ['Prozkoumat knihovnu', 'Explore library'],
  coverage: ['Pokrytí pojmů', 'Concept coverage'], prerequisite: ['vysvětlených předpokladů', 'prerequisites explained'],
  coverageHelp: ['Kolik požadovaných pojmů vysvětlují karty napříč všemi povolenými složkami.', 'How many required concepts are taught across all allowed folders.'],
  noPrereqs: ['Karty nemají uvedené předpoklady.', 'These cards have no listed prerequisites.'],
  top: ['Nejčastější štítky', 'Most common tags'], topHelp: ['Číslo udává počet karet se štítkem v celé knihovně.', 'The number shows how many cards have the tag across all allowed folders.'],
  folders: ['Povolené složky', 'Allowed folders'], folder: ['Zobrazit statistiky pro', 'Show statistics for'],
  all: ['Všechny složky', 'All folders'], cards: ['Karty', 'Cards'], topics: ['Témata', 'Topics'], tags: ['Štítky', 'Tags'],
  concepts: ['Vysvětlené pojmy', 'Concepts taught'], withLearning: ['Karty s cílem učení', 'Cards with learning goals'],
  withoutTags: ['Karty bez štítků', 'Cards without tags'], unresolved: ['Chybějící základy', 'Missing foundations'],
  ideas: ['Co doplnit do knihovny', 'What to add next'],
  ideasHelp: ['Tyto pojmy karty předpokládají, ale žádná dostupná karta je přímo neučí. Číslo ukazuje, kolik karet pojem vyžaduje. Návrhy zahrnují všechny povolené složky.', 'These prerequisites are missing from the learning goals across all allowed folders. The number shows how many cards require each concept.'],
  noIdeas: ['Ve zpřístupněné knihovně nejsou další požadavky na doplnění pojmů.', 'There are no additional missing prerequisites in this library.'],
  noTags: ['Štítky pomohou najít související články.', 'Tags help identify related cards.'],
  reason: ['Důvody výběru', 'Why they were picked'], mix: ['Pestrý výběr', 'Topic mix'], interest: ['Váš zájem', 'Your interest'],
  review: ['Opakování', 'Review'], advance: ['Navazující látka', 'Next step'], practice: ['Doplnění základů', 'Foundation'], discover: ['Nové téma', 'Discovery'],
  mixHelp: ['Výběr střídá témata dostupná v knihovně.', 'The feed balances topics in your library.'],
  interestHelp: ['Karta navazuje na obsah, který jste dříve označili jako přínosný.', 'The card relates to material you found useful.'],
  reviewHelp: ['Tuto kartu už jste viděli. Termín opakování se plánuje zvlášť.', 'You’ve seen this card before. Its review is scheduled separately.'],
  advanceHelp: ['Podle vašich reakcí už znáte některé základy pro tuto kartu.', 'Your feedback suggests you already know some of the foundations for this card.'],
  practiceHelp: ['Užitečný základ k otázce, která vám dříve dělala potíže.', 'A foundation for a question you previously struggled with.'],
  discoverHelp: ['Do výběru se dostává téma, které v něm dosud nebylo.', 'This topic has not yet appeared in this selection.'],
  learning: ['Jak se model učí', 'How the model learns'], intervals: ['Rozestupy mezi odpověďmi', 'Intervals between answers'],
  memoryHelp: ['Model sleduje, po jak dlouhé době si odpověď ještě vybavíte. Opravy s odstupem kratším než šest hodin sloučí do jednoho pokusu.', 'The model learns how long you remember each answer. It groups corrections less than six hours apart into one attempt.'],
  startHelp: ['Odpovězte po delší pauze na stejnou otázku. Model potřebuje dvě časově oddělené odpovědi.', 'Try the same question again after a break. The model needs two spaced answers.'],
  signal: ['Co ovlivňuje výběr', 'What shapes the feed'],
  signalHelp: ['Palce rozlišují znalost a přínos. Srdíčko posiluje zájem. Při neúspěšném vybavení může dostat přednost karta se základy. Délka čtení pořadí nemění.', 'Thumbs distinguish familiarity and usefulness. Hearts strengthen interest. A missed answer can bring a foundation card forward. Reading time does not affect the order.'],
  setupPhone: ['Android', 'Android'], step1: ['V aplikaci zvolte zdroj Home Assistant. Zadejte adresu svého serveru s HTTPS a portem pro telefon. Výchozí port je 8765.', 'Choose Home Assistant in the Android app. Enter your server’s HTTPS address and phone port. The default port is 8765.'],
  step2: ['Vložte svůj čtenářský token. ID z Home Assistantu slouží pouze k přihlášení do panelu.', 'Enter your personal reader token. Your Home Assistant ID only signs you into this dashboard.'],
  step3: ['U místního certifikátu porovnejte otisk s protokolem doplňku a vložte ho do aplikace. Poté načtěte feed.', 'For a local certificate, verify the fingerprint against the app log and paste it into Android. Then refresh the feed.'],
  pin: ['Otisk certifikátu SHA-256', 'Certificate fingerprint (SHA-256)'], copy: ['Kopírovat', 'Copy'], copied: ['Zkopírováno', 'Copied'],
  manual: ['Označte a zkopírujte hodnotu ručně.', 'Select the value and copy it manually.'],
  admin: ['Nastavení čtenáře', 'Reader setup'], adminHelp: ['Správce upravuje účty v konfiguraci doplňku v Home Assistantu. Panel žádná oprávnění nemění.', 'Administrators edit accounts in Home Assistant app configuration. This dashboard cannot change permissions.'],
  accountId: ['Při změně tokenu zachovejte stejné ID čtenáře, aby zůstala zachována historie.', 'Keep the reader ID when rotating a token to preserve history.'],
  grant: ['Do pole folders zapište názvy složek oddělené čárkami. Použijte starter pro ukázkový obsah nebo none pro odebrání přístupu.', 'Enter comma-separated folder names in folders. Use starter for built-in content or none to revoke access.'],
  secret: ['Pro každého čtenáře vytvořte vlastní náhodný token o délce 32 až 128 znaků. Uložte ho do správce hesel a do pole token v konfiguraci.', 'Create a separate random token of 32 to 128 characters for each reader. Save it in a password manager and in the token field in configuration.'],
  draft: ['Návrh nového účtu', 'New reader draft'],
  idLabel: ['ID nového čtenáře', 'New reader ID'],
  allowLabel: ['Složky oddělené čárkami', 'Comma-separated folders'],
  idHelp: ['Použijte 1 až 48 malých písmen bez diakritiky, číslic, podtržítek nebo pomlček. Začněte písmenem nebo číslicí.', 'Use 1 to 48 lowercase letters, digits, underscores or dashes. Start with a letter or digit.'],
  folderHelp: ['Zadejte nejvýše 32 různých složek ve stejném formátu jako ID. Použijte none samostatně. Nekombinujte starter s jeho částmi.', 'Enter up to 32 distinct folder names in the same format as the ID. Use none alone. Do not mix starter with its subsets.'],
  generate: ['Připravit účet a token', 'Create draft and token'],
  snippet: ['Vložte tuto jednu položku pod accounts. Před uložením zkontrolujte jedinečnost ID a oprávnění ke složkám. Ostatní účty zachovejte.', 'Add this single entry under accounts. Check that the ID is unique and the folders are correct before saving. Keep the existing readers.'], generated: ['Návrh uložte do správce hesel. Začne platit až po uložení v konfiguraci a restartu doplňku. Při zavření nebo obnovení panelu se ztratí.', 'Save this draft in a password manager. It takes effect after saving the configuration and restarting the app. Closing or refreshing the dashboard discards it.'],
  hide: ['Zahodit návrh', 'Discard draft'], loading: ['Načítám přehled…', 'Loading dashboard…'],
  updated: ['Aktualizováno', 'Updated'], expired: ['Přístup vypršel. Přihlaste se znovu.', 'Access expired. Sign in again.'],
  changed: ['Přihlášení nebo propojení účtu se změnilo. Vyberte, jak chcete pokračovat.', 'Your login or reader link changed. Choose how to continue.'],
  invalid: ['Přihlášení se nezdařilo. Zkontrolujte čtenářský token nebo propojení účtu.', 'Unable to sign in. Check your reader token or account link.'],
  denied: ['Tento účet nemá přístup ke kartám. Správce může zkontrolovat pole folders.', 'This reader has no accessible cards. Ask the administrator to check folders.'],
  busy: ['Server právě počítá další přehledy. Zkuste to za chvíli.', 'The server is preparing other reports. Try again shortly.'],
  failed: ['Přehled se nepodařilo načíst. Otevřete panel znovu v Home Assistantu.', 'Unable to load the dashboard. Reopen the panel in Home Assistant.'],
  missing: ['Ve složce chybí feed.json', 'Missing feed.json in folder'], unreadable: ['Složku se nepodařilo přečíst', 'Cannot read folder'],
  invalidFile: ['Zkontrolujte formát a velikost feed.json ve složce', 'Check the format and size of feed.json in folder'],
  unavailable: ['Knihovna není dostupná. Zkontrolujte povolené složky a stav databáze.', 'Library unavailable. Check the granted folders and database status.']
};

let lang = 0, info, report, session, expiry, updatedAt, timeout, request, alertKey, alertSuffix;
let current = 'overview';
const skinKey = 'install-knowledge.panel.skin';
const skins = ['studio', 'desk', 'dock'];

// Only the visual preference is persisted, independent of the current reader.
function setSkin(skin, save = false) {
  if (!skins.includes(skin)) skin = 'studio';
  document.documentElement.dataset.skin = skin;
  for (const btn of document.querySelectorAll('[data-skinchoice]')) {
    btn.setAttribute('aria-pressed', String(btn.dataset.skinchoice === skin));
  }
  if (save) {
    try { localStorage.setItem(skinKey, skin); } catch { /* Storage is optional in embedded browsers. */ }
  }
}
let skin;
try { skin = localStorage.getItem(skinKey); } catch { /* Default to Studio. */ }
setSkin(skin);
for (const btn of document.querySelectorAll('[data-skinchoice]')) {
  btn.onclick = () => setSkin(btn.dataset.skinchoice, true);
}

function svg(tag, attributes) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [k, v] of Object.entries(attributes)) node.setAttribute(k, v);
  return node;
}
function icon(name, image = false) {
  const node = svg('svg', {'aria-hidden': 'true', class: image ? 'art' : 'icon'});
  node.append(svg('use', {href: (image ? '#ill-' : '#i-') + name}));
  return node;
}
function thumbnail(topic) {
  const normalized = topic.toLowerCase();
  const picture = [
    ['wave', /^(rf|hudba|music|radio|fyzika|physics)$/],
    ['orbit', /^(vesmír|space|čas|time|astronom)/],
    ['peaks', /^(země|earth|klima|climate|příroda|nature|ekolog)/],
    ['charts', /^(ekonomie|econom|data|statist|projekt|project)/],
    ['geo', /^(map|geogr|histor|jazyk|language)/],
    ['art', /^(umění|art|design|kultur|cultur)/]
  ].find(([, pattern]) => pattern.test(normalized))?.[0] || 'pages';
  return group('thumbnail ' + picture, icon(picture, true));
}
function action(label, tab) {
  const btn = button(label, () => select(tab, true));
  btn.append(icon('arrow'));
  btn.classList.add('go');
  return btn;
}
function progressBar(value, total, name) {
  const bar = el('progress');
  bar.max = Math.max(1, total);
  bar.value = value;
  bar.setAttribute('aria-label', name);
  return bar;
}
const t = key => strings[key][lang];
function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
}
function button(label, fn) {
  const node = el('button', 'soft', t(label));
  node.type = 'button';
  node.onclick = fn;
  return node;
}
function box(title, help) {
  const node = el('section', 'card ' + title);
  node.append(el('h2', '', t(title)));
  if (help) node.append(el('p', '', t(help)));
  return node;
}
function group(cls, ...items) {
  const row = el('div', cls);
  row.append(...items);
  return row;
}
function pair(label, value) {
  return group('pair', el('span', '', label), el('b', '', value));
}
function copyBox(value) {
  const code = el('code', 'code', value);
  const copy = button('copy', async () => {
    try {
      await navigator.clipboard.writeText(value);
      copy.textContent = t('copied');
    } catch {
      copy.textContent = t('manual');
      const range = document.createRange();
      range.selectNodeContents(code);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
    }
  });
  copy.classList.add('copy');
  return group('copyField', code, copy);
}
function barList(items) {
  const list = el('div', 'tags');
  const max = Math.max(1, ...items.map(item => item.cards));
  for (const {term, cards} of items) {
    list.append(group('barRow', el('span', '', term), progressBar(cards, max, term), el('b', '', cards)));
  }
  return list;
}
function terms(title, help, items, fallback) {
  const card = box(title);
  if (items.length) card.append(barList(items));
  card.append(el('p', 'caption', t(items.length ? help : fallback)));
  return card;
}
function metrics({progress: p, library: l}) {
  const row = el('div', 'metrics');
  const metric = (title, symbol, value, note, count, total) => {
    const item = group('metric ' + title,
      group('metricName', icon(symbol), el('span', '', t(title))),
      el('b', '', value), el('small', '', note));
    if (total) item.append(progressBar(count, total, t(title)));
    row.append(item);
  };
  metric('read', 'book', p.opened, [t('of'), l.cards, t('available')].join(' '), p.opened, l.cards);
  metric('rated', 'thumb', p.rated, t('votes'), p.rated, l.cards);
  metric('saved', 'heart', p.hearts, t('savedHint'), p.hearts, l.cards);
  metric('recall', 'target', p.attempts ? Math.round(100 * p.correct / p.attempts) + ' %' : '—',
    p.attempts ? p.correct + ' / ' + p.attempts + ' ' + t('attempts') : t('empty'), p.correct, p.attempts);
  return row;
}
function coverage(l) {
  const card = box('coverage');
  if (l.prerequisites) {
    const pct = 100 * l.covered / l.prerequisites;
    const ring = svg('svg', {viewBox:'0 0 120 120', 'aria-hidden':'true'});
    const base = {cx:60, cy:60, r:51, pathLength:100, fill:'none', 'stroke-width':12};
    ring.append(svg('circle', {...base, class:'ringBase'}), svg('circle', {...base, class:'ringValue',
      transform:'rotate(-90 60 60)', 'stroke-dasharray':pct + ' ' + (100 - pct)}));
    const graph = group('ring', ring, el('strong', '', Math.round(pct) + ' %'));
    const labels = group('legend', pair(t('covered'), l.covered), pair(t('missingConcepts'), l.unresolved));
    card.append(group('breakdown', graph, labels), el('p', 'caption', t('coverageHelp')));
  } else card.append(el('p', '', t('noPrereqs')));
  return card;
}
function queue(items, explain) {
  const list = box(explain ? 'reason' : 'queue', 'queueHelp');
  items.forEach((card, i) => {
    const reason = ['practice', 'discover', 'mix', 'advance', 'review', 'interest'].includes(card.reason)
      ? card.reason : 'mix';
    const article = el('div', 'article');
    const meta = group('meta', el('span', 'topic', card.topic), el('span', 'source', card.folder));
    article.append(meta, el('h3', '', card.title));
    const badge = el('span', 'reasonTag ' + reason, t(reason));
    const row = group('entry', el('span', 'number', String(i + 1).padStart(2, '0')), thumbnail(card.topic), article);
    if (explain) {
      row.tabIndex = -1;
      article.append(badge);
      if (card.label) article.append(el('span', 'tag', card.label));
      article.append(el('p', '', t(reason + 'Help')));
    } else {
      article.append(badge);
      const open = el('button', 'openEntry');
      open.type = 'button';
      open.setAttribute('aria-label', t('detail') + ' · ' + card.title);
      open.append(icon('chevron'));
      open.onclick = () => {
        select('model');
        const target = $('model').querySelectorAll('.entry')[i];
        target.focus({preventScroll:true});
        target.scrollIntoView({block:'center'});
      };
      row.append(open);
    }
    list.append(row);
  });
  if (!explain) list.append(action('showMore', 'model'));
  return list;
}
function library(data, tags) {
  const folders = box('folders');
  for (const f of data.folders) folders.append(pair(f.name, f.cards));
  const label = el('label', '', t('folder'));
  label.htmlFor = 'collection';
  const selector = el('select');
  selector.id = 'collection';
  selector.add(new Option(t('all'), ''));
  for (const f of data.folders) selector.add(new Option(f.name, f.name));
  const stats = el('div', 'stats');
  selector.onchange = () => {
    const folder = data.folders.find(f => f.name === selector.value) || data.library;
    const rows = ['cards', 'topics', 'tags', 'concepts', 'withLearning', 'withoutTags', 'unresolved'];
    stats.replaceChildren(...rows.map(k => pair(t(k), folder[k])));
  };
  selector.onchange();
  folders.append(label, selector, stats);
  const ideas = box('ideas', data.tips.length ? 'ideasHelp' : 'noIdeas');
  for (const item of data.tips) ideas.append(pair(item.term, item.cards));
  return group('grid equal', group('stack', folders, tags), group('stack', coverage(data.library), ideas));
}
function setup(data) {
  const phone = box('setupPhone');
  const steps = el('ol');
  for (const key of ['step1', 'step2', 'step3']) steps.append(el('li', '', t(key)));
  phone.append(steps, el('h3', '', t('pin')), copyBox(info.pin));
  const admin = box('admin', 'adminHelp');
  for (const k of ['accountId', 'grant', 'secret']) admin.append(el('p', '', t(k)));
  if (window.isSecureContext && crypto.getRandomValues) {
    const area = el('div', 'draft');
    const id = el('input'), folders = el('input'), problem = el('p', 'notice');
    id.id = 'draftReader';
    folders.id = 'draftFolders';
    id.maxLength = 48;
    folders.maxLength = 1600;
    id.placeholder = 'reader';
    folders.value = 'starter';
    const idLabel = el('label', '', t('idLabel')), folderLabel = el('label', '', t('allowLabel'));
    idLabel.htmlFor = id.id;
    folderLabel.htmlFor = folders.id;
    problem.setAttribute('role', 'alert');
    const edit = () => {
      problem.hidden = true;
      area.replaceChildren(el('h3', '', t('draft')), idLabel, id, folderLabel, folders, problem, generate);
    };
    const generate = button('generate', () => {
      const valid = value => /^[a-z0-9][a-z0-9_-]{0,47}$/.test(value);
      const reader = id.value.trim();
      const names = folders.value.split(',').map(name => name.trim());
      const set = new Set(names);
      const reject = (key, field) => {
        problem.textContent = t(key);
        problem.hidden = false;
        field.focus();
      };
      if (!valid(reader)) return reject('idHelp', id);
      if (!names.every(valid) || names.length > 32 || set.size !== names.length ||
          (set.has('none') && names.length !== 1) ||
          (set.has('starter') && (set.has('starter-world') || set.has('starter-rf')))) {
        return reject('folderHelp', folders);
      }
      const bytes = crypto.getRandomValues(new Uint8Array(32));
      const token = Array.from(bytes, c => c.toString(16).padStart(2, '0')).join('');
      const yaml = '- id: "' + reader + '"\n  folders: "' + names.join(',') + '"\n  token: "' + token + '"';
      const discard = button('hide', edit);
      discard.id = 'discard';
      area.replaceChildren(el('p', 'notice', t('generated')), el('p', '', t('snippet')), copyBox(yaml), discard);
      discard.focus({preventScroll:true});
    });
    generate.id = 'generate';
    edit();
    admin.append(area);
  }
  const access = box('folders');
  for (const f of data.folders) access.append(pair(f.name, f.cards));
  return group('grid equal', group('stack', phone, access), admin);
}
function select(name, focus = false) {
  if (current === 'setup' && name !== current) $('discard')?.click();
  current = name;
  for (const tab of tabs) $(tab).hidden = current !== tab;
  for (const btn of document.querySelectorAll('[data-tab]')) {
    if (btn.dataset.tab === current) btn.setAttribute('aria-current', 'page');
    else btn.removeAttribute('aria-current');
  }
  $('heading').textContent = t(current + 'Title');
  if (report) {
    const details = {
      overview: t('days'),
      library: t('fullLibrary'),
      model: t('orderHelp'),
      setup: t('adminSubtitle')
    };
    const name = report.mode === 'demo' ? t('demoState') : report.account;
    $('subtitle').textContent = name + ' · ' + details[current];
  }
  if (focus) {
    window.scrollTo(0, 0);
    $('heading').focus({preventScroll:true});
  }
}
function draw() {
  const {library: l, preview, model, topTags} = report;
  const name = report.mode === 'demo' ? t('sample') : report.account;
  $('reader').textContent = name;
  $('avatar').textContent = Array.from(name).slice(0, 1).join('').toUpperCase();
  $('folderLinks').replaceChildren();
  for (const f of report.folders) {
    const link = el('button', 'folderLink');
    link.type = 'button';
    link.append(icon('folder'), el('span', '', f.name), el('small', '', f.cards));
    link.onclick = () => {
      select('library', true);
      $('collection').value = f.name;
      $('collection').onchange();
    };
    $('folderLinks').append(link);
  }
  const tags = () => terms('top', 'topHelp', topTags, 'noTags');
  const coverageBox = coverage(l);
  coverageBox.append(action('showLibrary', 'library'));
  $('overview').replaceChildren(metrics(report), group('grid', queue(preview.slice(0, 5), false),
    group('stack', coverageBox, tags())));
  $('library').replaceChildren(library(report, tags()));
  const learning = box('learning');
  learning.append(pair(t('intervals'), model.samples), el('p', '', t('memoryHelp')));
  if (!model.samples) learning.append(el('p', '', t('startHelp')));
  const reasons = ['review','interest','advance','practice','discover','mix'].map(key =>
    ({term: t(key), cards: preview.filter(item => item.reason === key).length})).filter(item => item.cards);
  const mix = box('selection');
  mix.append(barList(reasons));
  $('model').replaceChildren(group('grid', queue(preview, true),
    group('stack', learning, ...(reasons.length ? [mix] : []), box('signal', 'signalHelp'))));
  $('setup').replaceChildren(setup(report));
  select(current);
  $('status').textContent = t('updated') + ' ' + updatedAt.toLocaleTimeString(document.documentElement.lang);
}
function translate() {
  document.documentElement.lang = lang ? 'en' : 'cs';
  $('langName').textContent = lang ? 'CS' : 'EN';
  $('lang').title = lang ? 'Česky' : 'English';
  for (const node of document.querySelectorAll('[data-aria]')) {
    node.setAttribute('aria-label', t(node.dataset.aria));
    if (node.tagName === 'BUTTON') node.title = t(node.dataset.aria);
  }
  for (const label of document.querySelectorAll('[data-i]')) label.textContent = t(label.dataset.i);
  const valid = Boolean(info?.haUserId);
  $('linked').hidden = $('readLinked').hidden = !info?.linked;
  $('openReader').hidden = !report || report.mode === 'demo';
  $('auth').hidden = !valid || !window.isSecureContext;
  $('token').disabled = $('auth').hidden;
  $('secure').hidden = !info || (valid && window.isSecureContext);
  $('secure').textContent = t(valid ? 'secure' : 'noIdentity');
  $('identity').hidden = !valid;
  $('ownId').replaceChildren(...(valid ? [copyBox(info.haUserId)] : []));
  if (alertKey) $('error').textContent = t(alertKey) + alertSuffix;
  if (report) draw();
}
function showError(key, suffix = '') {
  alertKey = key;
  alertSuffix = suffix;
  $('error').hidden = !key;
  $('error').textContent = key ? t(key) + suffix : '';
}
function pending(active) {
  for (const id of ['refresh','login','demo','linked','retry','openReader','readLinked']) $(id).disabled = active;
  $('report').setAttribute('aria-busy', String(active));
  if (active) $('status').textContent = t('loading');
}
async function call(endpoint, body, signal) {
  const opts = {cache:'no-store', credentials:'same-origin', redirect:'error', signal};
  if (body) Object.assign(opts, {method:'POST', headers:{'Content-Type':'application/json'},
    body:JSON.stringify(body), keepalive:endpoint === 'logout' || endpoint === 'events'});
  const response = await fetch('./api/' + endpoint, opts);
  const data = await response.json();
  if (!response.ok) throw {code:response.status, data};
  return data;
}
let resume;
function clearView() {
  report = info = null;
  for (const tab of tabs) $(tab).replaceChildren();
  for (const id of ['avatar', 'folderLinks', 'reader', 'heading', 'subtitle', 'status']) $(id).replaceChildren();
  $('token').value = '';
  $('report').hidden = $('signout').hidden = true;
  for (const detail of document.querySelectorAll('details')) detail.open = false;
  showError();
  translate();
}
function closeReport(message, suffix = '', reload = true) {
  window.knowledgeReader?.dispose();
  request?.abort();
  request = null;
  clearTimeout(timeout);
  if (session) call('logout', {session}).catch(() => {});
  session = expiry = resume = null;
  current = 'overview';
  clearView();
  $('home').hidden = false;
  pending(false);
  if (reload && !document.hidden) load('status', null, message, suffix);
}
function suspend() {
  // Hide personal fields immediately. Keep only the identity needed to check a return.
  if (report) resume = {mode:session ? 'session' : report.mode, account:report.account, id:info.haUserId,
    reading:window.knowledgeReader?.dispose()};
  request?.abort();
  request = null;
  clearView();
  $('home').hidden = true;
}
function restore() {
  if (expiry && Date.now() >= expiry) return closeReport('expired');
  load(resume?.mode || 'status');
}
async function load(mode, token, message, suffix, read = false) {
  if (request) return;
  const controller = new AbortController();
  request = controller;
  const limit = setTimeout(() => controller.abort(), 20000);
  const previous = resume || (info && {id:info.haUserId, account:report?.account});
  pending(true);
  showError();
  try {
    const status = await call('status', null, controller.signal);
    if (request !== controller) return;
    info = status;
    $('version').textContent = 'Home Assistant · ' + info.version;
    $('retry').hidden = true;
    if (mode === 'status') {
      $('home').hidden = false;
      $('status').textContent = '';
      translate();
      showError(message, suffix);
      return;
    }
    if (previous?.id !== info.haUserId || (mode === 'linked' && !info.linked)) {
      return closeReport('changed');
    }
    const payload = {mode};
    if (mode === 'token') payload.token = token;
    if (mode === 'session') payload.session = session;
    const result = await call('overview', payload, controller.signal);
    if (request !== controller) return;
    if (mode === 'token') {
      session = result.session;
      expiry = Date.now() + Math.min(900, result.ttl) * 1000;
      timeout = setTimeout(() => closeReport('expired'), expiry - Date.now());
    }
    // A login or a grant may have changed between the two requests.
    if ((mode !== 'demo' && result.haUserId !== info.haUserId) ||
        (previous?.account && previous.account !== result.account)) return closeReport('changed');
    if (expiry && Date.now() >= expiry) return closeReport('expired');
    delete result.session;
    resume = null;
    report = result;
    updatedAt = new Date();
    translate();
    $('home').hidden = true;
    $('report').hidden = $('signout').hidden = false;
    if (!previous?.account) window.scrollTo(0, 0);
    if (read || previous?.reading) window.knowledgeReader?.open();
  } catch (error) {
    if (request !== controller) return;
    if (mode === 'status') {
      closeReport(null, '', false);
      $('demo').disabled = true;
      $('retry').hidden = false;
      showError('failed');
      return;
    }
    const issue = {missing:'missing',unreadable:'unreadable',invalid:'invalidFile'}[error.data?.issue];
    if (issue && error.data.folder) closeReport(issue, ' · ' + error.data.folder);
    else closeReport(({401: mode === 'session' ? 'expired' : 'invalid', 403:'denied',
      429:'busy', 503:'unavailable'})[error.code] || 'failed');
  } finally {
    clearTimeout(limit);
    if (request === controller) {
      request = null;
      pending(false);
    }
  }
}
$('lang').onclick = () => { lang = 1 - lang; translate(); };
$('auth').onsubmit = event => {
  event.preventDefault();
  const token = $('token').value.trim();
  $('token').value = '';
  if (window.isSecureContext && info?.haUserId) load('token', token);
};
$('demo').onclick = () => { $('token').value = ''; load('demo'); };
$('linked').onclick = () => { $('token').value = ''; load('linked'); };
$('readLinked').onclick = () => { $('token').value = ''; load('linked', null, null, '', true); };
$('openReader').onclick = () => window.knowledgeReader.open();
$('retry').onclick = () => load('status');
$('signout').onclick = () => { closeReport(); window.scrollTo(0, 0); };
$('refresh').onclick = () => load(session ? 'session' : report.mode);
for (const btn of document.querySelectorAll('[data-tab]')) btn.onclick = () => select(btn.dataset.tab);
window.addEventListener('pagehide', () => closeReport(null, '', false));
document.addEventListener('visibilitychange', () => document.hidden ? suspend() : restore());
window.addEventListener('pageshow', event => { if (event.persisted && !document.hidden) restore(); });
translate();
load('status');
