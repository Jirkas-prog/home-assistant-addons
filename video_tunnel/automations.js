'use strict';

// These are links to the editors. The overview never changes policy or runs scripts.
function automationSummary(data){
 const now=Date.now()/1000;
 const labels=names(),watchdogs=guardNames();
 const timestamp=value=>Number.isFinite(value)&&value>0&&value<=8640000000000;
 const count=value=>Number.isSafeInteger(value)&&value>=0;
 const minutes=value=>count(value)&&value>0?value+' min':'';
 const enabled=t('Enabled','Zapnuto'),disabled=t('Disabled','Vypnuto');
 const unavailable=t('Status unavailable','Stav není dostupný');

 function check(id,item){
  const reported=timestamp(item.seen);
  if(reported&&['on','off'].includes(item.mode)&&item.enabled!==(item.mode==='on')&&now-item.seen<180){
   return ['notice',item.enabled?t('Agent still reports disabled','Agent zatím hlásí vypnuto'):t('Agent still reports enabled','Agent zatím hlásí zapnuto')];
  }
  if(!item.enabled)return ['off',t('Automatic actions disabled','Automatické zásahy vypnuty')];
  if(!reported)return ['notice',t('Waiting for the first check','Čekám na první kontrolu')];
  if(now-item.seen>=180)return ['notice',t('Agent heartbeat overdue','Agent dlouho neodpověděl')];
  if(item.seen>now+60)return ['notice',t('Check the system clock','Zkontroluj systémový čas')];
  const state=Object.hasOwn(item,'state')&&typeof item.state==='string'?stateName(item.state):'—';
  if(typeof state!=='string'||state==='—')return ['notice',t('Unknown agent state','Neznámý stav agenta')];
  if(['check-input','check-worker','probe-error','control-unavailable'].includes(item.state))return ['issue',state];
  if(!['normal','recovered'].includes(item.state))return ['notice',state];
  let detail='';
  if(id==='recovery'&&count(item.active)&&count(item.waiting)){
   detail=t('Active ','Aktivní ')+item.active+t(' · Queued ',' · Čekající ')+item.waiting;
  }else if(id==='retry'&&count(item.count)){
   detail=t('Requeued ','Vráceno do fronty ')+item.count;
  }
  return ['good',[state,detail].filter(Boolean).join(' · ')];
 }

 function lastRun(item){
  if(!timestamp(item.at))return ['neutral',t('No runs recorded','Zatím bez záznamu o spuštění')];
  if(item.ok===false)return ['issue',t('Last run failed','Poslední běh selhal')];
  if(item.ok===true)return [item.enabled?'good':'off',t('Last run succeeded','Poslední běh byl úspěšný')];
  return ['neutral',t('Last result unknown','Poslední výsledek není známý')];
 }

 function row(section,id,item,fresh){
  const guard=section==='guards';
  const name=guard?watchdogs[id]:item.name;
  const [tone,status]=fresh?(guard?check(id,item):lastRun(item)):['notice',unavailable];
  const time=guard?item.seen:item.at;
  const schedule=minutes(guard?item.minutes:item.interval);
  const timing=guard?(id==='recovery'?t('Inactivity threshold','Doba bez posunu'):t('Retry delay','Prodleva před opakováním')):t('Interval','Interval');
  const stamp=fresh&&timestamp(time)?'<span>'+safe(guard?t('Last check','Poslední kontrola'):t('Last run','Poslední běh'))+
   ' <time datetime="'+new Date(time*1000).toISOString()+'">'+safe(dt(time))+'</time></span>':'';
  const interval=fresh&&schedule?'<span>'+safe(timing+' '+schedule)+'</span>':'';
  const badge=fresh?'<span class="auto-policy '+(item.enabled?'on':'off')+'">'+safe(item.enabled?enabled:disabled)+'</span>':'';
  return '<button type="button" class="auto-row" data-section="'+section+'" data-target="'+safe(id)+'">'+
   '<span class="auto-summary"><span class="auto-title"><strong dir="auto" title="'+safe(name)+'">'+safe(name)+'</strong>'+badge+'</span>'+
   '<span class="auto-result '+tone+'">'+safe(status)+'</span>'+
   (stamp||interval?'<span class="auto-timing">'+icon('clock')+stamp+interval+'</span>':'')+
   '</span>'+icon('chevron')+'</button>';
 }

 function panel(section){
  const guard=section==='guards';
  const source=data?.[section];
  const fresh=!!source&&typeof source==='object'&&!Array.isArray(source);
  const items=fresh?source:model?.[section]||{};
  const entries=Object.entries(items).filter(([id,item])=>item&&typeof item==='object'&&(!guard||Object.hasOwn(watchdogs,id)));
  const total=entries.length;
  const on=entries.filter(([,item])=>item.enabled===true).length;
  if(!guard&&fresh){
   // Put failed schedules first. Keep equal priorities stable between refreshes.
   const priority=item=>item.enabled?(timestamp(item.at)&&item.ok===false?0:1):2;
   entries.sort((a,b)=>priority(a[1])-priority(b[1]));
  }
  const visible=entries.slice(0,3);
  const counter=fresh&&total?'<span class="auto-count">'+safe(enabled+' '+on+' / '+total)+'</span>':'';
  let rows=visible.map(([id,item])=>row(section,id,item,fresh)).join('');
  if(!total){
   const text=!fresh?unavailable:guard?t('No watchdogs configured','Žádný hlídač není nastavený'):t('No Lua scripts yet.','Zatím tu nejsou žádné Lua skripty.');
   rows='<p class="auto-empty">'+safe(text)+'</p>';
  }
  const link=total>visible.length?t('View all','Zobrazit vše')+' ('+total+')':t('Manage','Spravovat');
  return '<section class="auto-panel" aria-labelledby="auto-'+section+'"><div class="subheading">'+
   '<h3 id="auto-'+section+'">'+icon(section)+safe(labels[section])+'</h3>'+counter+jump(section,link)+'</div>'+
   '<div class="auto-rows">'+rows+'</div></section>';
 }
 return '<div class="auto-panels">'+panel('guards')+panel('scripts')+'</div>';
}
