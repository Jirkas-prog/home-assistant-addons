function scripts(){
 let out=head(names().scripts,t('Write Lua scripts that read encoder and watchdog status. Run them on a schedule or test them here.','Piš skripty v Lua, které čtou stav kodéru a hlídačů. Spouštěj je podle rozvrhu nebo je tady otestuj.'),btn('new',t('Add script','Přidat skript'),'primary'));
 if(editor!==null){
 const item=model.scripts[editor]||{name:'',description:'',interval:5,params:{},code:'for _, encoder in ipairs(context.encoders) do\n  print(encoder.slug, encoder.enabled)\nend'};
 out+='<article class="card editor"><div class="detail"><h3>'+safe(editor?t('Edit script','Upravit skript'):t('New script','Nový skript'))+'</h3>'+field(t('Name','Název'),'<input id="s-name" maxlength="120" value="'+safe(item.name)+'">')+field(t('Description','Popis'),'<textarea id="s-desc" rows="2">'+safe(item.description)+'</textarea>')+
 '<div class="split">'+field(t('Parameters (JSON object)','Parametry (objekt JSON)'),'<textarea class="code" id="s-params" rows="3">'+safe(JSON.stringify(item.params,null,2))+'</textarea>')+field(t('Run every (minutes)','Interval spuštění (minuty)'),'<input type="number" id="s-interval" min="1" max="1440" value="'+item.interval+'">')+'</div>'+
 field(t('Lua source','Zdrojový kód Lua'),'<textarea spellcheck="false" class="code" id="s-code" rows="9">'+safe(item.code)+'</textarea>')+
 '<details><summary>'+safe(t('Script inputs and output','Vstupy a výstupy skriptu'))+'</summary><p>'+safe(t('Read params, context.encoders and context.watchdogs. Use print() or return a value to display the result. Each run has one second of CPU time and 4 KB of output. Scripts have no file, shell or network access.','Čti params, context.encoders a context.watchdogs. Výsledek zobrazíš pomocí print() nebo return. Jeden běh má sekundu času CPU a 4 KB výstupu. Přístup k souborům, shellu a síti je vypnutý.'))+'</p></details><div class="actions">'+btn('save',t('Save script','Uložit skript'),'primary')+btn('cancel',t('Cancel','Zrušit'))+'</div></div></article>';
 }
 if(!Object.keys(model.scripts).length && editor===null)return out+'<div class="empty"><span class="glyph">'+icon('scripts')+'</span><h3>'+safe(t('No scripts yet','Zatím žádné skripty'))+'</h3><p>'+safe(t('Add your first script to set its parameters and schedule.','Přidej první skript a nastav mu parametry a interval.'))+'</p></div>';
 for(const [id,item] of Object.entries(model.scripts)){
 const res=model.results[id];
 out+=card(id,item.name,item.description||t('No description','Bez popisu'),'scripts','',sw('scriptSwitch',id,item.enabled,item.name),()=>{
 return stats([[t('Schedule','Interval'),item.interval+' min'],[t('Last run','Poslední spuštění'),dt(res?.at)],[t('Result','Výsledek'),res?(res.ok?t('Success','Úspěch'):t('Error','Chyba')):'—']])+'<h3>'+safe(t('Parameters','Parametry'))+'</h3><pre>'+safe(JSON.stringify(item.params,null,2))+'</pre><h3>Lua</h3><pre>'+safe(item.code)+'</pre>'+(res?'<h3>'+safe(t('Output','Výstup'))+'</h3><pre>'+safe(res.output||t('(empty)','(prázdný)'))+'</pre>':'')+'<div class="actions">'+btn('run',t('Test run','Otestovat'),'primary',idAttr(id))+btn('edit',t('Edit','Upravit'),'',idAttr(id))+btn('delete',t('Delete','Smazat'),'danger',idAttr(id))+'</div>';
 });
 }return out;
}
function pageContent(){
 const page={overview,offload:()=>overview(true),ai:aiPage,pairing,routing,history:historyView,
  device:()=>deviceDetail(deviceTarget),guards,scripts,settings,help:helpPage,guide:guidePage};
 return page[section]();
}
function render(){
 const labels=names(),active=section==='device'?'pairing':section==='guide'?'help':section;
 const inOffload=offloadPages.includes(active);
 document.documentElement.lang=lang();
 $('#nav').innerHTML='<p class="workspace">'+t('Workspace','Pracovní prostor')+'</p>'+
  mainPages.map(k=>(k==='settings'?'<hr>':'')+'<button data-section="'+k+'" '+((inOffload?'offload':active)===k?'aria-current="page"':'')+'>'+icon(k)+safe(labels[k])+'</button>').join('');
 const tabs=inOffload?'<div class="offload-tabs" role="navigation" aria-label="Offloading">'+
  offloadPages.map(k=>'<button data-section="'+k+'" '+(active===k?'aria-current="page"':'')+'>'+
   icon(k==='offload'?'overview':k)+safe(k==='offload'?t('Videos','Videa'):labels[k])+'</button>').join('')+'</div>':'';
 $('#main').innerHTML=guideReminder()+tabs+pageContent();
 renderShell();
 refreshPeers();
 if(!model.language&&!$('#welcome').open)$('#welcome').showModal();
 if(model.language&&$('#welcome').open)$('#welcome').close();
}
async function load(accept=()=>true){
 const r=await fetch('api/state',{cache:'no-store',signal:AbortSignal.timeout(30000)});
 if(!r.ok)throw Error(r.status===403?'sessionExpired':'network');
 const next=await r.json();
 if(!accept())return false;
 model=next;return true;
}
async function post(data){
 const r=await fetch('api/action',{method:'POST',headers:{'Content-Type':'application/json','X-Expander-Token':$('meta[name=expander-token]').content},body:JSON.stringify(data)});
 const value=await r.json().catch(()=>({error:r.status===403?'sessionExpired':'network'}));
 if(!r.ok||value.error)throw Error(value.error||'network');return value;
}
function mayLeave(){return editor===null||confirm(t('Discard your unsaved edits?','Zahodit neuložené úpravy?'));}
// Refresh only the readouts. Keep focus, edited thresholds and disclosure
// controls intact while the queue drains or the agent is being upgraded.
function updateGuardReadings(){
 const tmp=document.createElement('template');
 tmp.innerHTML=guards();
 for(const button of tmp.content.querySelectorAll('.open')){
  const id=button.dataset.id;
  const old=$('#main .open[data-id="'+id+'"]')?.closest('article');
  if(!old)continue;
  const next=button.closest('article');
  for(const toggle of old.querySelectorAll('.toggle')){
   const fresh=next.querySelector('.toggle[data-act="'+toggle.dataset.act+'"]');
   if(fresh)toggle.setAttribute('aria-checked',fresh.getAttribute('aria-checked'));
  }
  for(const key of ['.cardhead small','.guard-events',id==='video'?'.video-readings':'.stats']){
   const block=next.querySelector(key);
   if(block)old.querySelector(key)?.replaceWith(block);
  }
  const minutes=old.querySelector('.minutes:not([data-edited])');
  if(minutes&&minutes!==document.activeElement){
   minutes.defaultValue=model.guards[id].minutes;
   minutes.value=minutes.defaultValue;
  }
 }
}
document.addEventListener('click',async e=>{
 const b=e.target.closest('button')||e.target.closest('.device')?.querySelector('button[data-section="device"]');
 if(!b||pending)return;
 if(b.dataset.act==='reloadApp'){location.reload();return;}
 if(!model)return;
 if(b.dataset.section){navigate(b.dataset.section,b.dataset.target);return;}
 if(b.dataset.ai){await aiClick(b);return;}
 const id=b.dataset.id, a=b.dataset.act, cardEl=b.closest('article');
 if(a==='guideStep'){await changeGuideStep(b);return;}
 if(await pairingClick(b,a,id,cardEl))return;
 if(a==='expand'){expandCard(b,id);if(section==='routing')refreshPeers();return;}
 if(a==='edit'||a==='new'){if(!mayLeave())return;editor=a==='new'?'':id;render();$('#s-name').focus();return;}
 if(a==='cancel'){editor=null;render();return;}
 pending=true;b.disabled=true;
 try{
 let data;
 if(a==='guardRefresh'){
  if(await load(()=>section==='guards')){
   updateGuardReadings();
   toast(t('Latest report loaded. No recovery requested.','Hlášení načteno. Obnova nebyla vyžádána.'));
  }
  return;
 }
 if(b.dataset.language||a==='language')data={action:'language',language:b.dataset.language||b.dataset.lang};
 else if(a==='guardSwitch')data={action:'guard',id,enabled:!model.guards[id].enabled};
 else if(a==='guardRetry'&&id==='video')data={action:'guard',id,retryStalled:!model.guards.video.retryStalled};
 else if(a==='guardSave'){
  const input=cardEl.querySelector('.minutes');
  if(!input.reportValidity())return;
  data={action:'guard',id,minutes:Number(input.value)};
 }
 else if(a==='scriptSwitch')data={action:'toggle',id,enabled:!model.scripts[id].enabled};
 else if(a==='tunnelSwitch')data={action:model.encoders.find(v=>v.slug===id).enabled?'disable':'resume',slug:id};
 else if(a==='save'){
 let params;try{params=JSON.parse($('#s-params').value);}catch{throw Error('params');}
 data={action:a,id:editor,name:$('#s-name').value,description:$('#s-desc').value,code:$('#s-code').value,interval:Number($('#s-interval').value),params};
 }else if(a==='run'||a==='delete'){if(a==='delete'&&!confirm(t('Delete this script and its result?','Smazat tento skript a jeho výsledek?')))return;data={action:a,id};}
 else if(['probe','setup','local','remove'].includes(a)){data={action:a,slug:id}; if(a==='setup')data.code=cardEl.querySelector('.paircode').value;if(a==='remove'){if(!cardEl.querySelector('.restored').checked)throw Error('invalid');data.restored='yes';}}
 if(!data)return;
 const result=await post(data);if(a==='save'){editor=null;openCards.add(result.id);}
 await load();
 if(a==='guardSwitch'||a==='guardSave'||a==='guardRetry'){
  if(a==='guardSave')delete cardEl.querySelector('.minutes').dataset.edited;
  updateGuardReadings();toast(message('saved'));return;
 }
 if(b.dataset.language&&guideActive()){navigate('guide');return;}
 render();toast(result.result?(result.result.ok?t('Script completed','Skript dokončen'):t('Script failed. See output.','Skript selhal. Podívej se na výstup.')):message(result.message||'saved'));
 }catch(err){const m=message(err.message);toast(m);if($('#welcome').open)$('#welcome-error').textContent=m;}finally{pending=false;b.disabled=false;}
});
$('#main').addEventListener('change',e=>{
 if(!pending&&e.target.matches('select[data-rule-field]'))editRule(e.target,'select');
});
$('#welcome').addEventListener('cancel',e=>e.preventDefault());
async function start(){
 try{await load();const [hash,target]=location.hash.slice(1).split('/');
 if(Object.hasOwn(names(),hash))section=hash;
 else if(guideActive())section='guide';
 if(section==='guards'&&target&&Object.hasOwn(guardNames(),target))openCards.add(target);
 if(section==='ai')aiNavigate(target);
 if(section==='device'){
  if(selectedDevice(target))deviceTarget=target;
  else section='pairing';
 }
 if(model.encoders[0])openCards.add(model.encoders[0].slug);
 render();}catch(err){$('#main').innerHTML='<p role="alert">'+safe(message(err.message))+'</p>'+btn('reloadApp',t('Reload','Načíst znovu'),'primary');}
}
start();
setInterval(async()=>{
 const previous=model;
 const canRefresh=()=>previous===model&&!document.hidden&&!pending&&editor===null&&section==='guards'&&!$('#welcome').open;
 if(!canRefresh())return;
 try{if(await load(canRefresh))updateGuardReadings();}catch{if(canRefresh())toast(message('network'));}
},30000);
