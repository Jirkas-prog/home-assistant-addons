'use strict';

// The detail action uses the same ordering as driveData, including disconnected drives.
function diskViewData(d){
  const {kind,path,disk}=d;
  const name=kind?shortPath(path):t('Systém HAOS','HAOS system');
  const role=kind?d.tag:t('Systém','System');
  const capacity=Number.isFinite(disk?.total)&&disk.total>0&&Number.isFinite(disk.free)&&disk.free>=0&&disk.free<=disk.total;
  const used=capacity?disk.total-disk.free:null;
  const percent=capacity?100*used/disk.total:null;
  const row=state.maintenance?.disks?.[kind?path:'system'];
  const changed=kind&&state.changed_sources?.includes(path);
  const reason=!online?'api_error':!disk?'offline':changed?'drive_changed':row?.reason||(!row?.entity?'not_configured':'');
  const status=!reason&&['ok','problem'].includes(row.status)?row.status:'unknown';
  const smart=status==='ok'?t('SMART v pořádku','SMART healthy'):status==='problem'?
    t('SMART hlásí problém','SMART reports a problem'):'SMART · '+smartReason(reason);
  const temp=status!=='unknown'&&Number.isFinite(row.temperature)?amount(row.temperature)+' °C':'—';
  return {name,role,capacity,used,percent,status,smart,temp,checked:row?.checked,changed};
}

function diskViewCards(drives=driveData()){
  const usedLabel=t('Obsazeno','Used'),freeLabel=t('Volno','Free');
  return `<div class="dbx-disks">${drives.map((d,i)=>{
    const {name,role,capacity,used,percent,status,smart,temp,changed}=diskViewData(d);
    const total=capacity?bytes(d.disk.total):'—',free=capacity?bytes(d.disk.free):'—';
    const pct=capacity?Math.round(percent)+' %':'—';
    const subtitle=!d.disk?disconnected():changed?t('Jiný zdrojový disk','Source changed'):d.path;
    const picture=diskPicture(d.kind).replace(/(top|side)([0-2])/g,'dbx-'+i+'-$1$2');
    const label=[name,role,total,d.path,subtitle!==d.path?subtitle:'',smart,temp,
      usedLabel+' '+bytes(used)+' ('+pct+')',freeLabel+' '+free].filter(Boolean).join(', ');
    return `<button type="button" class="dbx-card dbx-drive-${d.kind}" data-go="disk${i}" aria-label="${esc(label)}">
      <span class="dbx-inside">
        <span class="dbx-meta">
          <span class="dbx-role">${role}<span aria-hidden="true">·</span>${total}</span>
          <span class="dbx-smart dbx-${status}" title="${esc(smart)}">${icon(status==='ok'?'ok':status==='problem'?'info':'help',16)}SMART<span class="dbx-temp">${temp}</span></span>
        </span>
        <span class="dbx-identity">
          <span class="dbx-caption" title="${esc(d.path)}">
            <strong class="dbx-name"><span>${esc(name)}</span>${icon('right',15)}</strong>
            <span class="dbx-path${changed||!d.disk?' dbx-problem':''}">${esc(subtitle)}</span>
          </span>
          <span class="dbx-picture">${picture}</span>
        </span>
        <span class="dbx-capacity">
          <span class="dbx-stat"><span>${usedLabel} <span class="dbx-percent">${pct}</span></span><strong>${bytes(used)}</strong></span>
          <span class="dbx-stat"><span>${freeLabel}</span><strong>${free}</strong></span>
        </span>
      </span>
      ${capacity?`<progress class="dbx-track" aria-hidden="true" max="100" value="${percent}"></progress>`:''}
    </button>`;
  }).join('')}</div>`;
}

function diskViewPage(){
  const drives=driveData(),assigned=new Set(drives.filter(d=>d.kind).map(d=>d.path));
  // Keep the original mount index so each action selects the intended physical drive.
  const available=state.mounts.flatMap((d,i)=>assigned.has(d.path)?[]:[volumeRow(d,i)]);
  return `<div class="section-head primary-head"><h1>${storageName()}</h1>${btn('rescan','scan',t('Načíst znovu','Rescan'),'plain','',busy())}</div>
    ${state.job.running?jobBand():''}
    ${storageNotices()}
    ${diskViewCards(drives)}
    ${available.length?`<div class="section-head"><h2>${t('Volné disky','Unused drives')} <small> · ${available.length}</small></h2></div>
      <section class="drive-table">${available.join('')}</section>`:''}
    <div class="dbx-hardware">${discoveryPanel(state.mounts.some(d=>d.writable&&!pathsBy('source').includes(d.path)))}</div>
    <div class="dbx-under">${btn('drive-help','help',t('Jak připojit disk','Connect a drive'),'plain')}${btn('plan','layers',planName(),'soft')}</div>`;
}

function diskViewDetail(i){
  const d=driveData()[i];
  if(!d)return;
  const {name,role,capacity,smart,temp,checked,status,changed}=diskViewData(d);
  const index=d.kind?state.mounts.findIndex(m=>m.path===d.path):-1;
  const details=d.kind===0?
    t('Zobrazená kapacita patří datovému oddílu Home Assistantu. Obraz SSD se nevytváří.','Capacity is for the Home Assistant data partition. No SSD image is created.')+' '+archiveScope()+' '+
    t('Samostatně ověřte zálohy externích databází a vynechaných souborů.','Check backups of external databases and excluded files separately.'):
    d.kind===1?fileScope():esc(fileLayout())+' '+recoveryFiles();
  const access=d.disk?.writable?t('Čtení a zápis','Read and write'):t('Pouze čtení','Read only');
  modal(`<span class="dbx-title">${esc(name)}</span>`,`<div class="disk${d.kind} dbx-detail">
    <h3>${esc(d.path)}</h3>
    <p>${[role,d.kind&&d.disk?access:'',d.disk?.filesystem].filter(Boolean).map(esc).join(' · ')}</p>
    ${capacity?meter(d.disk):report(d.disk?t('Kapacita není k dispozici.','Capacity unavailable.'):disconnected(),'warn')}
    ${changed?report(localized('Source drive changed. Check the drive assignments.'),'warn'):''}
    <p class="dbx-${status}">${esc(smart)} · ${temp}${checked?`<br><small>${t('Poslední kontrola','Last check')} · ${date(checked)}</small>`:''}</p>
    <p>${details}</p></div>`,
    btn('maintenance','shield',maintenanceName(),'plain')+
    (d.kind===2?quickDiskButton(d.path):'')+
    (index<0?btn('plan','layers',planName(),'primary'):btn('pair-volume-'+index,'plus',volumeAction(d.path),'primary','',settingsLocked())));
  dlg.querySelector('.modal-foot').classList.add('dbx-actions');
  if(index<0)return;
  const identity=driveIdentity(d.disk);
  dlg.querySelector('[data-go="pair-volume-'+index+'"]').addEventListener('click',event=>{
    const current=state.mounts[index];
    if(!settingsLocked()&&current?.path===d.path&&driveIdentity(current)===identity)return;
    event.stopPropagation();
    event.currentTarget.disabled=true;
    $('#modal-error').innerHTML=report(localized('Drive selection changed. Review the connected drives.'),'warn');
  });
}
