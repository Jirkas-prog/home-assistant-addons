'use strict';
const $ = id => document.getElementById(id);
const tabs = ['users', 'content', 'overview', 'library', 'model', 'feedback', 'setup'];
const strings = {
  appearance: ['Vzhled', 'Appearance'], studio: ['Studio', 'Studio'], desk: ['Pracovní stůl', 'Desktop'], dock: ['Dok', 'Dock'],
  navigation: ['Navigace', 'Navigation'], sample: ['Ukázka', 'Demo'], covered: ['Vysvětlené', 'Covered'],
  missingConcepts: ['Chybějící', 'Missing'], selection: ['Důvody v tomto výběru', 'Reasons in this selection'],
  detail: ['Proč je karta ve výběru', 'Why this card was picked'],
  view: ['Zobrazení', 'View'], reading: ['Čtečka', 'Reader'],
  choose: ['Vybraný čtenář', 'Selected reader'], recordMode: ['Režim čtení', 'Reading mode'],
  invisible: ['Neviditelně', 'Invisible'], visible: ['Viditelně', 'Visible'],
  invisibleHelp: ['Neviditelně · Čtení se neukládá', 'Invisible · No reading activity is saved'],
  visibleHelp: ['Viditelně · Čtení se ukládá do historie účtu', 'Visible · Reading activity is saved to this account'],
  invisibleNote: ['Vidíte skutečný výběr a výsledky čtenáře. Prohlížení, reakce ani odpovědi se neukládají. Náměty nelze odeslat.', 'See the reader’s actual feed and results. Views, reactions and answers are not saved. Feedback is disabled.'],
  visibleNote: ['Otevřené články, doba čtení, reakce a odpovědi se uloží k vybranému účtu a mohou ovlivnit další výběr.', 'Opened articles, reading time, reactions and answers are saved to the selected account. Reactions and answers can affect recommendations.'],
  privateState: ['Bez záznamu do historie', 'Reading without saving'],
  liveState: ['Čtení se ukládá', 'Saving reading activity'],
  saving: ['Ukládám…', 'Saving…'],
  savedWeb: ['Uloženo', 'Saved'],
  unsaved: ['Neuloženo', 'Unsaved'],
  saveFailed: ['Změny ještě nejsou uložené. Zkontrolujte připojení a zkuste to znovu.', 'Your changes are still pending. Check the connection and try again.'],
  loadFailed: ['Čtečku se nepodařilo načíst. Zkontrolujte připojení a zkuste to znovu.', 'The reader could not load. Check the connection and try again.'],
  discardReader: ['Zavřít bez uložení', 'Discard and close'],
  demoState: ['Ukázka bez historie čtení', 'Demo without reading history'],
  fullLibrary: ['Celá knihovna', 'Full library'], orderHelp: ['Pořadí podle vašich odpovědí a zájmů', 'Order based on your answers and interests'],
  welcome: ['Install Knowledge', 'Install Knowledge'],
  notAdmin: ['Studio je dostupné jen správci Home Assistantu.','Only Home Assistant administrators can access Studio.'],
  restricted: ['Studio je dostupné správci Home Assistantu. Zde si můžete prohlédnout ukázkovou knihovnu.', 'Studio is available to Home Assistant administrators. You can explore the demo library here.'],
  ownReader: ['Přes Home Assistant můžete otevřít svůj čtenářský účet. Studio spravuje pouze správce.', 'Open your own reader account through Home Assistant. Only administrators can manage Studio.'],
  linked: ['Otevřít moje čtení', 'Open my reading'], demo: ['Otevřít ukázku', 'Explore demo'],
  administrator: ['Správce', 'Administrator'], users: ['Uživatelé', 'Users'], usersTitle: ['Správa uživatelů', 'Manage users'],
  usersHelp: ['Vyberte čtenáře, upravte přístup ke složkám nebo přidejte nový účet.', 'Select a reader, edit folder access or add an account.'],
  accountsShort: ['Účty', 'Users'], settingsShort: ['Volby', 'Setup'],
  content: ['Složky','Folders'], contentTitle: ['Složky a obsah','Folders and content'],
  contentHelp: ['Vyberte složku pro správu obsahu a přístupu čtenářů.', 'Choose a folder to manage its content and reader access.'],
  openFolder: ['Otevřít složku','Open folder'], manageFolders: ['Spravovat složky','Manage folders'],
  newFolder: ['Nová složka','New folder'],
  fromParent: ['Přístup přes nadřazenou složku','Included by parent folder'],
  plan: ['Nastavení feedu','Feed settings'], planIntro: ['Profily, váhy složek a odložená témata vybraného čtenáře.', 'Profiles, folder weights and paused topics for the selected reader.'],
  addUser: ['Přidat uživatele', 'Add user'], edit: ['Upravit', 'Edit'], editUser: ['Upravit uživatele', 'Edit user'],
  userName: ['Jméno', 'Name'], password: ['Heslo', 'Password'], newPassword: ['Nové heslo', 'New password'],
  passwordHelp: ['Použijte 12 až 128 znaků.', 'Use 12 to 128 characters.'],
  optionalPassword: ['Pro zachování hesla nechte pole prázdné.', 'Leave blank to keep the current password.'],
  httpWarning: ['Pro bezpečnou správu používejte Home Assistant přes HTTPS. Nezabezpečené připojení nechrání obsah stránky.', 'For secure administration, use Home Assistant over HTTPS. An insecure connection does not protect the contents of this page.'],
  remove: ['Odebrat', 'Remove'], confirmRemove: ['Odebrat uživatele?', 'Remove user?'],
  removeHelp: ['Přístup skončí. Historie zůstane uložená odděleně. Nový účet se stejným jménem ji nezíská.', 'Access ends immediately. History is kept separately. A new account with the same name will not inherit it.'],
  save: ['Uložit změny', 'Save changes'], cancel: ['Zrušit', 'Cancel'], create: ['Vytvořit účet', 'Create account'],
  created: ['Účet byl vytvořen.', 'Account created.'], modified: ['Změny byly uloženy.', 'Changes saved.'],
  removed: ['Přístup uživatele byl odebrán.', 'User access removed.'],
  duplicate: ['Toto jméno už někdo používá. Zvolte jiné.', 'That name is already in use. Choose another.'],
  badName: ['Zadejte jméno o délce 1 až 64 znaků.', 'Enter a name between 1 and 64 characters.'],
  badForm: ['Zkontrolujte jméno, heslo a výběr složek.', 'Check the name, password and selected folders.'],
  saveError: ['Uložení se nepodařilo ověřit. Obnovte seznam uživatelů a zkontrolujte změny.', 'Could not confirm the update. Refresh the user list and check the changes.'],
  folderLimit: ['Povolte nejvýše 32 složek.', 'Choose up to 32 folders.'],
  noAccess: ['Bez přístupu ke článkům', 'No article access'],
  noAccessHelp: ['Bez vybrané složky nebude mít uživatel přístup ke článkům.', 'Without a selected folder the reader cannot access articles.'],
  folderChoice: ['Vybraná složka zahrnuje i všechny podsložky. Po zrušení výběru se obnoví jednotlivé volby.', 'Selecting a folder includes its subfolders. Clear the parent to restore your individual choices.'],
  noUsers: ['Přidejte prvního čtenáře', 'Add the first reader'], noUsersHelp: ['Zvolte jméno, heslo a složky s články. Pak můžete otevřít čtečku jeho pohledem.', 'Choose a name, password and article folders. Then open the reader from their point of view.'],
  noFolders: ['Zatím není dostupná žádná složka.', 'No folders available yet.'],
  noPassword: ['Bez hesla', 'No password'], editAccess: ['Upravit přístup', 'Edit access'],
  selected: ['Vybráno', 'Selected'], accounts: ['Čtenářské účty', 'Reader accounts'],
  collections: ['Složky', 'Folders'], membership: ['Přístup čtenářů', 'Readers with access'],
  detailUser: ['Zobrazit přehled', 'View overview'],
  search: ['Hledat uživatele', 'Find a user'], noMatches: ['Žádné jméno neodpovídá.', 'No matching names.'],
  feedback: ['Náměty', 'Feedback'], feedbackTitle: ['Náměty čtenáře', 'Reader feedback'],
  feedbackHelp: ['Odeslané zprávy vybraného účtu', 'Messages sent from the selected account'],
  noNotes: ['Čtenář zatím neposlal žádné náměty.', 'This reader has not sent any feedback yet.'],
  noteGeneral: ['Obecný námět', 'General feedback'],
  overview: ['Přehled', 'Overview'], library: ['Knihovna', 'Library'], model: ['Výběr', 'For you'], setup: ['Nastavení', 'Settings'],
  overviewTitle: ['Přehled čtení', 'Reading overview'], libraryTitle: ['Obsah knihovny', 'Library coverage'],
  modelTitle: ['Proč právě tyto karty?', 'Why these cards?'], setupTitle: ['Nastavení', 'Settings'],
  adminSubtitle: ['Vzhled Studia a připojení telefonu', 'Studio appearance and phone connection'],
  refresh: ['Obnovit', 'Refresh'], exit: ['Zavřít', 'Sign out'], retry: ['Zkusit znovu', 'Try again'],
  reader: ['Čtenář', 'Reader'], days: ['posledních 90 dní', 'last 90 days'],
  read: ['Otevřené karty', 'Cards opened'], of: ['z celkem', 'out of'], available: ['dostupných', 'available'],
  rated: ['Ohodnocené', 'Rated'], votes: ['hodnocení palcem', 'cards with a thumb rating'],
  saved: ['Se srdíčkem', 'With a heart'], savedHint: ['zvlášť užitečné karty', 'especially useful cards'],
  recall: ['Podíl správných odpovědí', 'Correct answer rate'], correct: ['Uhádl', 'Correct'], incorrect: ['Neuhádl', 'Incorrect'],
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
  signalHelp: ['Palce rozlišují znalost a přínos. Srdíčko posiluje zájem. Když čtenář odpověď neuhádne, může dostat přednost karta se základy. Délka čtení pořadí nemění.', 'Thumbs distinguish familiarity and usefulness. Hearts strengthen interest. A missed answer can bring a foundation card forward. Reading time does not affect the order.'],
  setupPhone: ['Připojení telefonu', 'Connect your phone'],
  step1: ['V telefonu vyberte Home Assistant. Zadejte adresu serveru s HTTPS a portem pro telefon. Výchozí port je 8765.', 'Select Home Assistant on your phone. Enter the HTTPS server address and phone port. The default port is 8765.'],
  step2: ['Přihlaste se jménem a heslem svého čtenářského účtu.', 'Sign in with your reader name and password.'],
  step3: ['Načtěte články. Pokud některá složka chybí, zkontrolujte ve Studiu oprávnění u jména čtenáře.', 'Load the articles. If a folder is missing, check the permissions for this reader in Studio.'],
  loading: ['Načítám…', 'Loading…'], updated: ['Aktualizováno', 'Updated'],
  changed: ['Přístup se změnil. Znovu otevřete svůj přehled.', 'Access changed. Reopen your overview.'],
  expired: ['Platnost přístupu vypršela. Otevřete přehled znovu.', 'Access expired. Reopen the overview.'],
  denied: ['Tento účet nemá přístup ke článkům.', 'This account has no article access.'],
  busy: ['Server právě počítá další přehledy. Zkuste to za chvíli.', 'The server is preparing other reports. Try again shortly.'],
  failed: ['Přehled se nepodařilo načíst. Otevřete panel znovu v Home Assistantu.', 'Unable to load the dashboard. Reopen the panel in Home Assistant.'],
  missing: ['Ve složce chybí feed.json', 'Missing feed.json in folder'], unreadable: ['Složku se nepodařilo přečíst', 'Cannot read folder'],
  invalidFile: ['Zkontrolujte formát a velikost feed.json ve složce', 'Check the format and size of feed.json in folder'],
  unavailable: ['Knihovna není dostupná. Zkontrolujte povolené složky a stav databáze.', 'Library unavailable. Check the granted folders and database status.']
};
let lang = 0, info, studio, selected, report, session, timeout, request, resume, updatedAt, editor;
let current = 'users', invisible = true, scope = '', issue = '', issueFolder = '';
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
    `${t('correct')} ${p.correct} · ${t('incorrect')} ${p.attempts - p.correct}`, p.correct, p.attempts);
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
    const meta = group('meta', el('span', 'topic', card.topic), el('span', 'source', folderName(card.folder)));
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
  for (const f of data.folders) {
    const row = pair(folderName(f.name), f.cards);
    if (studio) row.firstChild.replaceWith(folderShortcut(f.name,'libraryFolder'));
    folders.append(row);
  }
  const label = el('label', '', t('folder'));
  label.htmlFor = 'collection';
  const selector = el('select');
  selector.id = 'collection';
  selector.add(new Option(t('all'), ''));
  for (const f of data.folders) selector.add(new Option(folderName(f.name), f.name));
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

