'use strict';
// Administration stays in Studio. The reader frame has a separate, session-scoped bridge.
window.knowledgeEditor = (() => {
  const panel = $('content'), dialog = $('toolDialog'), form = $('toolForm'), body = $('toolBody');
  const submit = $('toolSubmit'), issue = $('toolIssue'), remove = $('toolRemove');
  const tr = (cs,en) => lang ? en : cs;
  const kindLabel = kind => kind === 'study' ? tr('Učební karty','Study cards') : tr('Články','Articles');
  const maxBytes = 2 * 1024 * 1024;
  let folderId, listRequest, currentTool, query = '';
  const editable = () => folderTree(studio.folders.filter(folder=>folder.editable));
  function command(label, symbol, run, cls='soft') {
    const b = el('button',cls);
    b.type = 'button';
    if (symbol) b.append(icon(symbol));
    b.append(el('span','',label));
    b.onclick = run;
    return b;
  }
  function field(host, id, label, node) {
    node.id = id;
    const caption = el('label','',label);
    caption.htmlFor = id;
    host.append(group('toolField',caption,node));
    return node;
  }
  function textField(host, id, label, value='', max=0, rows=0, required=false) {
    const node = el(rows ? 'textarea' : 'input');
    if (rows) node.rows = rows;
    if (max) node.maxLength = max;
    node.required = required;
    node.value = value;
    return field(host,id,label+(required?' *':''),node);
  }
  function selector(host,id,label,options,value) {
    const select = el('select');
    for (const [key,text] of options) select.add(new Option(text,key));
    select.value = value;
    return field(host,id,label,select);
  }
  function toggle(host,id,label,description,on) {
    const box = el('input');
    box.type = 'checkbox'; box.checked = on; box.id = id;
    const line = el('label','planToggle');
    line.append(group('planLabel',el('strong','',label),el('small','',description)),box);
    host.append(line);
    return box;
  }
  function warn(message='') {
    issue.hidden = !message;
    issue.textContent = message;
    if (message) issue.scrollIntoView({block:'nearest'});
  }
  function dismiss() {
    currentTool?.controller?.abort();
    currentTool = null;
    dialog.close();
    body.oninput = null;
    body.replaceChildren();
    $('toolTitle').textContent = '';
    submit.textContent = '';
    remove.onclick = null;
    warn();
  }
  function clear() {
    listRequest?.abort();
    listRequest = null;
    folderId = query = '';
    panel.replaceChildren();
    dismiss();
  }
  function busy(tool, value) {
    tool.busy = value;
    form.setAttribute('aria-busy',String(value));
    submit.textContent = value ? t('loading') : tool.label;
    for (const control of form.elements) {
      if (value) {
        if (!control.disabled) tool.disabled.push(control);
        control.disabled = true;
      }
    }
    if (!value) {
      for (const control of tool.disabled) control.disabled = false;
      tool.disabled = [];
    }
  }
  function openTool(title,label,run) {
    dismiss();
    const tool = currentTool = {label,run,disabled:[]};
    $('toolTitle').textContent = title;
    remove.hidden = true;
    submit.hidden = false;
    for (const control of form.elements) control.disabled = false;
    busy(tool,false);
    dialog.showModal();
    dialog.scrollTop = 0;
    requestAnimationFrame(()=>{
      if (currentTool === tool) body.querySelector('input:not([type=hidden]),textarea,select')?.focus({preventScroll:true});
    });
    return tool;
  }
  function confirmRemoval(tool, name, description, run) {
    remove.hidden = false;
    remove.onclick = () => {
      body.replaceChildren(el('strong','',name),el('p','',description));
      remove.hidden = true;
      tool.run = run;
      $('toolTitle').textContent = tr('Potvrdit odebrání','Confirm removal');
      submit.textContent = tool.label = t('remove');
      warn();
      $('toolCancel').focus();
    };
  }
  function failure(error) {
    return ({
      400:tr('Zkontrolujte formát a délku údajů.','Check the format and length of your entries.'),
      403:tr('K této změně nemáte oprávnění.','You cannot make this change.'),
      404:tr('Položka už není dostupná. Obnovte seznam.','This item is no longer available. Refresh the list.'),
      409:tr('Položka už existuje nebo se obsah změnil. Zkontrolujte duplicity a obnovte seznam.','The item already exists or content changed. Check for duplicates and refresh the list.'),
      413:tr('Soubor nebo výsledná složka je příliš velká.','The file or resulting folder is too large.'),
      429:t('busy')
    })[error?.code] || error?.hint || t('saveError');
  }
  async function run(tool,fn) {
    if (currentTool !== tool || tool.busy) return;
    warn();
    busy(tool,true);
    const controller = tool.controller = new AbortController();
    const timeout = setTimeout(()=>controller.abort(),30000);
    try {
      await fn(controller.signal);
    } catch (error) {
      if (tool !== currentTool) return;
      if (error.code === 401) return reset('changed');
      const row = error?.data?.row;
      const hint = ({in_use:tr('Složka obsahuje položky, podsložky nebo má přidělený přístup.','The folder contains items, subfolders or direct grants.'),
        stale:tr('Obsah se změnil. Obnovte seznam a opakujte změnu.','Content changed. Refresh the list and try again.'),
        expired:tr('Platnost náhledu vypršela. Vytvořte nový náhled.','Preview expired. Generate a new one.'),
        duplicate:tr('Tato položka už existuje. Zkontrolujte název nebo otázku.','This item already exists. Check the name or question.')
      })[error?.data?.reason] || failure(error);
      warn((Number.isInteger(row) ? tr('Řádek ','Row ')+row+' · ' : '') + hint);
    } finally {
      clearTimeout(timeout);
      if (currentTool === tool) busy(tool,false);
    }
  }
  form.onsubmit = event => {
    event.preventDefault();
    if (currentTool) run(currentTool,currentTool.run);
  };
  $('toolClose').onclick = $('toolCancel').onclick = dismiss;
  dialog.oncancel = event => {
    event.preventDefault();
    if (!currentTool?.busy) dismiss();
  };

  async function commit(endpoint,payload,signal) {
    const result = await call('studio/'+endpoint,payload,signal);
    if (signal.aborted) return;
    const target = endpoint === 'folders' ? result.id : payload.folder;
    // Counts, grants, ancestors and server revisions can all change in the same edit.
    let index;
    try {
      index = await call('studio',null,signal);
    } catch {
      if (!signal.aborted) reset('changed');
      return;
    }
    if (signal.aborted) return;
    const old = selected?.id;
    clearAccount();
    studio = index;
    selected = index.users.find(user=>user.id===old) || index.users[0];
    invisible = true;
    folderId = target;
    current = 'content';
    updatedAt = new Date();
    renderPanel();
    $('status').textContent = payload.op === 'commit' ?
      tr('Importováno','Imported')+' · '+result.added : t('modified');
  }
  function folderTool(row, parentFolder) {
    const f = row?.folder;
    const tool = openTool(f ? tr('Upravit složku','Edit folder') : tr('Nová složka','New folder'),
      f ? t('save') : tr('Vytvořit složku','Create folder'), async signal=>{
        const cleaned = name.value.normalize('NFKC').trim();
        if (!cleaned || Array.from(cleaned).length > 64 || /[\\/\p{Cc}\p{Cf}]/u.test(cleaned))
          throw {hint:tr('Použijte 1 až 64 znaků bez lomítek.','Use 1 to 64 characters without slashes.')};
        await commit('folders',{...(f ? {op:'update',id:f.id,revision:f.revision} : {op:'create'}),
          name:cleaned,parent:parent.value,kind:kind.value},signal);
      });
    const name = textField(body,'folderName',tr('Název složky','Folder name'),f?.name,0,0,true);
    const fields = group('toolPair');
    body.append(fields);
    const parents = editable().filter(item=>{
      if (!f) return true;
      for (let cursor=item; cursor; cursor=cursor.parent) if (cursor.folder.id === f.id) return false;
      return true;
    });
    const parent = selector(fields,'folderParent',tr('Nadřazená složka','Parent folder'),
      [['',tr('Bez nadřazené složky','Top level')],...parents.map(r=>[r.folder.id,r.path])],f?.parent || parentFolder?.id || '');
    const kind = selector(fields,'folderKind',tr('Typ obsahu','Content type'),
      [['fun',kindLabel('fun')],['study',kindLabel('study')]],f?.kind || parentFolder?.kind || 'fun');
    body.append(el('p','toolHint',tr('Učební karty stačí vyplnit otázkou a odpovědí. Novou podsložku uvidí i čtenáři s přístupem k nadřazené složce.',
      'Study cards need only a question and an answer. Anyone with access to the parent can also read a new subfolder.')));
    if (f) confirmRemoval(tool,row.path,tr('Odebrat lze jen prázdnou složku bez podsložek a přímých oprávnění.','Only an empty folder without subfolders or direct grants can be removed.'),
      signal=>commit('folders',{op:'remove',id:f.id,revision:f.revision},signal));
  }
  function details(host,label) {
    const section = el('details','toolDetails');
    section.append(el('summary','',label));
    host.append(section);
    return section;
  }
  form.addEventListener('invalid',event=>{
    const section = event.target.closest('details');
    if (section) section.open = true;
  },true);
  function cardTool(row, revision, original) {
    const f = row.folder, study = f.kind === 'study';
    const title = original ? (study?tr('Upravit kartu','Edit card'):tr('Upravit článek','Edit article')) :
      (study?tr('Nová učební karta','New study card'):tr('Nový článek','New article'));
    const tool = openTool(title,t('save'),async signal=>{
      const card = Object.fromEntries(Object.entries(inputs).map(([k,input])=>[k,input.value.trim()]));
      if (Object.entries(inputs).some(([k,input])=>input.required && !card[k])) throw {hint:tr('Doplňte povinná pole.','Complete all required fields.')};
      const items = tags.value.split(/[,\n]/).map(s=>s.trim()).filter(Boolean);
      if (items.length>12 || items.some(s=>s.length>48) || new Set(items.map(s=>s.toLowerCase())).size!==items.length)
        throw {hint:tr('Zadejte nejvýše 12 různých štítků o délce do 48 znaků.','Enter up to 12 distinct tags with at most 48 characters each.')};
      card.tags = items;
      if (original?.learning) card.learning = original.learning;
      card.sources = [];
      for (const pair of sourceList.children) {
        const [name,url] = Array.from(pair.querySelectorAll('input'),input=>input.value.trim());
        if (!name && !url) continue;
        if (!name || !/^https:\/\//i.test(url))
          throw {hint:tr('Ke každému zdroji doplňte název a odkaz HTTPS.','Provide a title and an HTTPS URL for every source.')};
        card.sources.push({title:name,url});
      }
      await commit('cards',{...(original ? {op:'update',id:original.id} : {op:'create'}),folder:f.id,revision,card},signal);
    });
    body.append(group('eyebrow',icon('folder'),el('span','',row.path)));
    const inputs = {};
    const add = (host,key,label,max,rows=0,required=!study)=>{
      inputs[key] = textField(host,'card-'+key,label,original?.[key],max,rows,required);
    };
    const quiz = ()=>{
      add(body,'question',tr('Otázka','Question'),600,2,true);
      add(body,'answer',tr('Odpověď','Answer'),2000,4,true);
    };
    if (study) quiz();
    const host = study ? details(body,tr('Název, téma a doplňující text','Title, topic and extra context')) : body;
    add(host,'title',tr('Název','Title'),200);
    add(host,'topic',tr('Téma','Topic'),64);
    add(host,'summary',tr('Krátký úvod','Summary'),800,2);
    add(host,'body',study?tr('Zadání bez odpovědi','Prompt without the answer'):tr('Text článku','Article text'),12000,study?3:6);
    if (!study) quiz();
    const tags = textField(body,'cardTags',tr('Štítky oddělené čárkou','Comma-separated tags'),(original?.tags || []).join(', '));
    const sources = details(body,tr('Zdroje','Sources')+' · '+(original?.sources?.length || 0));
    const sourceList = el('div','sourceList');
    const addSource = command(tr('Přidat zdroj','Add source'),'add',()=>appendSource({}));
    let serial = 0;
    function appendSource(source) {
      const pair = group('toolPair sourcePair');
      serial++;
      textField(pair,'sourceName'+serial,tr('Popis','Title'),source.title,300);
      textField(pair,'sourceURL'+serial,tr('Odkaz HTTPS','HTTPS URL'),source.url,2048).type = 'url';
      const del = command(t('remove'),'x',()=>{pair.remove();addSource.disabled = false;});
      pair.append(del);
      sourceList.append(pair);
      addSource.disabled = sourceList.children.length>=5;
    }
    sources.append(sourceList,addSource);
    for (const source of original?.sources || []) appendSource(source);
    if (original) confirmRemoval(tool,study?original.question:original.title,
      tr('Tato položka přestane být dostupná všem čtenářům.','This item will no longer be available to any readers.'),
      signal=>commit('cards',{op:'remove',folder:f.id,id:original.id,revision},signal));
  }

  function promptBuilder(entry,paste) {
    const helper = details(entry,tr('Připravit zadání pro ChatGPT','Prepare a prompt for ChatGPT'));
    helper.id = 'promptBuilder';
    helper.append(el('p','toolHint',tr('Zadání vznikne tady v prohlížeči. Studio samo nic neposílá do ChatGPT.',
      'The prompt is created in this browser. Studio sends nothing to ChatGPT.')));
    const topic = textField(helper,'promptTopic',tr('Téma karet','Topic'),'',160);
    topic.placeholder = tr('Např. měření příkonu','For example, measuring power consumption');
    const pair = group('toolPair');
    helper.append(pair);
    const level = selector(pair,'promptLevel',tr('Úroveň','Level'),
      [['1',tr('Začátečník','Beginner')],['2',tr('Středně pokročilý','Intermediate')],['3',tr('Pokročilý','Advanced')]],'2');
    const count = textField(pair,'promptCount',tr('Počet karet (1–100)','Card count (1–100)'),'10',3);
    count.inputMode = 'numeric';
    const result = el('div','promptResult');
    result.hidden = true;
    const output = textField(result,'promptText',tr('Zadání ke zkopírování','Prompt to copy'),'',0,7);
    output.readOnly = true;
    const status = el('p','toolHint');
    status.setAttribute('role','status');
    const copy = command(tr('Zkopírovat zadání','Copy prompt'),'copy',async()=>{
      try {
        await navigator.clipboard.writeText(output.value);
        status.textContent = tr('Zadání je ve schránce.','Prompt copied.');
      } catch {
        output.focus();
        output.select();
        status.textContent = tr('Text je označený. Použijte Kopírovat nebo Ctrl+C.','The text is selected. Use Copy or Ctrl+C.');
      }
    });
    copy.id = 'copyPrompt';
    const target = command(tr('Přejít k vložení JSON','Go to JSON input'),'arrow',()=>{$('importFormat').value='json';paste.focus();paste.scrollIntoView({block:'center'});});
    result.append(el('p','toolHint',tr('Zkopírujte zadání do ChatGPT. Výstup ve formátu JSON vložte zpět do pole níže, zkontrolujte zdroje a otevřete náhled.',
      'Copy the prompt into ChatGPT. Paste its JSON output into the field below, verify the sources, then preview the import.')),
      group('toolButtons',copy,target),status);
    const prepare = command(tr('Vytvořit zadání','Generate prompt'),'edit',()=>{
      const title = topic.value.trim(), n = Number(count.value);
      if (!title || !Number.isInteger(n) || n<1 || n>100) {
        warn(tr('Vyplňte téma a počet od 1 do 100.','Enter a topic and a count from 1 to 100.'));
        (!title ? topic : count).focus();
        return;
      }
      warn();
      const depth = level.selectedOptions[0].textContent;
      const shape = {version:1, articles:[{
        topic:tr('Krátké téma','Short topic'),title:tr('Krátký název bez řešení','Short title without the solution'),
        question:tr('Samostatná otázka?','Self-contained question?'),answer:tr('Odpověď s vysvětlením.','Answer with an explanation.'),
        tags:[tr('pojem','concept')], sources:[{title:tr('Název pramene a konkrétní oddíl','Source title and specific section'),url:'https://example.org/'}]
      }]};
      output.value = tr(
        `Vytvoř česky ${n} původních studijních karet pro úroveň „${depth}“. Tématem je ${JSON.stringify(title)}.
Na každé kartě ověř v důvěryhodném primárním prameni jednu konkrétní znalost nebo dovednost. Pramen skutečně otevři. Uveď přímý veřejný odkaz HTTPS a název se sekcí, která tvrzení dokládá. Necituj dlouhé pasáže. Nevymýšlej odkazy ani údaje. Pokud nelze ověřit vše, vrať jen ověřené karty.
Otázky se nesmějí opakovat. Střídej praktické scénáře, vysvětlení a krátké úlohy. Řešení neprozrazuj v názvu ani otázce. V odpovědi stručně zdůvodni řešení a důležité předpoklady. U výpočtů ověř jednotky i výsledek.
Vrať pouze platný JSON bez Markdownu. Zachovej přesný tvar ukázky, všechny ukázkové hodnoty včetně URL nahraď vlastními. Nepřidávej ID ani jiná pole. Limity ve znacích jsou topic 64, title 200, question 600, answer 2000, nejvýše 12 různých štítků po 48 znacích a 1 až 5 zdrojů s názvem do 300 znaků a URL do 2048 znaků.`,
        `Create ${n} original study cards in English for the “${depth}” level on the topic ${JSON.stringify(title)}.
For each card, open an authoritative primary source and verify one concrete skill or fact. Include a direct public HTTPS link and the supporting section in the source title. Do not copy long passages or invent links or facts. Return only cards you could verify.
Use distinct self-contained questions. Vary practical scenarios, explanations and short exercises. Keep the answer out of the title and question. Explain the solution and its assumptions briefly. Check all calculations and units.
Return valid JSON only, without Markdown. Keep the exact structure of this example, replace all sample values including the URL and do not add IDs or other fields. Character limits are topic 64, title 200, question 600, answer 2000, up to 12 distinct tags with 48 characters each and 1 to 5 sources with a title up to 300 and a URL up to 2048 characters.`
      )+'\n'+JSON.stringify(shape);
      status.textContent = '';
      result.hidden = false;
      output.focus({preventScroll:true});
      output.setSelectionRange(0,0);
      output.scrollTop = 0;
      result.scrollIntoView({block:'center'});
    });
    prepare.id = 'makePrompt';
    for (const control of [topic,level,count]) control.oninput = ()=>{result.hidden=true;output.value='';};
    helper.append(prepare,result);
  }

  function importTool(row) {
    const f = row.folder, study = f.kind==='study';
    const previewLabel = tr('Zkontrolovat náhled','Preview import');
    const tool = openTool(tr('Import karet','Import cards'),previewLabel,async signal=>{
      let text = paste.value;
      if (file.files.length) {
        const input = file.files[0];
        if (input.size>maxBytes) throw {code:413};
        try {text = new TextDecoder('utf-8',{fatal:true}).decode(await input.arrayBuffer());}
        catch {throw {hint:tr('Uložte soubor v kódování UTF-8.','Save the file as UTF-8.')};}
      }
      if (!text.trim()) throw {hint:tr('Vyberte soubor nebo vložte text.','Choose a file or paste text.')};
      if (new TextEncoder().encode(text).length>maxBytes) throw {code:413};
      if (signal.aborted) return;
      const result = await call('studio/import',{op:'preview',folder:f.id,format:format.value,text},signal);
      if (signal.aborted) return;
      if (result.folder!==f.id || !Array.isArray(result.items) || result.count && !result.preview) throw {};
      entry.hidden = true;
      preview.replaceChildren();
      preview.hidden = false;
      const back = command(tr('Změnit vstup','Edit input'),'',()=>{
        entry.hidden = false;
        preview.hidden = true;
        preview.replaceChildren();
        tool.label = submit.textContent = previewLabel;
        tool.run = initial;
        submit.hidden = false;
        warn();
      });
      preview.append(group('importSummary',el('strong','',tr('Nové položky','New items')+' · '+result.count),
        el('span','',tr('Přeskočené shody','Duplicates skipped')+' · '+result.duplicates)),back);
      preview.append(el('p','toolHint',result.count ?
        tr('Zkontrolujte otázky a odpovědi. Náhled ukazuje nejvýše prvních 12 nových položek. Potvrzením přidáte všechny nové položky.',
           'Check the questions and answers. The preview shows up to 12 new items. Confirm to add all new items.') :
        tr('Není co přidat. Složka se nezměnila.','Nothing to add. The folder has not changed.')));
      for (const item of result.items) {
        const sample = el('article','importSample');
        if (!study) sample.append(el('h3','',item.title),el('p','',item.summary));
        sample.append(el('strong','',item.question),el('p','',item.answer));
        preview.append(sample);
      }
      const {revision,preview:key,count} = result;
      tool.label = tr('Potvrdit import','Confirm import')+' · '+count;
      submit.hidden = !count;
      tool.run = signal=>count && commit('import',{op:'commit',folder:f.id,revision,preview:key},signal);
      dialog.scrollTop = 0;
    });
    const initial = tool.run;
    const entry = el('div'), preview = el('div');
    body.append(group('eyebrow',icon('folder'),el('span','',row.path)),entry,preview);
    const formats = study ? [['auto',tr('Rozpoznat automaticky','Detect automatically')],['csv','CSV'],['tsv','TSV'],['json','JSON']] : [['json','JSON']];
    const format = selector(entry,'importFormat',tr('Formát','Format'),formats,formats[0][0]);
    entry.append(el('p','toolHint',study ?
      tr('Z NotebookLM exportujte dva sloupce s otázkou a odpovědí. Podporujeme CSV a TSV s hlavičkou i bez ní. Můžete vložit také JSON ve formátu aplikace.',
         'Export two columns from NotebookLM with a question and answer. CSV and TSV work with or without headers. You can also paste the app’s JSON format.') :
      tr('Sem patří JSON s celými články. Pro CSV nebo TSV z NotebookLM vyberte složku s učebními kartami.',
         'Use the app’s JSON article format here. For NotebookLM CSV or TSV, choose a study folder.')));
    const file = field(entry,'importFile',tr('Soubor UTF-8 do 2 MiB','UTF-8 file up to 2 MiB'),el('input'));
    file.type = 'file';
    file.accept = study ? '.csv,.tsv,.json,.txt' : '.json';
    const paste = textField(entry,'importText',tr('Nebo vložte text','Or paste text'),'',0,5);
    if (study) {
      promptBuilder(entry,paste);
      entry.prepend($('promptBuilder'));
    }
    paste.placeholder = study ? tr('Otázka,Odpověď\nKolik stupňů má přímý úhel?,180°','Question,Answer\nHow many degrees in a straight angle?,180°') : '{"version":1,"articles":[…]}';
    file.onchange = () => {if (file.files.length) paste.value = '';};
    paste.oninput = () => {if (paste.value) file.value = '';};
    entry.append(el('p','toolHint',tr('Do jedné složky se vejde nejvýše 1 000 položek. Náhled nic neuloží.',
                                     'A folder can hold up to 1,000 items. Previewing saves nothing.')));
  }
  function renameSource(row) {
    const f = row.folder;
    const fallback = sourceName(f.id);
    openTool(tr('Přejmenovat složku','Rename folder'), t('save'), async signal=>{
      const cleaned = name.value.normalize('NFKC').trim();
      if (Array.from(cleaned).length > 64 || /[\\/\p{Cc}\p{Cf}]/u.test(cleaned))
        throw {hint:tr('Použijte nejvýše 64 znaků bez lomítek.','Use up to 64 characters without slashes.')};
      await commit('folders',{op:'rename', id:f.id, revision:f.revision, name:cleaned===fallback?'':cleaned},signal);
    });
    const name = textField(body,'folderName',tr('Název pro všechny čtenáře','Name for all readers'),f.alias || fallback);
    name.placeholder = fallback;
    name.autocomplete = 'off';
    const resetName = command(tr('Obnovit výchozí název','Restore default name'), 'refresh',()=>{
      name.value = '';
      name.focus();
    });
    resetName.id = 'resetSourceName';
    body.append(el('p','toolHint',tr('Změní se pouze zobrazený název. Soubor, přístup i historie zůstanou stejné.',
      'Only the display name changes. The file, permissions and history stay the same.')),resetName);
  }
  function accessPanel(row, expanded) {
    const readers = studio.users.map(user=>{
      let inherited = row;
      while (inherited && !user.folders.includes(inherited.folder.id)) inherited = inherited.parent;
      return {user, inherited};
    });
    const count = readers.filter(r=>r.inherited).length;
    const title = t('membership')+' · '+count+' / '+readers.length;
    const area = el('details','folderAccess');
    area.open = expanded;
    const summary = el('summary');
    summary.append(icon('users'),el('span','',title),icon('chevron'));
    area.append(summary);
    if (!readers.length) area.append(button('addUser',()=>editUser(null,row.folder.id)));
    for (const {user,inherited} of readers) {
      const status = !inherited ? t('noAccess') : inherited===row ?
        tr('Přímý přístup','Direct access') : tr('Přes složku ','Via ')+inherited.name;
      const edit = command(t('editAccess'),'edit',()=>editUser(user,row.folder.id),'readerAccess');
      edit.replaceChildren(group('stackTitle',el('strong','',user.name),el('small',inherited?'':'quiet',status)),icon('edit'));
      edit.title = t('editAccess')+' · '+user.name;
      area.append(edit);
    }
    return area;
  }
  function openFolder(id) {
    if (!studio) return;
    folderId = id;
    query = '';
    select('content',true);
    if (matchMedia('(max-width:680px)').matches) panel.querySelector('.folderContent')?.scrollIntoView({block:'start'});
  }
  function show() {
    listRequest?.abort();
    listRequest = null;
    const rows = folderTree(studio.folders);
    const isSample = row=>['starter','starter-rf','starter-world'].includes(row.folder.id);
    const groups = [
      [tr('Vlastní složky','Your folders'),rows.filter(r=>r.folder.editable)],
      [tr('Sdílené zdroje','Shared sources'),rows.filter(r=>!r.folder.editable && !isSample(r))],
      [tr('Ukázky','Samples'),rows.filter(isSample)]
    ];
    const active = rows.find(row=>row.folder.id===folderId) || groups.find(g=>g[1].length)?.[1][0];
    const left = box('collections');
    left.classList.add('folderBrowser');
    const create = command(t('newFolder'),'add',()=>folderTool(null),'primary');
    create.id = 'newFolder';
    const filter = el('input');
    filter.id = 'folderSearch';
    filter.type = 'search';
    filter.value = query;
    filter.autocomplete = 'off';
    filter.placeholder = tr('Hledat složku','Find a folder');
    filter.setAttribute('aria-label',filter.placeholder);
    const results = el('div','folderResults');
    left.append(create,group('find',icon('search'),filter),results);
    const normalize = value=>value.normalize('NFD').replace(/\p{M}/gu,'').toLowerCase().trim();
    function draw() {
      results.replaceChildren();
      const needle = normalize(query);
      for (const [title,groupRows] of groups) {
        const matches = new Set();
        for (const row of groupRows) {
          if (!normalize(row.path+' '+row.folder.id).includes(needle)) continue;
          for (let p = row; p; p = p.parent) matches.add(p);
        }
        if (!matches.size) continue;
        results.append(el('h3','groupLabel',title));
        treeList(results,groupRows.filter(row=>matches.has(row)),row=>{
          const pick = command(row.name,row.folder.kind==='study'?'target':'folder',()=>{
            if (row!==active) {
              folderId = row.folder.id;
              show();
            }
            const detail = panel.querySelector('.folderContent');
            if (matchMedia('(max-width:680px)').matches) detail.scrollIntoView({block:'start'});
            detail.querySelector('h2')?.focus({preventScroll:true});
          },'folderPick');
          pick.dataset.folderId = row.folder.id;
          pick.append(el('small',row.folder.issue?'warn':'',row.folder.issue?'!':row.folder.count));
          pick.setAttribute('aria-pressed',String(row===active));
          pick.title = row.path;
          return pick;
        });
      }
      if (!results.childElementCount) results.append(el('p','toolHint',query ?
        tr('Žádná složka neodpovídá.','No folders match.') : t('noFolders')));
      const selectedButton = results.querySelector('[aria-pressed=true]');
      if (selectedButton && !query) {
        const y = selectedButton.getBoundingClientRect().top - results.getBoundingClientRect().top;
        if (y + selectedButton.offsetHeight > results.clientHeight) results.scrollTop = y - results.clientHeight / 2;
      }
    }
    filter.oninput = ()=>{query = filter.value; draw();};
    const main = el('section','card folderContent');
    panel.replaceChildren(group('authorGrid',left,main));
    draw();
    if (!active) {
      main.append(group('emptyUsers',icon('folder'),el('h2','',tr('Vytvořte první složku','Create your first folder')),
        el('p','',tr('Pro vlastní texty zvolte Články. Pro otázky a odpovědi z NotebookLM zvolte Učební karty.',
          'Choose Articles for your own writing or Study cards for NotebookLM questions and answers.'))));
      return;
    }
    const f = active.folder;
    folderId = f.id;
    const study = f.kind === 'study';
    const edit = f.editable ? command(tr('Upravit složku','Edit folder'),'edit',()=>folderTool(active)) :
      command(tr('Přejmenovat','Rename'),'edit',()=>renameSource(active));
    edit.id = f.editable ? 'editFolder' : 'renameSource';
    const heading = el('h2','',active.path);
    heading.tabIndex = -1;
    const label = f.editable ? kindLabel(f.kind) : isSample(active) ? tr('Ukázky','Samples') : tr('Sdílený zdroj','Shared source');
    main.append(group('authorTitle',group('stackTitle',group('eyebrow',icon(study?'target':'book'),
      el('span','',label+' · '+folderStatus(f))),heading),edit));
    if (!f.editable) {
      const info = group('sourceInfo',icon('lock'),el('p','',tr('Obsah je jen pro čtení. Zde můžete změnit název i přístup čtenářů.',
        'Content is read-only. You can rename the folder and manage reader access here.')));
      info.append(el('code','',f.id));
      main.append(info);
      for (const child of rows.filter(r=>r.parent===active)) main.append(folderShortcut(child.folder.id,'directory',child.name));
      main.append(accessPanel(active,true));
      return;
    }
    const actions = group('toolButtons');
    const list = el('div','authorList');
    const sub = command(tr('Podsložka','Subfolder'),'add',()=>folderTool(null,f));
    sub.id = 'newSubfolder';
    actions.append(sub);
    main.append(actions,accessPanel(active,false),list);
    const controller = listRequest = new AbortController();
    const timeout = setTimeout(()=>controller.abort(),25000);
    list.append(el('p','',t('loading')));
    call('studio/cards',{op:'list',folder:f.id},controller.signal).then(result=>{
      if (listRequest !== controller || !studio) return;
      if (result.folder!==f.id || !Array.isArray(result.cards)) throw {};
      const add = command(study?tr('Nová karta','New card'):tr('Nový článek','New article'),'add',
        ()=>cardTool(active,result.revision,null),'primary');
      add.id = 'newCard';
      const load = command(tr('Importovat','Import'),'library',()=>importTool(active));
      load.id = 'importCards';
      actions.prepend(add,load);
      list.replaceChildren();
      if (!result.cards.length) {
        list.append(el('p','toolHint',study ?
          tr('Začněte otázkou a odpovědí nebo importujte CSV či TSV z NotebookLM.',
             'Start with a question and answer or import NotebookLM CSV or TSV.') :
          tr('Přidejte článek s otázkou pro čtenáře.','Add an article with a question for the reader.')));
        return;
      }
      const search = el('input');
      search.type = 'search';
      search.placeholder = tr('Hledat ve složce','Search this folder');
      search.setAttribute('aria-label',search.placeholder);
      const cards = el('div');
      list.append(group('find',icon('search'),search),cards);
      const draw = ()=>{
        cards.replaceChildren();
        const q = search.value.toLocaleLowerCase().trim();
        for (const card of result.cards) {
          const label = study ? card.question : card.title;
          const subtitle = study ? card.topic : card.summary;
          if (q && ![label,subtitle,card.topic,card.question].join(' ').toLocaleLowerCase().includes(q)) continue;
          const button = command('','',()=>cardTool(active,result.revision,card),'authorEntry');
          button.replaceChildren(group('stackTitle',el('strong','',label),el('small','',subtitle)),icon('edit'));
          cards.append(button);
        }
        if (!cards.childElementCount) cards.append(el('p','',tr('Žádná položka neodpovídá.','No items match.')));
      };
      search.oninput = draw;
      draw();
    }).catch(error=>{
      if (listRequest !== controller) return;
      if (error.code === 401) return reset('changed');
      list.replaceChildren(el('p','notice',failure(error)),button('retry',show));
    }).finally(()=>{clearTimeout(timeout);if (listRequest === controller) listRequest=null;});
  }
  function plan() {
    if (!selected || !studio) return;
    const user = selected;
    const tool = openTool(t('plan'),t('save'),()=>{});
    let tab = 'selection';
    const stamp = (value,zone)=>{
      if (!value) return '—';
      return new Date(value).toLocaleString(lang?'en-GB':'cs-CZ',{timeZone:zone,dateStyle:'medium',timeStyle:'short'});
    };
    async function apply(extra,signal) {
      const result = await call('studio/plan',{account:user.id,...extra},signal);
      if (currentTool !== tool || selected !== user || signal.aborted) return;
      if (extra?.settings?.mix && result.mix?.active!==extra.settings.mix.active) throw {code:409};
      draw(result,extra);
      if (extra) {
        $('status').textContent = t('modified');
        if (report && !request) loadReport(false);
      }
    }
    function draw(data,extra) {
      const {settings,folders,order,timezone,mix,progress} = data;
      if (!settings || !Array.isArray(folders) || !Array.isArray(order)) throw {};
      const rows = folderTree(folders);
      const profiles = mix?.profiles || [{id:'default',name:'',weighted:false,weights:{},pins:[]}];
      let active = profiles.find(p=>p.id === (mix?.active || 'default'));
      if (!active || !profiles.some(p=>p.id==='default')) throw {};
      // These five fields belong to the profile. The refresh time and topic pauses are shared.
      function options(p) {
        const {learning,interval,limit,keepFavorites,roles} = p;
        return {learning,interval,limit,keepFavorites,roles};
      }
      Object.assign(active,options(settings));
      let timeValue = settings.time;
      const describe = p=>p.id==='default' ? tr('Výchozí','Default') : p.name;
      const intro = group('planWho',icon('account'),el('strong','',user.name),
        el('span','',tr('Ve feedu','In feed')+' · '+order.length));
      const change = el('p','toolHint',tr('Změny se uloží tomuto čtenáři i v neviditelném režimu.',
        'Studio changes apply to this reader even in invisible mode.'));
      change.hidden = !invisible;
      const notice = el('p','planNotice');
      notice.setAttribute('role','status');
      notice.textContent = extra?.rebuild ? tr('Feed byl přepočítán.','Feed refreshed.') :
        extra ? t('modified') : '';
      const rebuild = command(tr('Přepočítat nyní','Refresh now'),'refresh',()=>run(tool,s=>apply({rebuild:true},s)));
      rebuild.id = 'planRebuild';
      const profileBar = group('planProfiles'), nameForm = group('planNames');
      const tabs = group('switch planTabs');
      tabs.setAttribute('role','group');
      tabs.setAttribute('aria-label',t('plan'));
      const panes = {selection:group('planSelect'),folders:group('planGroups'),snoozed:group('planSnoozed')};
      const {selection,folders:groups,snoozed} = panes;
      const page = group('planPage',tabs,...Object.values(panes));
      const paused = ()=>Object.entries(mix?.snoozed || {}).filter(([,until])=>until>Date.now()).sort((a,b)=>a[1]-b[1]);
      const titles = {selection:tr('Výběr','Feed'),folders:t('content'),snoozed:tr('Odloženo','Paused')};
      const nav = {};
      for (const [key,label] of Object.entries(titles)) {
        if (key==='snoozed' && !mix) continue;
        const btn = command(label,'',()=>{if (form.reportValidity()) showTab(key);},'');
        btn.id = 'planTab'+key[0].toUpperCase()+key.slice(1);
        btn.setAttribute('aria-controls',panes[key].id='planPane'+key);
        tabs.append(nav[key]=btn);
      }
      body.replaceChildren(intro,change,notice,profileBar,nameForm,page);
      submit.hidden = false;
      function showTab(key) {
        tab = key;
        for (const [name,pane] of Object.entries(panes)) {
          pane.hidden = name!==key;
          nav[name]?.setAttribute('aria-pressed',String(name===key));
        }
        dialog.scrollTop = 0;
      }
      function modified() {
        rebuild.disabled = true;
        notice.textContent = tr('Změny zatím nejsou uložené.','Changes have not been saved yet.');
      }
      function profileActions() {
        profileBar.replaceChildren();
        nameForm.replaceChildren();
        submit.disabled = false;
        if (!mix) {
          profileBar.append(el('p','toolHint',tr('Pro profily, váhy a připínání aktualizujte doplněk na verzi 1.11 nebo novější.',
            'Update the add-on to 1.11 or later to use profiles, weights and pins.')));
          return;
        }
        const profile = selector(profileBar,'planProfile',tr('Profil','Profile'),profiles.map(p=>[p.id,describe(p)]),active.id);
        profile.onchange = ()=>{
          if (!form.reportValidity()) {profile.value = active.id;return;}
          selectProfile(profiles.find(p=>p.id===profile.value));
        };
        const clone = command(tr('Nový','New'),'add',()=>editName('copy'));
        clone.id = 'planCopy';
        clone.title = tr('Vytvořit nový profil','Create profile');
        clone.disabled = profiles.length>=12;
        profileBar.append(clone);
        if (active.id!=='default') {
          const rename = command(tr('Upravit','Edit'),'edit',()=>editName('edit'));
          rename.id = 'planRename';
          rename.title = tr('Upravit profil','Edit profile');
          profileBar.append(rename);
        }
      }
      function selectProfile(p) {
        active = p;
        mix.active = p.id;
        warn();
        modified();
        profileActions();
        profileFields();
        showTab(tab);
      }
      function editName(op) {
        if (!form.reportValidity()) return;
        nameForm.replaceChildren();
        page.hidden = profileBar.hidden = true;
        submit.disabled = true;
        const done = ()=>{
          page.hidden = profileBar.hidden = false;
          nameForm.replaceChildren();
          submit.disabled = false;
          warn();
        };
        const cancel = command(t('cancel'),'',()=>{done();$('planProfile').focus();});
        const actions = group('toolButtons');
        if (op==='remove') {
          nameForm.append(el('strong','',tr('Odebrat profil „','Remove profile “')+describe(active)+tr('“?','”?')));
          const drop = command(t('remove'),'trash',()=>{
            profiles.splice(profiles.indexOf(active),1);
            done();
            selectProfile(profiles.find(p=>p.id==='default'));
          },'soft planDelete');
          drop.id='planConfirmDrop';
          actions.append(cancel,drop);
        } else {
          const copy = op==='copy';
          const field = textField(nameForm,'planName',copy ? tr('Nový profil podle aktuálního výběru','New profile based on the current selection') :
            tr('Název profilu','Profile name'),copy ? '' : active.name);
          const confirm = command(copy ? tr('Vytvořit','Create') : tr('Použít','Apply'),'',
            ()=>{
              const name = field.value.normalize('NFKC').trim();
              if (!name || name.length>40 || /[\p{Cc}\p{Cf}\p{Zl}\p{Zp}]/u.test(name)) {
                warn(tr('Zadejte název o délce 1 až 40 znaků.','Choose a name of 1 to 40 characters.'));return;
              }
              const canonical = value=>value.normalize('NFKC').trim().replace(/\s+/gu,' ').toLowerCase();
              if (['default','výchozí'].includes(canonical(name)) ||
                  profiles.some(p=>(copy || p!==active) && canonical(describe(p))===canonical(name))) {
                warn(tr('Profil s tímto názvem už existuje.','This profile name is already in use.'));return;
              }
              done();
              if (copy) {
                let index = 1;
                while (profiles.some(p=>p.id==='profile-'+index)) index++;
                const profile = {...active,id:'profile-'+index,name,roles:{...active.roles},weights:{...active.weights},pins:[...active.pins]};
                profiles.push(profile);
                selectProfile(profile);
              } else {active.name=name;selectProfile(active);}
            },'primary');
          confirm.id = 'planApplyName';
          if (!copy) {
            const drop=command(t('remove'),'trash',()=>editName('remove'),'soft planDelete');
            drop.id='planDrop';
            actions.append(drop);
          }
          actions.append(cancel,confirm);
          field.onkeydown=e=>{
            if (e.key==='Enter'&&!e.isComposing) {e.preventDefault();confirm.click();}
          };
          field.focus();
        }
        nameForm.append(actions);
        if (op==='remove') cancel.focus();
      }
      function profileFields() {
        const p = active;
        selection.replaceChildren();
        groups.replaceChildren();
        function number(host,id,label,value,min,max) {
          const input = textField(host,id,label,value);
          input.type = 'number';
          input.min = min;
          input.max = max;
          input.required = true;
          return input;
        }
        const controls = group('toolPair planModeLine');
        selection.append(controls);
        const mode = mix && selector(controls,'planMode',tr('Řazení karet','Card order'),
          [['interval',tr('Podle intervalu','By interval')],['weighted',tr('Podle vah složek','By folder weight')]],p.weighted?'weighted':'interval');
        const interval = number(controls,'planInterval',tr('Článků před učební kartou','Articles before each study card'),p.interval,1,50);
        const explanation = el('p','toolHint');
        selection.append(explanation);
        const learning = toggle(selection,'planLearning',tr('Zařazovat učební karty','Include study cards'),
          tr('Při vypnutí zůstanou v knihovně.','If turned off, they remain in the library.'),p.learning);
        const limits = group('toolPair planModeLine');
        selection.append(limits);
        const limit = number(limits,'planLimit',tr('Limit zobrazení jedné karty','Maximum views per card'),p.limit,0,100);
        const time = textField(limits,'planTime',tr('Denní přepočet','Daily refresh')+' · '+timezone,timeValue);
        time.type = 'time';
        time.required = true;
        selection.append(el('p','toolHint',tr('Nula znamená neomezeně. Čas přepočtu je společný pro všechny profily.',
          'Zero means unlimited. All profiles share the refresh time.')));
        const keep = toggle(selection,'planFavorites',tr('Výjimka pro srdíčka','Exempt favorites'),
          tr('Na karty označené srdíčkem se limit nevztahuje.','Favorites can appear beyond the view limit.'),p.keepFavorites);
        const dates = group('planDates',pair(tr('Poslední přepočet','Last refresh'),stamp(data.updatedAt,timezone)),
          pair(tr('Příští přepočet','Next refresh'),stamp(data.nextAt,timezone)));
        selection.append(group('planSchedule',dates,rebuild));
        const summary = el('p','toolHint');
        const empty = el('p','notice',tr('Žádná složka teď nepřispívá do feedu. Zkontrolujte výběr, váhy a učení.',
          'No folders contribute to the feed. Check the selection, weights and study setting.'));
        empty.setAttribute('role','status');
        const help = el('details','planHelp');
        help.append(el('summary','',tr('Jak funguje výběr a pokrok','How selection and progress work')),summary);
        if (mix) help.append(el('p','toolHint',tr('Připněte si až osm složek do čtečky. Pořadí odpovídá pořadí připnutí. Připnout lze i vynechanou složku.',
          'Pin up to eight folders in the reader, in the order you want. You can also pin excluded folders.')));
        if (progress) help.append(el('p','toolHint',tr('Otevřené karty se počítají od začátku měření. U odpovědí se počítá poslední pokus na každé kartě za 90 dní.',
          'Opens are counted since tracking began. Answers use the last attempt per card in the past 90 days.')));
        groups.append(help,empty);
        const entries = [];
        const roleOptions = [['fun',tr('Běžné čtení','Reading')],['study',tr('Učení','Study')],['off',tr('Vynechat','Exclude')]];
        const percent = new Intl.NumberFormat(lang?'en-GB':'cs-CZ',{style:'percent',maximumFractionDigits:1});
        for (const [i,row] of rows.entries()) {
          const f = row.folder, id = f.id;
          const item = group('planRow');
          const title = el('h3','',row.path);
          const line = group('planRowTop',title);
          item.append(line);
          const stats = progress?.[id];
          if (stats) {
            const seen = tr('Otevřeno ','Opened ')+stats.opened+' / '+stats.total;
            const score = tr('Uhádl ','Correct ')+stats.correct+tr(' · Neuhádl ',' · Incorrect ')+stats.wrong;
            item.append(group('planCounts',el('small','',seen),progressBar(stats.opened,stats.total,row.path+' · '+seen),el('small','',score)));
          }
          const inputs = group('planInputs');
          const role = selector(inputs,'planRole'+i,tr('Zařazení','Role'),roleOptions,p.roles[id] ?? f.kind);
          role.setAttribute('aria-label',tr('Zařazení','Role')+' · '+row.path);
          const weight = number(inputs,'planWeight'+i,tr('Váha','Weight'),p.weights[id] ?? 10,0,100);
          weight.setAttribute('aria-label',tr('Váha','Weight')+' · '+row.path);
          const share = el('output','planShare');
          share.setAttribute('for',weight.id);
          share.setAttribute('aria-label',tr('Podíl ve výběru','Share of feed')+' · '+row.path);
          inputs.append(share);
          const pin = command('','pin',()=>{
            const at = p.pins.indexOf(id);
            if (at>=0) p.pins.splice(at,1);
            else if (p.pins.length<8) p.pins.push(id);
            else return;
            modified();
            refresh();
          },'planPin');
          if (mix) line.append(pin);
          entries.push({id,role,weight,share,pin,name:row.path,stats});
          item.append(inputs);
          groups.append(item);
        }
        if (!rows.length) groups.append(el('p','',t('noAccessHelp')));
        function refresh() {
          p.weighted = mode?.value==='weighted';
          p.learning = learning.checked;
          if (interval.validity.valid) p.interval = interval.valueAsNumber;
          if (limit.validity.valid) p.limit = limit.valueAsNumber;
          if (time.value) timeValue=time.value;
          p.keepFavorites = keep.checked;
          keep.disabled = p.limit===0;
          interval.disabled = !p.learning || p.weighted;
          interval.parentElement.hidden = p.weighted;
          if (interval.disabled) interval.value=p.interval;
          const weighted = p.weighted;
          explanation.textContent = weighted ?
            tr('V záložce Složky nastavte poměr článků a učebních karet. Nulová váha složku ve feedu vynechá.',
              'Adjust the mix of articles and study cards under Folders. A weight of zero excludes the folder from the feed.') :
            tr('Při zapnutém učení se po 1 až 50 článcích objeví jedna učební karta.',
              'With study enabled, one study card follows every 1 to 50 articles.');
          summary.textContent = weighted ? tr('Váhy od 0 do 100 určují poměr dostupných karet. Po vyčerpání složky pokračují ostatní.',
            'Weights from 0 to 100 set the proportions. Other folders continue when one runs out.') :
            tr('Ve výběru podle intervalu se učení řídí počtem článků. Vynechané složky zůstávají v knihovně.',
              'In interval mode the number of articles determines study frequency. Excluded folders stay in the library.');
          let total=0;
          for (const e of entries) {
            const {id,role,weight,pin,share,name,stats}=e;
            const index = p.pins.indexOf(id);
            pin.setAttribute('aria-pressed',String(index>=0));
            pin.disabled = index<0 && p.pins.length>=8;
            const label = index<0 ? tr('Připnout','Pin') : tr('Připnuto','Pinned')+' · '+(index+1);
            pin.lastChild.textContent = label;
            pin.setAttribute('aria-label',label+' · '+name);
            const enabled = role.value==='fun' || role.value==='study' && p.learning;
            weight.parentElement.hidden = share.hidden = !weighted;
            weight.disabled = !enabled || !weighted;
            if (weight.disabled) weight.value = p.weights[id] ?? 10;
            e.amount = enabled && stats?.total!==0 ? (weighted ? weight.validity.valid ? weight.valueAsNumber : 0 : 1) : 0;
            total += e.amount;
          }
          for (const e of entries) e.share.textContent=percent.format(total ? e.amount/total : 0);
          empty.hidden = total>0 || !rows.length;
          if (!total && rows.length) explanation.textContent=empty.textContent;
        }
        for (const e of entries) {
          e.role.onchange = ()=>{p.roles[e.id]=e.role.value;refresh();};
          e.weight.oninput = ()=>{
            if (e.weight.validity.valid) p.weights[e.id]=e.weight.valueAsNumber;
            refresh();
          };
        }
        if (mode) mode.onchange=refresh;
        interval.oninput=limit.oninput=time.oninput=learning.onchange=keep.onchange=refresh;
        refresh();
      }
      function drawPauses() {
        if (!mix) return;
        const list=paused();
        nav.snoozed.firstChild.textContent=titles.snoozed+(list.length?' · '+list.length:'');
        nav.snoozed.setAttribute('aria-label',tr('Odložená témata','Paused topics')+' · '+list.length);
        snoozed.replaceChildren(el('p','toolHint',list.length ?
          tr('Odložení platí pro všechny profily. Témata se do feedu vrátí v uvedenou dobu nebo po uložení změny.',
            'Pauses apply to all profiles. Topics return at the time shown or when you save a change.') :
          tr('Žádné téma není odložené. Téma můžete odložit v čtečce na 7 nebo 30 dní.',
            'No topics are paused. Pause a topic in the reader for 7 or 30 days.')));
        for (const [topic,until] of list) {
          const button=command(tr('Vrátit','Resume'),'refresh',()=>{
            delete mix.snoozed[topic];
            modified();
            drawPauses();
            (snoozed.querySelector('button') || nav.snoozed).focus({preventScroll:true});
          });
          button.setAttribute('aria-label',tr('Vrátit téma ','Resume topic ')+topic);
          const info=group('stackTitle',el('strong','',topic),el('small','',stamp(until,timezone)+' · '+timezone));
          snoozed.append(group('planPause',info,button));
        }
      }
      profileActions();
      profileFields();
      drawPauses();
      showTab(tab);
      body.oninput = event=>{if (!nameForm.contains(event.target) && !profileBar.contains(event.target)) modified();};
      tool.run = signal=>apply({settings:{...options(active),time:timeValue,...(mix?{mix}:{})}},signal);
    }
    submit.hidden = true;
    body.append(el('p','',t('loading')));
    run(tool,s=>apply(null,s));
  }
  return {show,plan,clear,openFolder,create:()=>folderTool(null)};
})();
