'use strict';

// Only a completed pair can open the restore dialog. A rescue has its own
// report and does not become a recovery point merely by appearing here.
const historyView = (() => {
  const count = (n, one, few, many, singular, plural) =>
    amount(n)+' '+t(n===1?one:n>=2&&n<=4?few:many,n===1?singular:plural);
  const files = n => count(n,'soubor','soubory','souborů','file','files');
  const items = n => count(n,'položka','položky','položek','item','items');
  const complete = n => count(n,'úspěšná','úspěšné','úspěšných','successful','successful');
  const exceptions = n => count(n,'výjimku','výjimky','výjimek','exception','exceptions');
  const keyOf = r => JSON.stringify([r.time,r.target,r.folder,r.skipped,mount(r.target)?.dev]);
  const sourceName = p => p==='/media'?t('Média','Media'):p==='/share'?t('Sdílení','Share'):shortPath(p);
  const reasons = {
    'open-directory':['Složku nelze otevřít','Could not open folder'],
    'list-directory':['Obsah složky nelze načíst','Could not list folder contents'],
    stat:['Vlastnosti položky nelze načíst','Could not read item details'],
    open:['Soubor nelze otevřít','Could not open file'],
    read:['Soubor nelze přečíst','Could not read file'],
    recheck:['Zdroj nelze po kopírování ověřit','Could not recheck source after copying'],
    'unsupported-name':['Nepodporovaný název','Unsupported name'],
    'name-collision':['Shodný název v cílové složce','Conflicting name at destination'],
    'nested-mount':['Připojený disk uvnitř složky','Nested mount'],
    'link-or-special-file':['Odkaz nebo speciální soubor','Link or special file'],
    changed:['Položka se během zálohování změnila','Item changed during backup']
  };
  const causes = {
    1:['Operace není povolena','Operation not permitted'],
    2:['Položka už neexistuje','Item no longer exists'],
    5:['Chyba vstupu nebo výstupu','Input/output error'],
    13:['Přístup odepřen','Permission denied'],
    22:['Systém odmítl požadavek na čtení','The system rejected the read request'],
    36:['Příliš dlouhý název','Name too long'],
    40:['Příliš mnoho odkazů','Too many symbolic links'],
    116:['Neplatný odkaz na soubor','Stale file handle'],
    117:['Chyba struktury souborového systému','File system structure error']
  };
  function reason(group){
    const text=t(...(reasons[group.reason]||['Položku nelze zkopírovat','Could not copy item']));
    const cause=causes[group.errno];
    return group.errno?text+' · '+(cause?t(...cause)+' ':'')+'(errno '+group.errno+')':text;
  }

  // The cache lives only for the open panel, including ordinary state refreshes.
  let opened;
  const observer=new MutationObserver(()=>{
    if(!document.getElementById('hbx-issues'))closeReport();
  });
  function closeReport(){
    observer.disconnect();
    opened?.abort.abort();
    opened=null;
  }
  function toggleLabel(n){
    if(!n)return opened?t('Skrýt podrobnosti','Hide details'):t('Zobrazit podrobnosti','Show details');
    return (opened?t('Skrýt','Hide'):t('Zobrazit','Show'))+' '+exceptions(n);
  }
  function groupRow(group,i){
    const id='hbx-group-'+i;
    const label=esc(sourceName(group.source));
    const header=`<bdi title="${esc(group.source)}">${label}</bdi><span>${esc(reason(group))}</span><strong>${items(group.count)}</strong>`;
    if(!group.paths.length)return `<div class="hbx-group"><div class="hbx-static">${header}</div></div>`;
    const entries=group.paths.map(path=>{
      // Display the original relative name as text, never as a link or markup.
      const name=path?path.replace(/[\p{Cc}\p{Cf}\p{Cs}]/gu,c=>'\\u'+c.codePointAt(0).toString(16).padStart(4,'0')):
        t('Kořenová složka','Root folder');
      return `<li>${icon('file',15)}<bdi dir="ltr">${esc(name)}</bdi></li>`;
    });
    return `<details class="hbx-group" id="${id}" ${document.getElementById(id)?.open?'open':''}>
      <summary>${icon('right',16)}${header}</summary><ul>${entries.join('')}</ul></details>`;
  }
  function details(r){
    const {report,failed}=opened;
    const text=!r.skipped?t('Žádná položka nebyla vynechána. Kopie zůstává mimo úplné zálohy.',
                            'No items were skipped. This copy is separate from complete backups.'):
      !mount(r.target)?t('Připojte původní zálohovací disk a znovu otevřete podrobnosti.',
                         'Connect the original backup drive and reopen the details.'):
      failed?t('Výpis nelze načíst. Ověřte disk nebo otevřete celý protokol přímo na něm.',
               'Could not load the list. Check the drive or open the full report on it.'):
      !report?t('Načítám seznam vynechaných položek…','Loading skipped items…'):
      report.truncated?t('Zobrazeny jsou jen některé názvy. Počty zahrnují všechny vynechané položky.',
                         'Only some names are shown. Counts include all skipped items.'):'';
    return `<div class="hbx-issue-header">
        <h2 id="hbx-issues-title">${t('Vynechané položky','Skipped items')} <span>${amount(r.skipped)}</span></h2>
        <p>${t('Zkopírováno','Copied')} ${files(r.files)} · ${bytes(r.bytes)}</p>
      </div>
      ${text?`<p role="status">${text}</p>`:''}
      ${report?report.groups.map(groupRow).join(''):''}
      <div class="hbx-location">
        <p>${t('Protokol','Report')} · <bdi dir="ltr">${esc(r.folder)}/Chyby.jsonl</bdi></p>
        <p>${t('Uložené soubory','Saved files')} · <bdi dir="ltr">${esc(r.folder)}/Data/</bdi></p>
        ${r.archive?`<p>Home Assistant · <bdi dir="ltr">${esc(r.archive)}</bdi></p>`:''}
      </div>`;
  }
  function update(r){
    const panel=document.getElementById('hbx-issues');
    const button=document.querySelector('.hbx-more');
    if(!panel||!button)return;
    panel.hidden=!opened;
    panel.innerHTML=opened?details(r):'';
    button.setAttribute('aria-expanded',String(!!opened));
    button.querySelector('span').textContent=toggleLabel(r.skipped);
  }
  document.addEventListener('click',async event=>{
    if(!event.target.closest('.hbx-more'))return;
    const r=state.last_rescue;
    if(!r)return;
    if(opened){
      closeReport();
      update(r);
      return;
    }
    const session=opened={key:keyOf(r),abort:new AbortController()};
    observer.observe(workspace,{childList:true});
    update(r);
    if(!r.skipped||!mount(r.target))return;
    const timeout=setTimeout(()=>session.abort.abort(),15000);
    try{
      const data=await request('rescue-issues',{},session.abort.signal);
      if(data.time!==r.time||data.skipped!==r.skipped||!Array.isArray(data.groups))throw new Error();
      session.report=data;
    }catch{
      session.failed=true;
    }finally{
      clearTimeout(timeout);
    }
    if(opened===session&&state.last_rescue&&keyOf(state.last_rescue)===session.key)update(r);
  });

  function route(r){
    const paths=jobSources(r).filter(Boolean);
    const disks=paths.filter(p=>!isLocalFolder(p)).map(sourceName);
    const folders=paths.filter(isLocalFolder).map(sourceName);
    const labels=[...(paths.length?disks:[t('Soubory','Files')]),'HA',...folders];
    return `<div class="hbx-route">
      <bdi title="${esc([...paths,'Home Assistant'].join(' · '))}">${esc(new Intl.ListFormat(locale(),{type:'conjunction'}).format(labels))}</bdi>
      <span class="hbx-target">${icon('arrow',17)}<bdi title="${esc(jobTarget(r))}">${esc(shortPath(jobTarget(r)))}</bdi></span>
    </div>`;
  }
  function row(r){
    const partial=r===state.last_rescue;
    const status=partial?t('Neúplná','Incomplete'):t('Úspěšná','Successful');
    const day=date(r.time,{day:'numeric',month:t('numeric','short'),year:'numeric'});
    const hour=date(r.time,{hour:'2-digit',minute:'2-digit'});
    const stamp=`<time datetime="${esc(r.time)}">${esc(day)}</time><span>${esc(hour)}</span>`;
    const dateButton=partial?`<div class="hbx-when">${stamp}</div>`:
      `<button type="button" class="hbx-when hbx-open" data-go="open-${esc(r.id)}"
        aria-label="${t('Podrobnosti zálohy','Backup details')} · ${esc(date(r.time))}">${stamp}</button>`;
    const action=partial?
      `<button type="button" class="hbx-action hbx-more" aria-expanded="${!!opened}" aria-controls="hbx-issues">
        <span>${toggleLabel(r.skipped)}</span>${icon('down',16)}</button>`:
      btn('restore-'+esc(r.id),'restore',restoreName(),'hbx-action',restoreName()+' · '+date(r.time),busy()||!mount(jobTarget(r)));
    return `<li class="hbx-row${partial?' hbx-incomplete':''}">
      <div class="hbx-entry">
        ${dateButton}
        <span class="hbx-state">${icon(partial?'info':'ok',17)}${status}</span>
        ${route(r)}
        <div class="hbx-volume"><b>${bytes(r.bytes)}</b><small>${files(r.files)}</small></div>
        ${action}
      </div>
      ${partial?`<section class="hbx-issues" id="hbx-issues" aria-labelledby="hbx-issues-title" ${opened?'':'hidden'}>
        ${opened?details(r):''}</section>`:''}
    </li>`;
  }
  return function historyView(){
    const q=normalized(query);
    const rows=state.history.filter(r=>!q||matchesBackup(r,q));
    const summary=[`<span>${complete(rows.length)}</span>`];
    const r=state.last_rescue;
    if(r?.folder&&(!q||matchesBackup(r,q)||normalized(r.folder+' '+t('neúplná','incomplete')).includes(q))){
      if(opened&&(!document.getElementById('hbx-issues')||opened.key!==keyOf(r)))closeReport();
      rows.push(r);
      rows.sort((a,b)=>Date.parse(b.time)-Date.parse(a.time));
      summary.push(`<span>${t('1 neúplná','1 incomplete')}</span>`);
    }else closeReport();
    return `<section class="hbx-history" aria-labelledby="hbx-title">
      <div class="section-head primary-head hbx-heading">
        <h1 id="hbx-title">${historyName()}</h1>
        ${rows.length?`<div class="hbx-summary">${summary.join('')}</div>`:''}
      </div>
      ${state.warning?report(localized(state.warning),'danger'):''}
      ${state.setup==='offline'&&!state.warning&&!state.replacement?offlineNotice():''}
      ${state.job.running||state.job.status==='error'?jobBand():''}
      ${changeReviewPanel()}${rescueOffer()}
      ${!state.job.running&&['check','test-restore'].includes(state.job.action)?rescueCheckNotice():''}
      ${query?`<div class="filter-line">${btn('history','close',esc(query),'soft',t('Zrušit filtr','Reset filter'))}</div>`:''}
      ${rows.length?`<ol class="hbx-list">${rows.map(row).join('')}</ol>`:historyRows(true)}
      <div class="hbx-controls">${btn('backup','cloud',backupName(),'plain','',!canBackUp())}
        ${btn('check','verify',verifyName(),'plain','',!canCheck())}</div>
    </section>`;
  };
})();