// Sessions and selected identities never go into local storage, URLs or labels.
const personal = ['overview', 'library', 'model', 'feedback'];
const isAdmin = () => info?.admin === true;
const nameOf = () => selected?.name || report?.name || t(scope === 'demo' ? 'sample' : 'reader');
const initial = name => Array.from(name)[0]?.toLocaleUpperCase() || '•';
const sourceLabels = new Map([
  ['rf', ['Pokročilá RF technika','Advanced RF engineering']],
  ['svet', ['Svět a každodenní život','The world and everyday life']],
  ['starter', ['Ukázková knihovna','Sample library']],
  ['starter-rf', ['Rádiová technika','Radio engineering']],
  ['starter-world', ['Zajímavosti ze světa','World curiosities']]
]);
function sourceName(id) {
  const known = sourceLabels.get(id)?.[lang];
  if (known) return known;
  const title = id.replace(/[-_]+/g,' ').trim();
  return title ? title[0].toLocaleUpperCase() + title.slice(1) : id;
}
function displayName(f) {
  if (f.alias) return f.alias;
  if (f.name && (f.name !== f.id || f.editable)) return f.name;
  return sourceName(f.id);
}
function folderShortcut(id, cls, label = folderName(id)) {
  const b = el('button',cls);
  b.type = 'button';
  b.dataset.openFolder = id;
  b.title = t('openFolder')+' · '+label;
  b.setAttribute('aria-label',b.title);
  b.append(icon('folder'), el('span','',label));
  b.onclick = ()=>window.knowledgeEditor.openFolder(id);
  return b;
}
function folderTree(folders) {
  const all = new Map(folders.map(f=>[f.id, f]));
  const children = new Map();
  for (const f of folders) {
    const parent = f.parent || (['starter-rf','starter-world'].includes(f.id) ? 'starter' : '');
    const key = parent !== f.id && all.has(parent) ? parent : '';
    if (!children.has(key)) children.set(key,[]);
    children.get(key).push(f);
  }
  const rows = [], seen = new Set();
  function visit(folder, parent = null) {
    if (seen.has(folder.id)) return;
    seen.add(folder.id);
    const name = displayName(folder);
    const row = {folder,parent,name,depth:parent ? parent.depth+1 : 0,path:parent ? parent.path+' / '+name : name};
    rows.push(row);
    for (const child of children.get(folder.id) || []) visit(child,row);
  }
  for (const folder of children.get('') || []) visit(folder);
  for (const folder of folders) visit(folder);
  return rows;
}
function treeList(host, rows, build) {
  const parents = new Map();
  const tree = el('ul','folderTree');
  for (const row of rows) {
    const item = el('li');
    item.append(build(row));
    let branch = tree;
    if (row.parent) {
      const parent = parents.get(row.parent);
      if (parent.lastElementChild.tagName !== 'UL') parent.append(el('ul'));
      branch = parent.lastElementChild;
    }
    branch.append(item);
    parents.set(row,item);
  }
  host.append(tree);
}
const folderName = id => displayName(studio?.folders.find(folder => folder.id === id) || {id});
function folderStatus(folder) {
  if (folder.issue) return t(({missing:'missing',invalid:'invalidFile'})[folder.issue] || 'unreadable');
  return t('cards') + ' · ' + folder.count;
}
function roster() {
  const section = box('accounts');
  section.querySelector('h2').append(el('span', 'count', studio.users.length));
  const rows = el('div', 'people');
  const none = el('p', 'caption', t('noMatches'));
  none.hidden = true;
  if (studio.users.length > 5) {
    const find = el('input');
    find.type = 'search';
    find.autocomplete = 'off';
    find.placeholder = t('search');
    find.setAttribute('aria-label', t('search'));
    find.oninput = () => {
      const match = find.value.trim().normalize('NFKC').toLocaleLowerCase();
      for (const [i,row] of Array.from(rows.children).entries())
        row.hidden = !studio.users[i].name.toLocaleLowerCase().includes(match);
      none.hidden = !!rows.querySelector('.person:not([hidden])');
    };
    section.append(group('find', icon('search'), find));
  }
  for (const [index, user] of studio.users.entries()) {
    const choose = el('button', 'choose');
    choose.type = 'button';
    choose.setAttribute('aria-pressed', String(user === selected));
    const details = group('personDetails', el('strong','', user.name));
    const grants = group('grants');
    if (!user.hasPassword) grants.append(el('span', 'warn', t('noPassword')));
    if (!user.folders.length) grants.append(el('span', 'warn', t('noAccess')));
    for (const id of user.folders) {
      if (studio.folders.some(f=>f.id===id)) grants.append(folderShortcut(id,'grantChip'));
      else grants.append(el('span','warn',folderName(id)));
    }
    choose.append(el('span','avatar tint' + index % 5,initial(user.name)), details);
    if (user === selected) choose.append(el('span','selectedMark', t('selected')));
    choose.onclick = () => changeReader(user, user === selected ? invisible : true, false);
    const edit = button('edit', () => editUser(user));
    edit.prepend(icon('edit'));
    edit.setAttribute('aria-label', t('edit') + ' · ' + user.name);
    rows.append(group('person',choose,edit,grants));
  }
  if (!studio.users.length) {
    const add = button('addUser', () => editUser());
    add.prepend(icon('add'));
    section.append(group('emptyUsers', icon('users'), el('h3','',t('noUsers')), el('p','',t('noUsersHelp')), add));
  }
  section.append(rows, none);
  const stack = group('stack');
  if (selected) {
    const box = el('section','card readerSummary');
    box.append(group('eyebrow', icon(invisible?'ghost':'eye'),el('span','',t('choose'))),
      el('h2','',selected.name), el('p','', t(invisible?'invisibleNote':'visibleNote')));
    if (selected.folders.length) box.append(action('detailUser','overview'));
    else box.append(button('editAccess',()=>editUser(selected)));
    box.append(button('plan',()=>window.knowledgeEditor.plan()));
    stack.append(box);
  }
  const sources = box('collections');
  sources.querySelector('h2').append(el('span', 'count', studio.folders.length));
  treeList(sources,folderTree(studio.folders),({folder,name})=>{
    const jump = folderShortcut(folder.id,'directory',name);
    jump.append(el('small',folder.issue?'warn':'',folderStatus(folder)),icon('chevron'));
    return jump;
  });
  const create = button('newFolder',()=>window.knowledgeEditor.create());
  create.prepend(icon('add'));
  sources.append(group('quickFolders',button('manageFolders',()=>select('content',true)),create));
  if (!studio.folders.length) sources.append(el('p','',t('noFolders')));
  stack.append(sources);
  $('users').replaceChildren(group('grid userGrid',section,stack));
}
function feedbackList(items) {
  const notes = el('section','card notes');
  if (!items.length) notes.append(group('emptyUsers',icon('mail'),el('p','',t('noNotes'))));
  for (const item of items) {
    const context = item.context || {};
    const date = new Date(item.receivedAt).toLocaleString(document.documentElement.lang,
      {dateStyle:'medium',timeStyle:'short'});
    const line = el('article','noteItem');
    line.append(group('noteMeta',icon('mail'),el('time','',date),
      el('span','topic',context.topic || context.section || t('noteGeneral'))),
      el('p','',item.text));
    if (context.articleTitle) line.append(group('eyebrow',icon('book'),el('small','',context.articleTitle)));
    notes.append(line);
  }
  return notes;
}
function drawReport() {
  const {library:l, preview, model, topTags} = report;
  $('folderLinks').replaceChildren();
  for (const f of report.folders) {
    const link = el('button', 'folderLink');
    link.type = 'button';
    link.append(icon('folder'), el('span', '', folderName(f.name)), el('small', '', f.cards));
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
  $('feedback').replaceChildren(feedbackList(report.feedback || []));
  $('shelf').hidden = !report.folders.length;
}
function banner(key = '', folder = '') {
  issue = key;
  issueFolder = folder;
  const line = $('reportIssue');
  line.hidden = !key;
  line.replaceChildren();
  if (key) {
    line.append(el('span','',t(key) + (folder ? ' · ' + folder : '')));
    if (selected) line.append(button('editAccess',()=>editUser(selected)));
  }
}
function select(name, focus = false) {
  if (['users','content'].includes(name) && !studio || personal.includes(name) && !selected && !scope) return;
  current = name;
  for (const tab of tabs) $(tab).hidden = current !== tab;
  for (const b of document.querySelectorAll('[data-tab]')) {
    const key = b.dataset.tab;
    b.hidden = ['users','content'].includes(key) && !studio || key === 'feedback' && scope === 'demo';
    b.disabled = personal.includes(key) && !selected && !scope;
    if (key === current) b.setAttribute('aria-current', 'page');
    else b.removeAttribute('aria-current');
  }
  $('heading').textContent = t(current + 'Title');
  const details = {overview:'days', library:'fullLibrary', model:'orderHelp', feedback:'feedbackHelp'};
  $('subtitle').textContent = current === 'users' ? t('usersHelp') : current === 'content' ? t('contentHelp') : current === 'setup' ? t('adminSubtitle') :
    (scope === 'demo' ? t('demoState') : nameOf()) + ' · ' + t(details[current]);
  $('addUser').hidden = current !== 'users';
  $('planTools').hidden = !selected || current !== 'model';
  if (!$('planTools').hidden) {
    const planButton = button('plan',()=>window.knowledgeEditor.plan());
    planButton.prepend(icon('settings'));
    $('planTools').replaceChildren(planButton, el('p','',t('planIntro')));
  }
  if (current === 'content') window.knowledgeEditor.show();
  $('reportIssue').hidden = !issue || !personal.includes(current);
  if (focus) {
    window.scrollTo(0,0);
    $('heading').focus({preventScroll:true});
  }
  if (personal.includes(current) && !report && !request && !issue) loadReport(false);
}
function toolbar() {
  const reading = !$('readerView').hidden;
  $('closeReader').setAttribute('aria-pressed',String(!reading));
  $('openReader').setAttribute('aria-pressed',String(reading));
  $('openReader').disabled = !!request || !(selected?.folders.length || scope === 'linked');
  $('identityControls').hidden = !selected;
  $('invisible').setAttribute('aria-pressed',String(invisible));
  $('visible').setAttribute('aria-pressed',String(!invisible));
  document.documentElement.dataset.mode = invisible ? 'invisible' : 'visible';
  document.documentElement.classList.toggle('hasReader', !!selected);
  if (selected) $('readerSelect').selectedIndex = studio.users.indexOf(selected);
  $('modeInfo').textContent = t(invisible?'invisibleNote':'visibleNote');
  $('saveState').hidden = !reading;
}
function renderPanel() {
  const title = selected || scope ? nameOf() : t('administrator');
  $('reader').textContent = title;
  $('roleLabel').textContent = t(selected?'choose':scope?'reader':'administrator');
  $('avatar').textContent = initial(title);
  $('version').textContent = 'Home Assistant · ' + info.version;
  $('signout').hidden = !scope;
  $('home').hidden = true;
  $('report').hidden = false;
  $('readerSelect').replaceChildren();
  if (studio) {
    for (const [i, user] of studio.users.entries()) $('readerSelect').add(new Option(user.name,String(i)));
    roster();
  }
  if (report) drawReport();
  toolbar();
  select(current);
  if (updatedAt) $('status').textContent = t('updated') + ' ' + updatedAt.toLocaleTimeString(document.documentElement.lang);
}
function translate() {
  document.documentElement.lang = lang ? 'en' : 'cs';
  $('langName').textContent = lang ? 'CS' : 'EN';
  $('lang').title = lang ? 'Česky' : 'English';
  $('lang').setAttribute('aria-label',$('lang').title);
  for (const node of document.querySelectorAll('[data-aria]')) {
    node.setAttribute('aria-label', t(node.dataset.aria));
    if (node.tagName === 'BUTTON') node.title = t(node.dataset.aria);
  }
  for (const label of document.querySelectorAll('[data-i]')) label.textContent = t(label.dataset.i);
  $('accessInfo').textContent = t(info?.linked?'ownReader':'restricted');
  if (studio || report) renderPanel();
  if (issue) banner(issue,issueFolder);
  if ($('error').dataset.error) $('error').textContent = t($('error').dataset.error);
}

function formIssue(key, focus) {
  $('formIssue').hidden = !key;
  $('formIssue').textContent = key ? t(key) : '';
  focus?.focus();
}
function dismissEditor() {
  editor?.controller?.abort();
  editor = null;
  $('userForm').reset();
  $('userName').value = $('userPassword').value = $('removeName').textContent = '';
  $('folderOptions').replaceChildren();
  $('userDialog').close();
  formIssue();
}
function editUser(user, fromFolder = '') {
  if (!studio || editor) return;
  editor = {user, fromFolder};
  $('userFields').hidden = false;
  $('confirmRemove').hidden = true;
  $('dialogTitle').textContent = t(user ? 'editUser' : 'addUser');
  $('userName').disabled = $('userPassword').disabled = false;
  $('userName').value = user?.name || '';
  $('userPassword').value = '';
  $('userPassword').required = !user;
  $('passwordLabel').textContent = t(user && user.hasPassword ? 'newPassword' : 'password');
  $('passwordHelp').textContent = [t('passwordHelp'),user?.hasPassword?t('optionalPassword'):'',
    window.isSecureContext?'':t('httpWarning')].filter(Boolean).join(' ');
  $('passwordHelp').classList.toggle('warn', !window.isSecureContext);
  $('removeUser').hidden = !user;
  $('folderOptions').replaceChildren();
  // Keep missing grants visible and editable instead of silently revoking them.
  const available = new Map(studio.folders.map(f=>[f.id,f]));
  for (const id of user?.folders || []) if (!available.has(id)) available.set(id,{id,issue:'missing'});
  const explicit = editor.grants = new Set(user?.folders || []);
  const rows = folderTree([...available.values()]);
  function grants() {
    for (const row of rows) {
      const inherited = !!row.parent?.input.checked;
      row.input.checked = inherited || explicit.has(row.folder.id);
      row.input.disabled = inherited || editor.saving;
      row.input.parentElement.classList.toggle('inherited', inherited);
      row.input.parentElement.title = inherited ? t('fromParent') + ' · ' + row.parent.name : row.path;
    }
    $('grantNote').textContent = t(!available.size?'noFolders':explicit.size?'folderChoice':'noAccessHelp');
  }
  treeList($('folderOptions'),rows,row=>{
    const {folder,name} = row;
    const input = row.input = el('input');
    input.type = 'checkbox';
    input.value = folder.id;
    input.onchange = () => {
      if (input.checked) explicit.add(folder.id);
      else explicit.delete(folder.id);
      grants();
    };
    const label = el('label','folderOption');
    label.append(input,el('span','',name),el('small',folder.issue?'warn':'',folderStatus(folder)));
    return label;
  });
  editor.syncGrants = grants;
  busyEditor(false);
  $('userDialog').showModal();
  const target = rows.find(row=>row.folder.id===fromFolder);
  if (!target) return $('userName').focus();
  target.input.parentElement.classList.add('accessTarget');
  let editable = target;
  while (editable.parent && editable.input.disabled) editable = editable.parent;
  editable.input.focus({preventScroll:true});
  target.input.parentElement.scrollIntoView({block:'center'});
}
function busyEditor(saving) {
  editor.saving = saving;
  $('userForm').setAttribute('aria-busy',String(saving));
  for (const field of $('userForm').querySelectorAll('input,button')) field.disabled = saving;
  editor.syncGrants();
  $('saveUser').textContent = t(saving?'saving':editor.remove?'remove':editor.user?'save':'create');
}
$('removeUser').onclick = () => {
  if (!editor?.user || editor.saving) return;
  formIssue();
  editor.remove = true;
  $('userPassword').value = '';
  $('userFields').hidden = $('removeUser').hidden = true;
  $('confirmRemove').hidden = false;
  $('removeName').textContent = editor.user.name;
  $('dialogTitle').textContent = t('confirmRemove');
  $('saveUser').textContent = t('remove');
  $('cancel').focus();
};
$('dismiss').onclick = $('cancel').onclick = () => dismissEditor();
$('userDialog').oncancel = event => {
  event.preventDefault();
  if (!editor?.saving) dismissEditor();
};
$('userForm').noValidate = true;
$('userForm').onsubmit = async event => {
  event.preventDefault();
  const state = editor;
  if (!state || state.saving || !studio) return;
  const {user,remove} = state;
  const payload = {op:remove?'remove':user?'update':'create'};
  if (user) payload.id = user.id;
  let password = '';
  if (!remove) {
    payload.name = $('userName').value.normalize('NFKC').trim();
    if (!payload.name || Array.from(payload.name).length > 64 || /[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}]/u.test(payload.name))
      return formIssue('badName',$('userName'));
    payload.folders = [...state.grants];
    if (payload.folders.length > 32) return formIssue('folderLimit');
    password = $('userPassword').value.normalize('NFKC');
    const size = Array.from(password).length;
    if ((!user || size) && (size < 12 || size > 128)) return formIssue('passwordHelp',$('userPassword'));
  }
  $('userPassword').value = '';
  formIssue();
  busyEditor(true);
  state.controller = new AbortController();
  const limit = setTimeout(()=>state.controller.abort(),30000);
  try {
    if (password) {
      payload.verifier = await window.knowledgePassword(password);
      password = '';
      if (!payload.verifier || typeof payload.verifier !== 'object') throw new Error('Invalid credentials');
    }
    if (state !== editor) return;
    const updated = await call('studio/users', payload, state.controller.signal);
    if (state !== editor) return;
    const target = remove ? null : updated.users.find(u=>user ? u.id === user.id : u.name === payload.name);
    dismissEditor();
    clearAccount();
    studio = updated;
    selected = target || studio.users.find(u=>u.id===selected?.id) || studio.users[0];
    invisible = true;
    current = 'users';
    updatedAt = new Date();
    renderPanel();
    if (state.fromFolder) window.knowledgeEditor.openFolder(state.fromFolder);
    $('status').textContent = t(remove?'removed':user?'modified':'created');
    $('heading').focus({preventScroll:true});
  } catch (error) {
    if (state !== editor) return;
    if ([401,403].includes(error.code)) return reset('changed');
    busyEditor(false);
    formIssue(({409:'duplicate',400:'badForm'})[error.code] || 'saveError',error.code===409?$('userName'):null);
  } finally { clearTimeout(limit); }
};

