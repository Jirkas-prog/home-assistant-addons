'use strict';
const refreshOptions=[3,5,10,15,30];
const refreshKey='immich-expander.refresh';
let refreshSeconds=3;
try{
 const saved=Number(localStorage.getItem(refreshKey));
 if(refreshOptions.includes(saved))refreshSeconds=saved;
}catch{} // Ingress can be embedded with storage disabled.
const normalizeLabel=s=>String(s).normalize('NFD').replace(/\p{M}/gu,'').toLowerCase().trim();

function preferences(){
 return [
  ['language','language',t('Interface language','Jazyk rozhraní'),t('Applies to everyone who opens the add-on.','Platí pro všechny uživatele doplňku.'),
   ()=>'<div class="choices">'+['en','cs'].map(l=>btn('language',l==='en'?'English':'Čeština',lang()===l?'primary':'','data-lang="'+l+'" aria-pressed="'+(l===lang())+'"')).join('')+'</div>'],
  ['refresh','clock',t('Live updates','Obnovování údajů'),t('Choose how often this browser checks progress and computer status.','Jak často má tento prohlížeč načítat průběh videí a stav počítačů.'),
   ()=>field(t('Refresh every','Interval aktualizace'),'<select id="refresh-rate">'+refreshOptions.map(s=>'<option value="'+s+'" '+(refreshSeconds===s?'selected':'')+'>'+s+' s</option>').join('')+'</select>')+
    '<p>'+safe(t('The connection checks and encoding speed are independent of this setting.','Toto nastavení neovlivní rychlost kódování ani kontroly spojení.'))+'</p>'],
  ['access','link',t('Immich permissions','Oprávnění v Immichu'),t('API keys, video queue limits and machine learning URLs.','Klíče API, limity fronty videí a adresy strojového učení.'),
   ()=>model.encoders.map(row=>'<section class="permission"><span>'+safe(row.slug)+'<small>'+safe(row.queueWrites?t('Queue changes allowed','Změny fronty povoleny'):t('Queue changes blocked','Změny fronty zakázány'))+'</small></span>'+
    jump('routing',t('Manage','Spravovat'),row.slug)+'</section>').join('')||'<p>'+safe(t('No installation found.','Nebyla nalezena instalace Immichu.'))+'</p>']
 ];
}
function settings(){
 return head(names().settings,'')+
 '<label class="filter">'+icon('search')+'<input id="filter" type="search" placeholder="'+safe(t('Search settings','Hledat nastavení'))+'" aria-label="'+safe(t('Search settings','Hledat nastavení'))+'"></label>'+
 preferences().map(([id,k,title,desc,body])=>card(id,title,desc,k,'','',body)).join('')+
 '<p class="muted" id="nothing" hidden>'+safe(t('No matching settings.','Žádná odpovídající nastavení.'))+'</p>';
}
function searchRows(){
 const rows=Object.entries(names()).filter(([k])=>k!=='device').map(([k,label])=>[k,label,'','']);
 for(const key of aiKeys)rows.push(['ai',aiName(key),key,aiDescription(key)]);
 for(const [id,,label,summary] of helpTopics())rows.push(['help',label,'help-'+id,summary]);
 for(const [id,,label,desc] of preferences())rows.push(['settings',label,id,desc]);
 for(const [id,peer] of Object.entries(model.peers))rows.push(['device',peer.name,'peer-'+id,peer.address]);
 for(const [id,name] of Object.entries(guardNames()))rows.push(['guards',name,id,'']);
 for(const [id,item] of Object.entries(model.scripts))rows.push(['scripts',item.name,id,item.description]);
 for(const item of model.encoders){
  if(item.installed)rows.push(['device','Home Assistant','local-'+item.slug,item.slug+' Raspberry Pi RPi']);
  rows.push(['routing',names().routing+' · '+item.slug,item.slug,'API Raspberry Pi RPi '+t('Priority video encoding','Pořadí priorita kódování videí')]);
 }
 return rows;
}
function showMatches(){
 const q=normalizeLabel($('#find').value),box=$('#matches');
 if(!q||!model){box.hidden=true;return;}
 const rows=searchRows().filter(([,label,,desc])=>normalizeLabel(label+' '+desc).includes(q)).slice(0,12);
 box.innerHTML=rows.map(([k,label,id])=>'<button type="button" data-section="'+k+'" data-target="'+safe(id)+'">'+icon(k)+'<span>'+safe(label)+'</span>'+(id?'<small>'+safe(names()[k])+'</small>':'')+'</button>').join('')||'<p>'+safe(t('No results','Žádné výsledky'))+'</p>';
 box.hidden=false;
}
function setMenu(show){
 $('#sidebar').classList.toggle('show',show);
 $('#shade').hidden=!show;
 $('#menu').setAttribute('aria-expanded',String(show));
}
function navigate(key,target){
 if(!Object.hasOwn(names(),key)||!mayLeave())return;
 if(section==='ai'&&!aiCanLeave())return;
 if(peerEditor!==null&&!confirm(t('Discard changes to this computer?','Zahodit úpravy tohoto počítače?')))return;
 if(section==='routing'&&key!=='routing'&&drafts.size){
  if(!confirm(t('Discard unsaved encoding rules?','Zahodit neuložené změny pravidel kódování?')))return;
  drafts.clear();
 }
 editor=null;peerEditor=null;section=key;
 if(key==='ai')aiNavigate(target);
 if(key==='device'){
  if(selectedDevice(target))deviceTarget=target;
  else section='pairing';
 }else if(target)openCards.add(target);
 else if(key==='routing'&&model.encoders.length===1)openCards.add(model.encoders[0].slug);
 history.replaceState(null,'','#'+section+(section==='device'?'/'+target:section==='ai'&&aiKeys.includes(target)?'/'+target:''));
 setMenu(false);$('#matches').hidden=true;$('#find').value='';
 render();
 const match=[...document.querySelectorAll('.open')].find(el=>el.dataset.id===target);
 const dest=match||$('#main');
 dest.focus({preventScroll:true});
 if(match)match.scrollIntoView({block:'nearest'});else window.scrollTo(0,0);
}
function expandCard(button,id){
 // Replace only this card's detail so another open editor or gauge never blinks.
 const root=button.closest('article'),isOpen=!openCards.has(id);
 if(isOpen)openCards.add(id);else openCards.delete(id);
 button.setAttribute('aria-expanded',String(isOpen));
 if(!isOpen){root.querySelector(':scope > .detail')?.remove();return;}
 const tmp=document.createElement('template');
 tmp.innerHTML=pageContent();
 const entry=[...tmp.content.querySelectorAll('.open')].find(b=>b.dataset.id===id);
 const detail=entry?.closest('article').querySelector(':scope > .detail');
 if(detail)root.append(detail);
}
function showOnline(connected){
 const el=$('#online');
 el.classList.toggle('good',connected);
 el.textContent=connected?t('Add-on online','Doplněk online'):t('Reconnecting…','Obnovuji spojení…');
}
function renderShell(){
 const prompt=t('Search computers and settings','Hledat počítače a nastavení');
 $('#find').placeholder=prompt;$('#find').setAttribute('aria-label',prompt);
 $('#prefs').innerHTML=icon('settings');$('#prefs').title=names().settings;
 $('#prefs').setAttribute('aria-label',names().settings);
 $('#nav').setAttribute('aria-label',t('Navigation','Navigace'));
 $('#shade').setAttribute('aria-label',t('Close menu','Zavřít nabídku'));
 showOnline(true);startRefresh(refreshSeconds);
}
$('#menu').addEventListener('click',()=>setMenu($('#shade').hidden));
$('#shade').addEventListener('click',()=>setMenu(false));
$('#find').addEventListener('input',showMatches);
$('#find').addEventListener('focus',showMatches);
document.addEventListener('focusin',e=>{if(!e.target.closest('.finder'))$('#matches').hidden=true;});
document.addEventListener('click',e=>{if(!e.target.closest('.finder'))$('#matches').hidden=true;});
document.addEventListener('keydown',e=>{
 if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'&&!$('#welcome').open){
  e.preventDefault();$('#find').focus();$('#find').select();return;
 }
 if(e.key==='Escape'){
  if(!$('#matches').hidden){$('#find').focus();$('#matches').hidden=true;e.preventDefault();}
  if(!$('#shade').hidden){setMenu(false);$('#menu').focus();}
 }
 if(!e.target.closest('.finder')||$('#matches').hidden)return;
 const items=[$('#find'),...document.querySelectorAll('#matches button')];
 if(e.key==='Enter'&&e.target===$('#find')){e.preventDefault();items[1]?.click();}
 if(e.key==='ArrowDown'||e.key==='ArrowUp'){
  e.preventDefault();items[(items.indexOf(e.target)+(e.key==='ArrowDown'?1:-1)+items.length)%items.length].focus();
 }
});
$('#main').addEventListener('input',e=>{
 if(e.target.id==='help-filter'){filterHelp(e.target.value);return;}
 if(e.target.matches('.minutes'))e.target.dataset.edited='true';
 if(e.target.id!=='filter')return;
 const query=normalizeLabel(e.target.value);
 for(const card of document.querySelectorAll('#main .card'))card.hidden=!normalizeLabel(card.querySelector('.cardhead').textContent).includes(query);
 $('#nothing').hidden=!!$('#main .card:not([hidden])');
});
$('#main').addEventListener('change',e=>{
 if(e.target.id!=='refresh-rate'||!refreshOptions.includes(+e.target.value))return;
 refreshSeconds=+e.target.value;startRefresh(refreshSeconds);
 try{localStorage.setItem(refreshKey,String(refreshSeconds));toast(message('saved'));}
 catch{toast(t('Applied for this session only.','Platí pouze pro tuto relaci.'));}
});