async function call(endpoint, body, signal) {
  const opts = {cache:'no-store', credentials:'same-origin', redirect:'error', signal};
  if (body) Object.assign(opts, {method:'POST', headers:{'Content-Type':'application/json'},
    body:JSON.stringify(body), keepalive:endpoint === 'logout' || endpoint === 'events'});
  const response = await fetch('./api/' + endpoint, opts);
  const data = await response.json();
  if (!response.ok) throw {code:response.status, data};
  return data;
}
function logout(key) {
  if (key) call('logout',{session:key}).catch(()=>{});
}
function finishRequest(controller) {
  if (request !== controller) return;
  clearTimeout(controller.limit);
  request = null;
  $('report').setAttribute('aria-busy','false');
  $('refresh').disabled = $('linked').disabled = $('demo').disabled = false;
  toolbar();
}
function startRequest() {
  const controller = new AbortController();
  request = controller;
  controller.limit = setTimeout(()=>controller.abort(),20000);
  $('report').setAttribute('aria-busy','true');
  $('refresh').disabled = $('linked').disabled = $('demo').disabled = true;
  $('status').textContent = t('loading');
  toolbar();
  return controller;
}
function clearAccount() {
  window.knowledgeEditor?.clear();
  $('planTools').replaceChildren();
  window.knowledgeReader?.dispose();
  window.knowledgeReader?.clearDraft();
  if (request) {
    request.abort();
    finishRequest(request);
  }
  clearTimeout(timeout);
  logout(session);
  session = report = null;
  banner();
  for (const id of [...personal,'folderLinks','subtitle','status']) $(id).replaceChildren();
  $('shelf').hidden = true;
}
function clearPanel() {
  if (editor) dismissEditor();
  clearAccount();
  scope = '';
  info = studio = selected = updatedAt = null;
  current = 'users';
  invisible = true;
  for (const id of ['avatar','reader','users','readerSelect','heading','roleLabel','version']) $(id).replaceChildren();
  $('home').hidden = $('report').hidden = $('loading').hidden = true;
  $('linked').hidden = $('demo').hidden = $('retry').hidden = true;
  showError();
  toolbar();
}
function showError(key) {
  $('error').dataset.error = key || '';
  $('error').hidden = !key;
  $('error').textContent = key ? t(key) : '';
}
function reset(key) {
  resume = null;
  clearPanel();
  $('home').hidden = $('retry').hidden = false;
  $('accessInfo').hidden = true;
  showError(key);
}
function reportFailure(error) {
  const folder = ({missing:'missing',unreadable:'unreadable',invalid:'invalidFile'})[error.data?.issue];
  const key = folder || ({401:'changed',403:'denied',429:'busy',503:'unavailable'})[error.code] || 'failed';
  if (!studio) return reset(key);
  if (error.code === 401 || error.code === 403) {
    // Access to Studio itself may have been revoked. Recheck it before showing the user list.
    return boot({...snapshot(), tab:'overview', invisible:true, reading:false, warning:key});
  }
  clearAccount();
  invisible = true;
  current = 'overview';
  banner(key,folder && folderName(error.data.folder));
  renderPanel();
}
function expired() {
  if (!studio) return reset('expired');
  clearAccount();
  current = 'users';
  invisible = true;
  renderPanel();
  $('status').textContent = t('expired');
}
async function loadReport(reading) {
  if (request || document.hidden || !selected && !scope) return;
  const controller = startRequest();
  const {signal} = controller;
  banner();
  try {
    if (selected && !session) {
      const result = await call('studio/select',{account:selected.id, invisible},signal);
      if (request !== controller) { logout(result.session); return; }
      if (!result.session || result.account !== selected.id || result.invisible !== invisible ||
          result.name !== selected.name || !(result.ttl > 0)) {
        logout(result.session);
        throw {code:401};
      }
      session = result.session;
      timeout = setTimeout(expired, result.ttl * 1000);
    }
    const result = await call('overview',session?{mode:'session',session}:{mode:scope},signal);
    if (request !== controller) return;
    if (scope === 'linked' && result.haUserId !== info.haUserId ||
        selected && (result.mode !== 'session' || result.account !== selected.id || result.name !== selected.name || result.invisible !== invisible) ||
        report && report.account !== result.account) throw {code:401};
    report = result;
    updatedAt = new Date();
    finishRequest(controller);
    renderPanel();
    if (reading || controller.reopen) window.knowledgeReader.open();
  } catch (error) {
    if (request === controller) reportFailure(error);
  } finally { finishRequest(controller); }
}
async function boot(saved) {
  clearPanel();
  if (document.hidden) return;
  $('loading').hidden = false;
  const controller = startRequest();
  try {
    const status = await call('status',null,controller.signal);
    if (request !== controller) return;
    info = status;
    const same = saved && saved.ha === info.haUserId && saved.admin === isAdmin();
    if (isAdmin()) {
      const result = await call('studio',null,controller.signal);
      if (request !== controller) return;
      studio = result;
      const previous = same && studio.users.find(u=>u.id===saved.id && u.name===saved.name);
      selected = previous || studio.users[0];
      if (previous) {
        current = saved.tab;
        invisible = saved.invisible;
        if (saved.warning) banner(saved.warning);
      }
      updatedAt = new Date();
      $('loading').hidden = true;
      finishRequest(controller);
      renderPanel();
      if (previous && saved.reading && !request) loadReport(true);
      else if (previous && saved.reading && request) {
        // Restoration uses one overview request, even with a report tab underneath.
        request.reopen = true;
      }
    } else {
      $('accessInfo').hidden = false;
      const linked = info.linked && !!info.haUserId;
      $('linked').hidden = !linked;
      $('demo').hidden = $('home').hidden = false;
      $('loading').hidden = true;
      $('accessInfo').textContent = t(linked?'ownReader':'restricted');
      finishRequest(controller);
      if (same && (saved.scope === 'demo' || linked && saved.scope === 'linked')) {
        scope = saved.scope;
        current = saved.tab;
        invisible = scope === 'demo';
        loadReport(saved.reading);
      }
    }
  } catch (error) {
    if (request === controller) reset(error.code===403?'notAdmin':'failed');
  } finally { finishRequest(controller); }
}
function snapshot() {
  return info && {ha:info.haUserId, admin:isAdmin(), id:selected?.id, name:selected?.name, scope,
    tab:current,invisible,reading:!$('readerView').hidden};
}
function suspend() {
  // A backgrounded tab may return under another Home Assistant administrator.
  resume = info?.haUserId ? snapshot() : null;
  clearPanel();
}
function restore() {
  const previous = resume;
  resume = null;
  boot(previous);
}
function changeReader(user, silent, read) {
  if (!studio || !user) return;
  if (user === selected && silent === invisible) return;
  clearAccount();
  selected = user;
  invisible = silent;
  renderPanel();
  if (read) {
    if (request) request.reopen = true;
    else loadReport(true);
  }
}
function closedReader() {
  toolbar();
  $('openReader').focus({preventScroll:true});
  if (personal.includes(current) || scope) loadReport(false);
}
function leaveReader(next) {
  if (!$('readerView').hidden) window.knowledgeReader.close(false,next);
  else next();
}
$('readerSelect').onchange = () => {
  const target = studio.users[$('readerSelect').selectedIndex];
  const reading = !$('readerView').hidden;
  toolbar();
  leaveReader(()=>changeReader(target,true,reading));
};
for (const name of ['invisible','visible']) {
  $(name).onclick = () => {
    const silent = name === 'invisible';
    if (!selected || silent === invisible) return;
    const reading = !$('readerView').hidden;
    leaveReader(()=>changeReader(selected,silent,reading));
  };
}
$('lang').onclick = () => {
  lang = 1 - lang;
  translate();
  window.knowledgeReader.language();
};
$('linked').onclick = () => { scope='linked'; current='overview'; invisible=false; loadReport(false); };
$('demo').onclick = () => { scope='demo'; current='overview'; invisible=true; loadReport(false); };
$('retry').onclick = $('signout').onclick = () => boot();
$('addUser').onclick = () => editUser();
$('refresh').onclick = () => boot(snapshot());
$('openReader').onclick = () => {
  if (!$('readerView').hidden) return;
  if (report) window.knowledgeReader.open();
  else loadReport(true);
};
$('closeReader').onclick = () => window.knowledgeReader.close();
for (const btn of document.querySelectorAll('[data-tab]')) btn.onclick = () => select(btn.dataset.tab,true);
window.addEventListener('pagehide',suspend);
document.addEventListener('visibilitychange',()=>document.hidden?suspend():restore());
window.addEventListener('pageshow', event=>{ if (event.persisted && !document.hidden) restore(); });
document.addEventListener('DOMContentLoaded',()=>{ translate(); boot(); },{once:true});
