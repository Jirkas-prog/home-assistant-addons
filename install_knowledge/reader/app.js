// Generated from android/ui/app.js by home-assistant/build_reader.py.
'use strict';
const $=q=>document.querySelector(q);
const head=$('#head'), main=$('#main'), nav=$('#nav'), layer=$('#layer');
const api=window.Reader;
const esc=s=>String(s==null?'':s).replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]));
// Some WebView fonts lack scientific subscript and superscript characters.
function prose(value){
 const sub='₀₁₂₃₄₅₆₇₈₉ᵢₙₜ',sup='⁰¹²³⁴⁵⁶⁷⁸⁹⁻';
 // Keep short quantities and units together without changing searchable text.
 return esc(value).replace(/\d{1,4}(?: \d{3})?(?:[,.]\d{1,4})? (?:%|Kč|[kMGT]?Hz|dB[mic]?|[fpnumµkM]?s|[kMmunµ]?[VWAΩ]|[kmcµn]?m|°C|°)(?=$|[\s,.;:!?)/])/g,
   part=>part.length<=13?'<span class="quantity">'+part+'</span>':part)
   .replace(/[₀-₉ᵢₙₜ]/g,c=>'<sub>'+'0123456789int'[sub.indexOf(c)]+'</sub>')
   .replace(/[⁰¹²³⁴⁵⁶⁷⁸⁹⁻]/g,c=>'<sup>'+'0123456789−'[sup.indexOf(c)]+'</sup>');
}
const norm=s=>s.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
const date=ts=>new Date(ts).toLocaleDateString(lang==='cs'?'cs-CZ':'en-GB');
const duration=ms=>ms<60000?(Math.round(ms/100)/10).toLocaleString(lang)+' s':Math.floor(ms/60000)+' min '+Math.floor(ms%60000/1000)+' s';
const votes=['kp','kn','np','nn'], pages=['home','feed','library','stats','settings'];
let cfg=JSON.parse(api.status()), foreground=cfg.foreground!==false, data, marks, deck, pos;
let page='browse', mode='allCards', topic='', query='', modal='', syncBusy=false, autoSync=false, syncError='', connectType='github';
let analyticsOnly=false, pairingRequest=false, statsBusy=false, statsError='';
let visit=null, touch=null, toastTimer, lastSync=0, previousVisit=null, confirmAction='', focusBefore=null;
lang=cfg.lang||'cs';
let libraryReturn=null, shown=36, visibleList=[], erasePending=false, manualRefresh=false;
let recentSet=new Set();
const stamp=ts=>new Date(ts).toLocaleString(lang==='cs'?'cs-CZ':'en-GB',{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'});
const isDue=a=>!!marks[a.id]&&!!marks[a.id].due&&marks[a.id].due<=Date.now();
function preference(){
 if(cfg.theme==='paper')return 'desk';
 if(cfg.theme==='night')return 'studio';
 return ['studio','desk','dock','system'].includes(cfg.theme)?cfg.theme:'studio';
}
function applyStyle(){
 const root=document.documentElement;
 const theme=preference();
 root.dataset.theme=theme==='system'?(cfg.systemNight?'studio':'desk'):theme;
 root.dataset.size=cfg.size||'normal';
 root.dataset.readingMode='scroll';
 requestAnimationFrame(measureCard);
}
function measureCard(){
 const el=$('#card');if(el)el.classList.toggle('long',el.scrollHeight>el.clientHeight+2);
}
function systemTheme(dark){cfg.systemNight=dark;applyStyle()}
// The library is the full authorised snapshot. Suggestions are a separate view.
let plan, planBusy=false, planDraft=null, lastPlanRefresh=0;
const studyCard=a=>a?.type==='study';
const front=a=>studyCard(a)?a.question:a.title;
const localGroup=a=>a.folder?'f:'+a.folder:'t:'+a.topic;
const safeCount=n=>Number.isSafeInteger(n)&&n>=0?n:0;
const hasRole=(obj,id)=>Object.prototype.hasOwnProperty.call(obj,id);
const roleTypes=['fun','study','off'];
// Folder IDs stay stable in saved preferences. Resolve display names at render
// time so changing the reader language never renames a user's own collection.
function folderLabel(f,names=cfg.folderNames){
 if(names&&hasRole(names,f.id)){const own=term(names[f.id],80);if(own)return own}
 const id=term(f.sourceId,128);
 if(!id)return f.name;
 if(f.name)return f.name;
 if(hasRole(strings,'folder_'+id))return t('folder_'+id);
 if(/^(?:ik_[a-f0-9]{24}|[a-f0-9]{24,}|[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})$/i.test(id))
   return t('folderUnnamed')+' '+f.number;
 if(!/^[a-z0-9][a-z0-9_-]*$/.test(id))return id;
 const words=id.replace(/[-_]+/g,' ').trim();
 return words.charAt(0).toUpperCase()+words.slice(1);
}
function articleFolder(a){
 if(!a.folder)return '';
 const f=plan.folders.get(plan.remote?a.folder:localGroup(a));
 return f?folderLabel(f):'';
}
function groupHeading(){return t(plan.remote||data.some(a=>a.folder)?'planFolders':'planTopics')}
const DAY_MS=86400000;
function profileFields(s){
 return {learning:s.learning,interval:s.interval,limit:s.limit,keepFavorites:s.keepFavorites,roles:{...s.roles}};
}
const activeProfile=mix=>mix.profiles.find(p=>p.id===mix.active)||mix.profiles[0];
const profileName=p=>p.id==='default'?t('profileDefault'):p.name;
const copyMix=mix=>JSON.parse(JSON.stringify(mix));
function validMix(raw,base,folders){
 const profiles=[],ids=new Set(),names=new Set();
 const source=Array.isArray(raw?.profiles)?raw.profiles:[];
 for(const p of source){
   if(!p||typeof p.id!=='string'||!/^[a-z0-9][a-z0-9_-]{0,31}$/.test(p.id)||ids.has(p.id))continue;
   const name=p.id==='default'?'':term(p.name,40);
   if(name.length>40||/[\p{Cf}\p{Cc}\p{Zl}\p{Zp}]/u.test(name))continue;
   if(p.id!=='default'&&(!name||names.has(name.toLowerCase())))continue;
   const roles=Object.create(null),weights=Object.create(null);
   for(const f of folders.values()){
     const role=p.roles?.[f.id],weight=p.weights?.[f.id];
     roles[f.id]=roleTypes.includes(role)?role:f.kind;
     if(Number.isInteger(weight)&&weight>=0&&weight<=100)weights[f.id]=weight;
   }
   const pins=[...new Set(Array.isArray(p.pins)?p.pins:[])].filter(id=>folders.has(id)).slice(0,8);
   ids.add(p.id);names.add(name.toLowerCase());
   profiles.push({id:p.id,name,weighted:p.weighted===true,weights,pins,roles,learning:p.learning===true,
     interval:Number.isInteger(p.interval)&&p.interval>=1&&p.interval<=50?p.interval:3,
     limit:Number.isInteger(p.limit)&&p.limit>=0&&p.limit<=100?p.limit:0,keepFavorites:p.keepFavorites!==false});
   if(profiles.length===12)break;
 }
 if(!ids.has('default')){
   profiles.unshift({id:'default',name:'',weighted:false,weights:{},pins:[],...profileFields(base)});
   if(profiles.length>12)profiles.pop();
 }
 const snoozed=Object.create(null),now=Date.now();
 let count=0;
 for(const topic of new Set(data.map(a=>a.topic))){
   const until=raw?.snoozed?.[topic];
   if(Number.isSafeInteger(until)&&until>now&&until<=now+31*DAY_MS&&count<100){
     snoozed[topic]=until;count++;
   }
 }
 const mix={active:profiles.some(p=>p.id===raw?.active)?raw.active:'default',profiles,snoozed};
 Object.assign(activeProfile(mix),profileFields(base));
 return mix;
}
function planPayload(settings,mix=plan.mix){
 // Old servers accept exactly six keys. On new ones the global clock is the
 // only setting that does not change when choosing a different profile.
 return plan.extended?{...settings,mix:validMix(mix,settings,plan.folders)}:settings;
}
function pausedTopic(topic,mix=plan.mix){
 return hasRole(mix.snoozed,topic)&&mix.snoozed[topic]>Date.now();
}
const folderWeight=(profile,id)=>hasRole(profile.weights,id)?profile.weights[id]:10;
function roleAllowed(settings,id){
 return settings.roles[id]==='fun'||settings.roles[id]==='study'&&settings.learning;
}
function activeWeight(settings,profile,id){
 return roleAllowed(settings,id)?folderWeight(profile,id):0;
}
function weightTotal(settings,profile){
 let sum=0;
 for(const f of plan.folders.values())if(f.count)sum+=activeWeight(settings,profile,f.id);
 return sum;
}
function weightedOrder(items,p){
 const groups=new Map();
 for(const a of items){
   const id=localGroup(a),weight=activeWeight(plan.settings,p,id);
   if(!weight||!allowedByLimit(a)||pausedTopic(a.topic))continue;
   if(!groups.has(id))groups.set(id,{cards:[],index:0,score:0,weight});
   groups.get(id).cards.push(a);
 }
 // Smooth weighted round robin. Each folder keeps its own ranked order.
 const queues=[...groups.keys()].sort().map(id=>groups.get(id)),result=[];
 while(queues.length){
   let total=0,best=0;
   for(let i=0;i<queues.length;i++){
     const q=queues[i];
     total+=q.weight;q.score+=q.weight;
     if(q.score>queues[best].score)best=i;
   }
   const winner=queues[best];winner.score-=total;
   result.push(winner.cards[winner.index++]);
   if(winner.index===winner.cards.length)queues.splice(best,1);
 }
 return result;
}
function loadCollection(){
 const feed=JSON.parse(api.feed());
 data=feed.articles;
 const remote=serverFeed()&&!cfg.demoPlan;
 const meta=remote?feed.personalization:null;
 const folders=new Map();
 if(remote){
   for(const f of Array.isArray(meta?.folders)?meta.folders:[]){
     if(!f||typeof f.id!=='string'||!/^[a-z0-9][a-z0-9_-]{0,47}$/.test(f.id))continue;
     const name=term(f.alias,128)||(f.name!==f.id?term(f.name,128):'');
     folders.set(f.id,{id:f.id,sourceId:f.id,name,number:folders.size+1,parent:f.parent,kind:f.kind==='study'?'study':'fun',count:0});
   }
   for(const a of data){
     const id=term(a.folder,128);
     if(!id)continue;
     // Older servers only declare the folder on the article itself.
     if(!meta&&!folders.has(id))folders.set(id,{id,sourceId:id,name:'',number:folders.size+1,count:0,kind:'fun'});
     const f=folders.get(id);if(f)f.count++;
   }
 }else for(const a of data){
   const id=localGroup(a);
   if(!folders.has(id))folders.set(id,{id,sourceId:a.folder,name:a.folder?'':a.topic,number:folders.size+1,kind:'study',count:0});
   const group=folders.get(id);
   if(!studyCard(a))group.kind='fun';
   group.count++;
 }
 const raw=(remote?meta?.settings:cfg.localPlan)||{};
 const roles=Object.create(null);
 for(const f of folders.values()){
   const value=raw.roles&&hasRole(raw.roles,f.id)?raw.roles[f.id]:null;
   roles[f.id]=roleTypes.includes(value)?value:f.kind;
 }
 const settings={
   learning:raw.learning===true,
   interval:Number.isInteger(raw.interval)&&raw.interval>=1&&raw.interval<=50?raw.interval:3,
   limit:Number.isInteger(raw.limit)&&raw.limit>=0&&raw.limit<=100?raw.limit:0,
   keepFavorites:raw.keepFavorites!==false,
   time:typeof raw.time==='string'&&/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(raw.time)?raw.time:'03:00',
   roles
 };
 const order=remote&&meta?Array.from(new Set(Array.isArray(meta.order)?meta.order:[])):null;
 const sourceMix=remote?meta?.mix:raw.mix;
 const mix=validMix(sourceMix,settings,folders),extended=!remote||Array.isArray(sourceMix?.profiles);
 plan={remote,legacy:remote&&!meta,settings,folders,order,counts:meta?.counts||{},mix,extended,answers:meta?.answers||{},
   favorites:Array.isArray(meta?.favorites)?new Set(meta.favorites):null,
   zone:term(meta?.timezone,80),updatedAt:safeCount(meta?.updatedAt),nextAt:safeCount(meta?.nextAt)};
 if(!remote)plan.day=planDay();
}
function seenCount(a){
 const m=marks[a.id];
 return Math.max(safeCount(plan.counts[a.id]),safeCount(m?.visits),m?.seen?1:0);
}
// Reading a remote heart must not turn it into a permanent local override.
function isFavorite(a){
 return marks[a.id]?.heart??plan.favorites?.has(a.id)??false;
}
function allowedByLimit(a){
 const s=plan.settings;
 // An ID above the server limit can only have been allowed by the server's
 // current favourite override. A subsequent local removal cancels the override.
 const heart=plan.favorites?isFavorite(a):marks[a.id]?.heart??(plan.remote&&safeCount(plan.counts[a.id])>=s.limit);
 return !s.limit||s.keepFavorites&&heart||seenCount(a)<s.limit;
}
function planDay(){
 // Calendar dates keep the chosen local time through daylight saving changes.
 const today=new Date(), [hour,minute]=plan.settings.time.split(':').map(Number);
 if(today.getHours()*60+today.getMinutes()<hour*60+minute)today.setDate(today.getDate()-1);
 return Math.floor(Date.UTC(today.getFullYear(),today.getMonth(),today.getDate())/86400000);
}
function mixLocal(items){
 const {learning,interval,roles}=plan.settings;
 const profile=activeProfile(plan.mix);
 if(profile.weighted)return weightedOrder(items,profile);
 const regular=[],study=[];
 for(const a of items){
   const role=roles[localGroup(a)];
   if(role==='off'||!allowedByLimit(a)||pausedTopic(a.topic))continue;
   if(role==='study'){if(learning)study.push(a)}
   else regular.push(a);
 }
 if(!study.length)return regular;
 if(!regular.length)return study;
 const result=[];
 let i=0,j=0;
 while(i<regular.length&&j<study.length){
   result.push(...regular.slice(i,i+interval));i+=interval;
   if(i<=regular.length)result.push(study[j++]);
 }
 return result.concat(regular.slice(i));
}
function suggestions(items){
 if(plan.remote){
   if(plan.legacy)return items;
   const byId=new Map(items.map(a=>[a.id,a]));
   const profile=activeProfile(plan.mix);
   return plan.order.map(id=>byId.get(id)).filter(a=>a&&allowedByLimit(a)&&!pausedTopic(a.topic)&&
     (!plan.extended||roleAllowed(plan.settings,folderKey(a))&&(!profile.weighted||folderWeight(profile,folderKey(a))>0)));
 }
 return mixLocal(items);
}
function personalCards(){
 return selection({mode:'personal',topic:'',query:''});
}
function isFeed(){
 return !shelfKey&&!libraryReturn&&mode==='allCards'&&!topic&&!query;
}
function planEmpty(back=false){
 const canEdit=!cfg.invisible&&!plan.legacy;
 const profile=activeProfile(plan.mix);
 const none=profile.weighted&&!weightTotal(plan.settings,profile);
 const key=!data.length?'planNoCards':none?'weightNone':data.some(a=>pausedTopic(a.topic))?'snoozeEmpty':
   plan.settings.limit?'planExhausted':'planExcluded';
 return '<div class="empty planEmpty">'+icon('stack',38)+'<h1>'+t(data.length?'planEmpty':'planNotYet')+
   '</h1><p>'+t(key)+'</p>'+(canEdit?btn(none||key==='snoozeEmpty'?'folderPlan':'editPlan',t(none||key==='snoozeEmpty'?'folderManage':'planEdit'),'primary'):'')+
   btn('fullLibrary',t('planLibrary'),'soft')+
   (back?btn('prev',icon('left',18)+t('backCard'),'soft endBack'):'')+'</div>';
}

function readState(){
 folderEditor=folderReturn=null;folderLast.clear();
 rows=[];shelfKey=shelfTitle=browseFilter='';browseTop=chipsLeft=0;browseLimit=18;rowOffsets.clear();
 libraryReturn=null;visibleList=[];recentSet.clear();
 cfg=JSON.parse(api.status()); lang=cfg.lang||'cs';previousVisit=null;pendingFeed=false;readingFilter=null;
 marks=Object.assign(Object.create(null),JSON.parse(api.marks()));loadCollection();
 feedCursor=plan.remote&&!plan.legacy?'':cfg.last||'';feedTrail=[];lastPlanRefresh=0;
 mode='allCards';topic='';query='';deck=personalCards();
 pos=Math.max(0,deck.findIndex(a=>a.id===feedCursor));
 // Resume the current card without stranding the reader behind new suggestions.
 if(serverFeed()&&pos>0){deck.unshift(deck.splice(pos,1)[0]);pos=0}
 applyStyle();
}
function current(){return deck[pos]}
function mark(a){return marks[a.id]||(marks[a.id]={})}
function save(a){api.mark(a.id,JSON.stringify(mark(a)))}
function textToast(s){
 const el=$('#toast');clearTimeout(toastTimer);el.textContent=s;el.hidden=false;
 toastTimer=setTimeout(()=>el.hidden=true,2300);
}
function notice(key){textToast(t(key))}
function log(kind,tag='',extra={},article=current()){
 if(!cfg.paired||!cfg.metrics)return;
 api.log(JSON.stringify({kind,tag,id:article?article.id:'',position:article?pos+1:0,...extra}));
}
function visible(){return !noteDialog.open && foreground && !document.hidden && page==='home' && current() && (!modal||['detail','quiz'].includes(modal))}
function start(){
 if(!visible()||visit)return;
 const a=current(), now=performance.now();
 if(inFolder())folderLast.set(shelfKey.slice(7),a.id);
 const resume=previousVisit && previousVisit.id===a.id;
 visit={id:a.id,active:now,checkpoint:now,depth:0,total:resume?previousVisit.total:0,action:resume?previousVisit.action:false};
 if(!resume){
   log('visit',mode);
   if(!cfg.invisible){
     const m=mark(a);m.visits=seenCount(a)+1;m.seen=true;save(a);
   }
 }
 if(isFeed()||!shelfKey&&!plan.order&&!cfg.localPlan){
   if(!isFeed())feedTrail=[];
   feedCursor=a.id;
   api.pref('last',a.id);
 }
}
function tick(stop=false){
 if(!visit)return;
 const now=performance.now(), v=visit;
 const elapsed=Math.max(0,Math.round(now-v.checkpoint));
 const active=Math.round(Math.max(0,Math.min(now,v.active+60000)-v.checkpoint));
 if(elapsed || v.depth)log('time','',{visible:elapsed,active,depth:v.depth});
 v.checkpoint=now; v.total+=elapsed;
 if(stop){previousVisit=v;visit=null}
}
function interact(){
 if(!visit)return;
 const now=performance.now(); if(now-visit.active>60000)tick();
 visit.active=now;
}
function lifecycle(value){
 if(foreground===value)return;
 foreground=value;
 if(!value){flushNote();finishTouch('cancel');tick(true);
   const password=$('#config input[name=password]');if(password)password.value='';
 }
 else {start();log('resume','',{},page==='home'?current():null);maybeRefresh();if(page==='settings'&&!modal)refreshPanel()}
}
document.addEventListener('visibilitychange',()=>{if(document.hidden){flushNote();finishTouch('cancel');tick(true)}else start()});
window.addEventListener('pagehide',()=>{flushNote();finishTouch('cancel');tick(true)});
setInterval(()=>{if(visit)tick()},10000);
function depth(){
 const body=$('#sheetBody'); if(!body || !visit || modal!=='detail')return;
 const y=body.scrollTop+body.clientHeight;
 visit.depth=Math.max(visit.depth,Math.min(100,Math.floor(y/Math.max(1,body.scrollHeight)*100)));
}
// A drag exposes one neighbouring card. Only advance() changes the active
// article, updates the reading history or opens a scheduled question.
const scrollMode=()=>page==='home';
const reducedMotion=()=>matchMedia('(prefers-reduced-motion: reduce)').matches;
let motion=null, flingFrame=0, suppressTap=false, lastWheel=-Infinity;
function nextIndex(step){
 let i=pos+step;
 if(step>0&&mode==='due')while(i<deck.length&&!isDue(deck[i]))i++;
 return i;
}
function cancelMotion(){
 cancelAnimationFrame(flingFrame);flingFrame=0;
 if(!motion)return;
 const m=motion;motion=null;
 if(m.animation)m.animation.cancel();
 m.track.style.transform='';
 if(m.preview)m.preview.remove();
}
function moveSlide(dy){
 const track=$('#track');
 if(!track)return;
 const m=motion||(motion={track,height:track.clientHeight,dy:0});
 const step=dy<0?1:-1;
 if(m.step!==step){
   const target=nextIndex(step);
   if(m.preview)m.preview.remove();
   m.preview=null;m.step=step;
   if(target>=0&&target<=deck.length){
     const preview=document.createElement('div');
     preview.className='slide neighbour';
     preview.setAttribute('aria-hidden','true');
     preview.setAttribute('inert','');
     preview.style.transform='translateY('+step*100+'%)';
     preview.innerHTML=slideMarkup(target,true);
     // Older WebViews may not support inert.
     preview.querySelectorAll('button').forEach(b=>{b.tabIndex=-1;b.removeAttribute('data-act')});
     track.appendChild(preview);m.preview=preview;
   }
 }
 m.dy=m.preview?Math.max(-m.height,Math.min(m.height,dy)):Math.tanh(dy/170)*36;
 track.style.transform='translate3d(0,'+m.dy+'px,0)';
}
function settleSlide(commit,by='swipe'){
 const m=motion;
 if(!m)return;
 const step=commit&&m.preview?m.step:0;
 const target=-step*m.height;
 m.finish=()=>{
   if(motion!==m)return;
   cancelMotion();
   if(step)advance(step,by);
 };
 if(reducedMotion()||!m.track.animate||Math.abs(m.dy-target)<2){m.finish();return}
 const duration=step?Math.round(115+115*Math.abs(target-m.dy)/m.height):165;
 m.animation=m.track.animate([{transform:m.track.style.transform},{transform:'translate3d(0,'+target+'px,0)'}],
    {duration,easing:'cubic-bezier(.2,.72,.24,1)',fill:'forwards'});
 m.animation.onfinish=m.finish;
}
function turn(step,by){
 if(!scrollMode()||page!=='home'||modal||!$('#track')){advance(step,by);return}
 if(motion||touch)return;
 if(pos+step<0||pos+step>deck.length)return;
 moveSlide(-step);settleSlide(true,by);
}
function finishTouch(reason){
 if(reason==='cancel')cancelMotion();
 const g=touch;touch=null;
 if(!g)return;
 const held=Math.round((g.movedAt||performance.now())-g.start);
 if(held>=350 && visit && visit.id===g.id)log('hold',reason,{held});
}
// A gesture that started inside a long article never changes cards, even
// if it hits the end at speed. A fresh gesture at the edge turns the page.
function coast(el,velocity){
 if(!el||reducedMotion()||Math.abs(velocity)<.15)return;
 let v=Math.max(-2.8,Math.min(2.8,velocity)),last=performance.now();
 function frame(now){
   const dt=Math.max(1,Math.min(40,now-last));last=now;
   el.scrollTop-=v*dt;v*=Math.exp(-dt/175);
   if(el.isConnected&&Math.abs(v)>.045&&el.scrollTop>0&&el.scrollTop<el.scrollHeight-el.clientHeight-1)
     flingFrame=requestAnimationFrame(frame);
   else flingFrame=0;
 }
 flingFrame=requestAnimationFrame(frame);
}
function dragCard(e){
 const g=touch,dx=e.clientX-g.x,dy=e.clientY-g.y;
 const now=performance.now(),dt=now-g.lastAt;
 if(dt>0){
   const speed=(e.clientY-g.lastY)/dt;
   g.speed=dt>90?speed:g.speed*.28+speed*.72;
   g.lastAt=now;g.lastY=e.clientY;
 }
 if(!g.axis){
   if(Math.hypot(dx,dy)<8)return;
   g.axis=Math.abs(dy)>Math.abs(dx)?'page':'side';
   if(g.axis==='page'&&g.card&&g.scroll&&
      (dy<0?g.top<g.limit-2:g.top>2))g.axis='text';
   suppressTap=true;
   if(main.setPointerCapture && e.type==='pointermove' && main.isConnected){
     try{main.setPointerCapture(e.pointerId)}catch{} // A system gesture may have taken priority.
   }
 }
 if(g.axis==='text')g.card.scrollTop=g.top-dy;
 else if(g.axis==='page')moveSlide(dy);
}
document.addEventListener('pointerdown',e=>{
 interact();
 if(touch){finishTouch('cancel');return}
 if(!e.isPrimary||e.button!==0)return;
 suppressTap=false;
 const scrolling=scrollMode()&&page==='home'&&!modal&&!!e.target.closest('#frame');
 if(motion&&motion.finish&&scrolling)motion.finish();
 else cancelMotion();
 if(!foreground||document.hidden)return;
 if(!scrolling&&(!visit||e.target.closest('button,input,select,a,textarea,nav,header')))return;
 if(scrolling&&(modal||!deck.length))return;
 const region=scrolling?($('#card')||$('#frame .empty')||$('#frame')):e.target.closest('#card,#sheetBody');
 if(!region)return;
 const now=performance.now(),limit=region.scrollHeight-region.clientHeight;
 touch={start:now,x:e.clientX,y:e.clientY,id:current()&&current().id,p:e.pointerId,
   swipe:!modal,scroll:limit>2,scrolling,card:region,top:region.scrollTop,limit,
   lastY:e.clientY,lastAt:now,speed:0};
},{passive:true});
document.addEventListener('pointermove',e=>{
 if(!touch||touch.p!==e.pointerId)return;
 if(!touch.movedAt&&Math.hypot(e.clientX-touch.x,e.clientY-touch.y)>12)touch.movedAt=performance.now();
 if(touch.scrolling)dragCard(e);
},{passive:true});
document.addEventListener('pointercancel',e=>{if(touch&&touch.p===e.pointerId)finishTouch('cancel')},{passive:true});
document.addEventListener('pointerup',e=>{
 const g=touch;
 if(!g||g.p!==e.pointerId)return;
 const dx=e.clientX-g.x,dy=e.clientY-g.y,vertical=Math.abs(dy)>Math.abs(dx);
 if(g.scrolling){
   if(!g.axis||e.clientY!==g.lastY)dragCard(e);
   if(g.axis)e.preventDefault();
   const v=performance.now()-g.lastAt>95?0:g.speed;
   if(g.axis==='text'){finishTouch('release');coast(g.card,v);return}
   if(g.axis==='page'&&motion){
     const flick=Math.abs(v)>.48&&Math.abs(dy)>24&&dy*v>0;
     const far=Math.abs(dy)>=Math.min(126,motion.height*.22);
     const commit=!!motion.preview&&(flick||far)&&!(dy*v<0&&Math.abs(v)>.55);
     finishTouch(commit?(dy<0?'next':'back'):'release');
     settleSlide(commit);return;
   }
 }
 const diff=vertical?dy:dx;
 const step=g.swipe && (!vertical||!g.scroll) && Math.abs(diff)>=55?(diff<0?1:-1):0;
 finishTouch(step===1?'next':step===-1?'back':'release');
 if(step){e.preventDefault();advance(step,'swipe')}
});
main.addEventListener('wheel',e=>{
 if(noteDialog.open||!scrollMode()||modal||page!=='home'||e.ctrlKey||!e.deltaY||Math.abs(e.deltaX)>Math.abs(e.deltaY))return;
 const card=$('#card')||$('#frame .empty'),dy=e.deltaY,now=performance.now(),gap=now-lastWheel;
 lastWheel=now;
 if(card&&(dy>0?card.scrollTop+card.clientHeight<card.scrollHeight-2:card.scrollTop>2))return;
 e.preventDefault();
 if(gap>145&&!motion&&!touch)turn(dy>0?1:-1,'swipe');
},{passive:false});
window.addEventListener('blur',()=>finishTouch('cancel'));
function btn(action,label,cls='',attrs=''){return `<button type="button" class="${cls}" data-act="${action}" ${attrs}>${label}</button>`}
function symbol(action,k,label,cls='',attrs=''){return btn(action,icon(k),cls,`aria-label="${esc(label)}" ${attrs}`)}
function item(key,value){return `<div class="row"><span>${esc(key)}</span><strong>${esc(value)}</strong></div>`}
function appearance(){
 const choices=(key,values,selected)=>`<h3>${t(key)}</h3><div class="seg" role="group" aria-label="${t(key)}">${values.map(v=>btn(key+':'+v,t(v),v===selected?'chosen':'',`aria-pressed="${v===selected}"`)).join('')}</div>`;
 const selected=preference();
 const tile=k=>btn('theme:'+k,
   (k==='system'?icon('phone',20):'<span aria-hidden="true" class="sample '+k+'"><i></i><i></i><i></i></span>')+
   '<span>'+t(k)+'</span>'+icon('check',16),'scheme '+(k===selected?'chosen':''),'aria-pressed="'+(k===selected)+'"');
 return '<h3>'+t('theme')+'</h3><div class="schemes" role="group" aria-label="'+t('theme')+'">'+
    ['studio','desk','dock','system'].map(tile).join('')+'</div>'+
    choices('size',['normal','large','extra'],cfg.size||'normal');
}
// Keep a section reader under the Reading tab until the user chooses the full Feed.
function selectNav(){
 const tab=page==='browse'||(page==='home'&&shelfKey)?'home':page==='home'?'feed':page;
 for(const button of nav.children){
   const active=button.dataset.act==='page:'+tab;
   button.classList.toggle('active',active);
   if(active)button.setAttribute('aria-current','page');
   else button.removeAttribute('aria-current');
 }
}
// Home is a catalogue. Only an explicit choice starts a reading visit.
let rows=[], shelfKey='', shelfTitle='', browseFilter='', browseTop=0, chipsLeft=0, feedCursor='', feedTrail=[];
const rowOffsets=new Map();
function rememberBrowse(){
 if(page!=='browse')return;
 browseTop=main.scrollTop;
 chipsLeft=$('#browseTopics')?.scrollLeft||0;
 for(const strip of main.querySelectorAll('.shelfStrip'))rowOffsets.set(rows[+strip.dataset.index].key,strip.scrollLeft);
}
const shelfTopics=new Map([
   ['curious',['kuriozity','zajimavosti','curiosities','oddities']],
   ['life',['ze zivota','kazdodenni zivot','prakticky zivot','everyday life','life skills']],
   ['relations',['vztahy','mezilidske vztahy','partnerstvi','relationships','komunikace','relationships & communication']]
 ]);
function belongsToShelf(a,key){
 if(key.startsWith('folder/'))return folderKey(a)===key.slice(7);
 if(key.startsWith('topic/'))return a.topic===key.slice(6);
 const names=shelfTopics.get(key);
 // The curated picks, unread and saved selections are snapshots of the row at opening.
 if(!names)return true;
 return names.includes(norm(a.topic.trim()))||
   terms(a.tags,24,64).some(label=>names.includes(norm(label.trim())));
}
function homeRows(){
 const ranked=selection({mode:'personal',topic:'',query:''});
 const groups=[], topics=new Map();
 for(const a of ranked){
   if(!topics.has(a.topic))topics.set(a.topic,[]);
   topics.get(a.topic).push(a);
 }
 const add=(key,title,cards)=>{if(cards.length)groups.push({key,title,cards})};
 const picks=ranked.slice(0,8);
 add('picks',t('forYou'),picks);
 const unread=ranked.filter(a=>!marks[a.id]?.seen);
 const other=unread.filter(a=>!picks.includes(a));
 // In the bundled collection newly added cards are appended. A personal
 // source keeps its own ranking when no publication dates are available.
 if(!cfg.custom)other.reverse();
 add('new',t('freshReads'),other.length?[...other,...unread.filter(a=>picks.includes(a))]:unread);
 const grouped=new Set();
 for(const [key,names] of shelfTopics){
   const cards=ranked.filter(a=>belongsToShelf(a,key));
   for(const topic of topics.keys())if(names.includes(norm(topic.trim())))grouped.add(topic);
   add(key,t(key),cards);
 }
 add('saved',t('saved'),data.filter(isFavorite));
 for(const [topic,cards] of topics)if(!grouped.has(topic))add('topic/'+topic,topic,cards);
 return groups;
}
function shelfCard(a,i,n){
 const minutes=studyCard(a)?1:Math.max(1,Math.ceil((a.body+' '+a.summary).split(/\s+/).length/200));
 const saved=isFavorite(a);
 return btn('shelf:'+i+'.'+n,
   '<span class="poster">'+plate(a)+'<span class="minutes">'+minutes+' min</span>'+
     (saved?'<span class="kept">'+icon('heart',15,true)+'</span>':'')+'</span>'+
   '<span class="shelfTitle">'+prose(front(a))+'</span>'+
   '<span class="byline">'+esc(a.topic)+(a.learning?.level?' · '+t('level')+' '+esc(a.learning.level):'')+'</span>',
   'shelfCard','aria-label="'+esc(front(a)+' · '+a.topic)+'"');
}
function browse(){
 rows=homeRows();
 const selected=rows.findIndex(r=>r.key===browseFilter);
 if(selected<0)browseFilter='';
 const single=selected>=0;
 const chip=(name,i)=>btn('browse:'+i,esc(name),'chip'+(i===selected?' chosen':''),'aria-pressed="'+(i===selected)+'"');
 const drawRow=(r,i)=>{
   const count=single?Math.min(r.cards.length,browseLimit):Math.min(r.cards.length,8);
   return '<section class="shelf'+(i===0&&!single?' feature':'')+'" aria-labelledby="row'+i+'">'+
     '<div class="shelfHead"><h2 id="row'+i+'">'+esc(r.title)+'</h2>'+
     (single?btn('browse:-1',icon('left',16)+t('backToHome'),'allLink'):
       btn('browse:'+i,t('seeShelf')+icon('right',16),'allLink','aria-label="'+esc(t('seeShelf')+' · '+r.title)+'"'))+
     '</div><div class="'+(single?'shelfGrid':'shelfStrip')+'" data-index="'+i+'">'+
     r.cards.slice(0,count).map((a,n)=>shelfCard(a,i,n)).join('')+'</div>'+
     (single&&count<r.cards.length?btn('moreBrowse',t('more'),'soft moreBrowse'):'')+'</section>';
 };
 main.innerHTML='<div id="browseTopics">'+chip(t('browseAll'),-1)+rows.map((r,i)=>['picks','new'].includes(r.key)?'':chip(r.title,i)).join('')+'</div>'+
   (!single&&!rows.some(r=>r.key==='picks')?planEmpty():'')+
   (single?drawRow(rows[selected],selected):rows.slice(0,browseLimit).map(drawRow).join(''))+
   (!single&&rows.length>browseLimit?btn('moreBrowse',t('more'),'soft moreBrowse'):'');
 for(const strip of main.querySelectorAll('.shelfStrip'))strip.scrollLeft=rowOffsets.get(rows[+strip.dataset.index].key)||0;
 $('#browseTopics').scrollLeft=chipsLeft;
 main.scrollTop=browseTop;
}
let browseLimit=18;
main.addEventListener('wheel',e=>{
 if(page!=='browse'||e.ctrlKey||!e.shiftKey||!e.deltaY)return;
 const strip=e.target.closest('.shelfStrip,#browseTopics');
 if(strip){e.preventDefault();strip.scrollLeft+=e.deltaY}
},{passive:false});
function browseGroup(i){
 rememberBrowse();
 if(i>=0&&!rows[i])return;
 browseFilter=rows[i]?.key||'';browseTop=0;browseLimit=18;
 browse();
}
function readShelf(value){
 const [i,n]=value.split('.').map(Number),r=rows[i];
 if(page!=='browse'||!r?.cards[n])return;
 rememberBrowse();
 mode='section';topic='';query='';
 log('filter',r.key,{},null);
 openSelection(n,r.cards.slice(),false,r);
}
function openTab(tab){
 if(tab==='home'){
   if(page==='browse'){browseFilter='';browseTop=chipsLeft=0;rowOffsets.clear();browse();log('menu','home',{},null);return}
   go('browse','home');return;
 }
 if(tab!=='feed'){go(tab);return}
 if(page==='home'&&current()&&!shelfKey&&mode==='allCards'&&!topic&&!query&&!libraryReturn){
   log('menu','feed',{},null);return;
 }
 rememberBrowse();finishTouch('cancel');tick(true);hide(false);
 readingFilter=libraryReturn=null;shelfKey=shelfTitle='';
 mode='allCards';topic='';query='';applyRefresh();
 deck=selection({mode:'personal',topic:'',query:''});
 // Keep the path back through previously opened Feed cards. Rebuild the
 // rest from the current source, dropping entries that are no longer visible.
 const remaining=new Map(deck.map(a=>[a.id,a]));
 const trail=[];
 for(const id of feedTrail.length?feedTrail:[feedCursor]){
   if(remaining.has(id)){trail.push(remaining.get(id));remaining.delete(id)}
 }
 deck=trail.concat([...remaining.values()]);
 pos=Math.max(0,trail.length-1);page='home';log('menu','feed',{},null);render();maybeRefresh();
}
function adjust(key,value){
 cfg[key]=value;api.pref(key,value);applyStyle();
 const wrap=modal?layer:main;
 wrap.querySelectorAll('button[data-act^="'+key+':"]').forEach(b=>{
   const selected=b.dataset.act===key+':'+value;
   b.classList.toggle('chosen',selected);b.setAttribute('aria-pressed',String(selected));
 });
}
// The note has its own dialog so an underlying detail, quiz or scroll position
// stays intact. Only the authenticated host resolves its author.
const noteDialog=document.createElement('dialog');
noteDialog.id='feedbackDialog';
noteDialog.setAttribute('aria-labelledby','noteTitle');
document.body.appendChild(noteDialog);
let activeNote=null, unsentNote=null, sendingNote=null, historyArticle=null, notePending=false, noteTimer=0;
function flushNote(){
 if(noteTimer&&activeNote)persistNote(activeNote);
}
function noteIndicator(pending){
 notePending=!!pending;
 document.querySelectorAll('.mail').forEach(el=>el.classList.toggle('hasDraft',notePending));
}
function noteId(){
 const bytes=crypto.getRandomValues(new Uint8Array(16));
 return Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join('');
}
function noteLine(value){
 return String(value||'').replace(/[\u0000-\u001f\u007f-\u009f\u2028\u2029]/g,' ');
}
function noteContext(){
 const card=modal==='history'?historyArticle:page==='home'?current():null;
 const view=modal==='quiz'&&$('#solution .solution')?'answer':
   ['connect','plan'].includes(modal)?'config':modal||(page==='home'&&!card?'end':'main');
 const origin=page==='browse'?rows.find(r=>r.key===browseFilter)?.title:
   page==='home'&&shelfKey?(inFolder()?t('planFolders'):shelfTitle):page==='library'||page==='home'?
     [mode==='quick'?t('quickTitle'):t(mode),topic,query?t('noteSearch'):''].filter(Boolean).join(' · '):'';
 // Keep search text, configuration, URLs, credentials and article bodies out of the request.
 const label=noteLine(origin).slice(0,128).replace(/[\ud800-\udbff]$/,'');
 return {client:cfg.feedbackClient==='web'?'web':'android',page:page==='home'?'feed':page,
   view,section:label,source:cfg.custom?cfg.type:'starter',articleId:card?.id||'',
   articleTitle:noteLine(card?.title),topic:noteLine(card?.topic),position:card&&page==='home'?pos+1:0};
}
function noteButton(){
 return symbol('feedback','mail',t('noteTitle'),'round mail'+(notePending?' hasDraft':''),'aria-haspopup="dialog"');
}
function noteHost(){
 try{return JSON.parse(api.feedbackDraft())}catch{return {owner:'',draft:null}}
}
function noteStatus(key=''){
 const el=$('#noteStatus');
 if(el){el.textContent=key?t(key):'';el.hidden=!key}
}
function persistNote(note,discard=false){
 clearTimeout(noteTimer);noteTimer=0;
 const draft=discard?null:note.draft;
 noteIndicator(draft?.text.trim());
 if(!note.owner){unsentNote=draft;return true}
 try{if(api.saveFeedback(note.owner,draft?JSON.stringify(draft):''))return true}catch{}
 noteStatus('noteStore');
 return false;
}
function noteBusy(){
 const busy=!!sendingNote && sendingNote.owner===activeNote.owner;
 $('#noteText').readOnly=busy;
 $('#noteCancel').disabled=busy;
 $('#noteSend').textContent=t(busy?'noteBusy':'noteSend');
 $('#noteSend').disabled=busy||!activeNote.owner||!activeNote.draft.text.trim();
}
function openNote(){
 if(noteDialog.open||modal==='connect'&&syncBusy)return;
 finishTouch('cancel');tick(true);
 const {owner,draft}=noteHost();
 if(owner)unsentNote=null;
 const existing=owner?draft:unsentNote;
 const item=existing||{id:noteId(),text:'',openedAt:Date.now(),context:noteContext()};
 activeNote={owner,draft:item};
 const c=item.context;
 const part={answer:'noteAnswer',quiz:'quiz',detail:'noteDetail',why:'why',history:'history',
   topics:'topics',help:'help',format:'appearance',config:'add',confirm:'confirm',end:'done'}[c.view];
 const path=[t(c.page==='browse'?'home':c.page),c.section,part?t(part):''].filter(Boolean).join(' › ');
 const identity=owner?(cfg.feedbackDemo?t('noteDemo'):cfg.account||t('noteAccount')):t('noteOffline');
 noteDialog.innerHTML='<div class="sheetHead"><h2 id="noteTitle">'+t('noteTitle')+'</h2>'+
   '<button type="button" class="round" id="noteClose" aria-label="'+esc(t('noteHide'))+'" title="'+esc(t('noteHide'))+'">'+icon('close')+'</button></div>'+
   '<div class="noteBody"><div class="notePath" id="notePath">'+esc(path)+'</div>'+
   (c.articleTitle?'<div id="noteArticle">'+esc(c.articleTitle)+'</div>':'')+
   '<input id="noteText" type="text" autocomplete="off" maxlength="1000" enterkeyhint="send" autofocus aria-label="'+esc(t('noteText'))+'" aria-describedby="notePath noteAuthor" placeholder="'+esc(t('noteHint'))+'">'+
   '<div class="noteMeta"><span id="noteAuthor">'+esc(identity)+'</span><span id="noteCount"></span></div>'+
   '<p id="noteStatus" role="alert" hidden></p>'+
   '<div class="inline"><button type="button" class="soft" id="noteCancel">'+t('cancel')+'</button>'+
   '<button type="button" class="primary" id="noteSend">'+t('noteSend')+'</button></div></div>';
 const field=$('#noteText');
 field.value=item.text;
 const count=()=>{$('#noteCount').textContent=field.value.length+' / 1000'};
 field.oninput=()=>{
   if(field.readOnly)return;
   noteStatus();
   item.text=noteLine(field.value);
   if(item.text!==field.value)field.value=item.text;
   item.id=noteId();
   count();noteBusy();clearTimeout(noteTimer);
   noteTimer=setTimeout(flushNote,250);
 };
 field.onkeydown=e=>{
   if(e.key==='Enter'&&!e.isComposing&&e.keyCode!==229){e.preventDefault();$('#noteSend').click()}
 };
 $('#noteClose').onclick=()=>closeNote(false);
 $('#noteCancel').onclick=()=>closeNote(true);
 $('#noteSend').onclick=sendNote;
 count();noteBusy();
 if(!existing)persistNote(activeNote);
 if(!owner)noteStatus(cfg.paired?'noteStore':'notePair');
 noteDialog.showModal();
 field.focus({preventScroll:true});field.setSelectionRange(field.value.length,field.value.length);
}
function closeNote(discard,confirmed=false){
 if(!noteDialog.open)return;
 if(!confirmed&&sendingNote?.draft.id!==activeNote.draft.id&&!persistNote(activeNote,discard)){
   if(discard)return;
   notice('noteStore');
 }
 noteDialog.close();
 noteDialog.replaceChildren();
 activeNote=null;
 start();
}
function sendNote(){
 const note=activeNote;
 if(!note||!note.owner||sendingNote||!note.draft.text.trim())return;
 if(!persistNote(note))return;
 sendingNote=note;noteStatus();noteBusy();
 try{
   if(api.sendFeedback(note.owner,JSON.stringify(note.draft)))return;
 }catch{}
 onFeedback(note.draft.id,'ACCOUNT');
}
function onFeedback(id,error){
 const sent=sendingNote;
 if(!sent||sent.draft.id!==id)return;
 sendingNote=null;
 const here=activeNote?.owner===sent.owner&&activeNote.draft.id===id;
 const stored=noteHost();
 if(stored.owner!==sent.owner){if(here){noteBusy();noteStatus('noteDenied')}return}
 if(error){
   const key=({MISSING:'noteVersion',AUTH:'noteDenied',ACCOUNT:'noteDenied',RATE:'noteRate',CONFIG:'noteInvalid',
     LIMIT:'noteInvalid',CONFLICT:'noteConflict',TLS:'TLS',storage:'noteStore'})[error]||'noteRetry';
   if(here){noteBusy();noteStatus(key)}
   else notice(key);
   return;
 }
 if(stored.draft?.id===id&&!persistNote(sent,true)){if(here)noteBusy();return}
 noteIndicator(stored.draft&&stored.draft.id!==id&&stored.draft.text.trim());
 if(here)closeNote(false,true);
 notice(cfg.feedbackDemo?'noteSimulated':'noteSent');
}
noteDialog.addEventListener('cancel',e=>{e.preventDefault();closeNote(false)});
noteDialog.addEventListener('keydown',e=>{
 e.stopPropagation();
 if(e.key==='Escape'){e.preventDefault();closeNote(false)}
});

function render(){
 const host=noteHost();
 if(host.owner)unsentNote=null;
 notePending=!!(host.owner?host.draft:unsentNote)?.text.trim();
 document.documentElement.lang=lang;
 const foldersHere=page==='browse'||page==='home'&&!shelfKey;
 head.innerHTML=`<div class="brand${foldersHere?' compact':''}" aria-label="Install Knowledge the APP">${logo}<b>Install Knowledge</b></div>`+
   (foldersHere?folderShortcut():'')+
   noteButton()+(page==='home'||page==='browse'?symbol('find','search',t('search'),'round')+btn('format','Aa','round format','aria-label="'+t('appearance')+'"')+symbol('help','help',t('help'),'round help'):
    (page==='library'&&cfg.saved&&cfg.custom?symbol('reload','refresh',t('openSource'),'round',syncBusy||statsBusy?'disabled':''):''));
 if(page==='home'&&shelfKey){
   head.querySelector('.brand').outerHTML=btn('backShelf',icon('left',22)+'<span>'+esc(shelfTitle)+'</span>','sectionBack','aria-label="'+esc(t(inFolder()?'folderBack':'backToHome')+' · '+shelfTitle)+'"');
 }
 nav.innerHTML=pages.map(k=>btn('page:'+k,icon(k,22)+'<span>'+t(k)+'</span>')).join('');
 selectNav();
 main.className=page; main.scrollTop=0;
 if(page==='browse')browse();
 else if(page==='home')renderCard();
 else if(page==='library')library();
 else if(page==='settings')settings();
 else stats();
 start();
}
function slideMarkup(index,preview=false){
 const a=deck[index];
 if(!a){
   if(!deck.length&&(isFeed()||mode==='personal'||mode==='quick'))return planEmpty();
   if(isFeed()&&plan.settings.limit&&!personalCards().length)
     return planEmpty(true);
   const review=mode==='due',quick=mode==='quick',next=upcoming(),remaining=review&&data.some(isDue);
   return `<div class="empty">${icon('check',48)}<h1>${t(review&&!remaining?'readyDone':quick?'quickEnd':deck.length?'end':'empty')}</h1>
   ${review&&!remaining&&next?`<p>${t('nextDue')} · ${stamp(next)}</p>`:''}
   ${shelfKey?btn('backShelf',t(inFolder()?'folderBack':'backToHome'),'primary')+(deck.length?btn('again',t('again'),'soft'):''):review?(remaining?btn('filter:due',t('reviewAll'),'primary'):''):quick?btn('quick',t('another'),'primary'):btn('again',t(deck.length?'again':'reset'),'primary')}
   ${deck.length?btn('prev',icon('left',18)+t('backCard'),'soft endBack'):''}${shelfKey?'':btn('page:library',t('library'),'soft')+btn('topics',t('topics'),'soft')}</div>`;
 }
 const flash=studyCard(a);
 const min=flash?1:Math.max(1,Math.ceil((a.body+' '+a.summary).split(/\s+/).length/200));
 const study=learningOf(a),serverReason=recommendation(a)?a.recommendation.reason:'';
 const why=serverReason?btn('why',icon('spark',16)+'<span>'+t('short_'+serverReason)+'</span>','why'):'';
 return `<section class="feedCard" ${preview?'':'id="card" aria-labelledby="cardTitle"'}>
   <div class="hero">${plate(a)}<div class="coverTags">${shelfKey?'<span class="tag">'+esc(a.topic)+'</span>':btn('topics','<span>'+esc(topic||a.topic)+'</span>'+icon('down',16),'tag','aria-label="'+t('selectTopic')+' · '+esc(topic||a.topic)+'"')}${why}</div></div>
   <div class="story">
    <article>
     <div class="meta">${flash?icon('stack',15)+' '+t('studyLabel'):icon('timer',15)+' '+min+' min'}
       ${study?`<i></i><span class="levelDots" aria-hidden="true">${[1,2,3].map(n=>'<b class="'+(n<=study.level?'filled':'')+'"></b>').join('')}</span>${t('level')} ${study.level}`:''}
     </div>
     <h1 ${preview?'':'id="cardTitle"'}>${prose(front(a))}</h1>
     ${flash?'':'<p>'+prose(a.summary)+'</p>'}
     <div class="actions">${flash?btn('turnStudy',t('check')+icon('right',18),'primary'):
       btn('detail',t('read')+icon('right',18),'primary')+
       btn('quiz',icon(isDue(a)?'timer':'stack',18)+t('testNow'),'soft quizBtn'+(isDue(a)?' dueNow':''))}</div>
    </article>
    <aside class="rail" ${preview?'':'id="rail"'}>${railMarkup(a)}</aside>
   </div>
   </section>`;
}
function renderCard(){
 cancelMotion();
 if(touch&&touch.swipe)finishTouch('cancel');
 const quickLeft=$('#feedQuick')?.scrollLeft||0;
 main.innerHTML=feedShortcuts()+`<div id="frame"><div id="track"><div class="slide">${slideMarkup(pos)}</div></div></div>`+
 (current()?`<div class="pager">${symbol('prev','left',t('prev'),'prev',pos===0?'disabled':'')}
    ${btn('next',t(pos===deck.length-1?'done':'next')+icon('right',18),'next')}
   </div>`:'');
 if($('#feedQuick'))$('#feedQuick').scrollLeft=quickLeft;
 $('#quickProfile')?.addEventListener('change',e=>quickProfile(e.target));
 measureCard();
}
function reactionStrip(){
 const m=mark(current());
 const b=(v,k,cl,on)=>btn('rate:'+v,icon(k,20,on),cl+(on?' selected':''),`aria-label="${t(v)}" aria-pressed="${!!on}"`);
 return `<footer id="rateBar" aria-label="${t('rating')}">${b('heart','heart','love',isFavorite(current()))}${['known','novel'].map((name,i)=>`<div class="${name}"><small>${t(name)}</small>${votes.slice(2*i,2*i+2).map(v=>b(v,'thumb',v[1]==='n'?'reverse':'',m.vote===v)).join('')}</div>`).join('')}</footer>`;
}
function railMarkup(a){
 const m=marks[a.id]||{};
 const b=(v,k,cl,on)=>btn('react:'+v,icon(k,22,on),cl+(on?' selected':''),`aria-label="${t(v)}" aria-pressed="${!!on}"`);
 return b('heart','heart','love',isFavorite(a))+
  ['known','novel'].map((name,i)=>`<div class="pair ${name}"><small>${t(name)}</small>${votes.slice(2*i,2*i+2).map(v=>b(v,'thumb',v[1]==='n'?'reverse':'',m.vote===v)).join('')}</div>`).join('');
}
function rail(){
 if(current()&&$('#rail'))$('#rail').innerHTML=railMarkup(current());
}
function react(v){
 const a=current(),m=mark(a);visit&&(visit.action=true);
 if(v==='heart'){m.heart=!isFavorite(a);log('heart',m.heart?'on':'off');notice(m.heart?'like':'unlike')}
 else{m.vote=m.vote===v?'':v;log('vote',m.vote||'undo');notice(m.vote||'undo')}
 const active=document.activeElement&&document.activeElement.dataset.act;
 save(a);rail();
 const bar=$('#rateBar');if(bar)bar.outerHTML=reactionStrip();
 if(active&&/^(react|rate):(kp|kn|np|nn|heart)$/.test(active))$('[data-act="'+active+'"]').focus({preventScroll:true});
}
let pendingFeed=false;
function applyRefresh(){
 if(!pendingFeed||modal)return;
 pendingFeed=false;
 const previous=current()&&current().id;
 if(plan.remote&&!plan.legacy){feedCursor='';feedTrail=[]}
 visibleList=[];
 marks=Object.assign(Object.create(null),JSON.parse(api.marks()));
 loadCollection();
 const filter=readingFilter||{mode,topic,query};
 // A source can move an existing ID between topics or remove its last matching tag.
 // Keep the original reading order while rechecking membership on the updated cards.
 const autoList=filter.mode==='personal'&&!filter.query||filter.mode==='quick'||
   filter.mode==='section'&&shelfKey!=='saved'&&!inFolder()||filter.mode==='allCards'&&!libraryReturn&&!filter.topic&&!filter.query;
 const pool=autoList?personalCards().filter(a=>!filter.topic||a.topic===filter.topic):data;
 const available=filter.mode==='section'?pool.filter(a=>belongsToShelf(a,shelfKey)):pool;
 const ids=new Map(available.map(a=>[a.id,a]));
 const ranked=autoList&&['personal','allCards'].includes(filter.mode);
 const kept=ranked?deck.slice(0,pos+1):deck;
 const prefix=kept.map(a=>ids.get(a.id)).filter(Boolean);
 const listed=new Set(prefix.map(a=>a.id));
 const tail=filter.mode==='quick'||filter.mode==='section'?[]:ranked?available:selection(filter);
 deck=prefix.concat(tail.filter(a=>!listed.has(a.id)));
 const i=deck.findIndex(a=>a.id===previous);
 pos=i>=0?i:Math.min(kept.slice(0,pos).filter(a=>ids.has(a.id)).length,Math.max(0,deck.length-1));
 return !!previous&&!ids.has(previous);
}
function advance(step,by){
 if(modal||page!=='home'||pos+step<0||pos+step>deck.length)return;
 const last=visit; tick(true);
 if(last && last.total<2000 && !last.action && step>0)log('skip',by);
 if(current())log(step>0?'next':'back',by);
 const removed=applyRefresh();
 if(!removed||step<0)pos=Math.max(0,Math.min(deck.length,pos+step));
 if(step>0&&mode==='due')while(current()&&!isDue(current()))pos++;
 if(!current())log('end',mode,{},null);
 renderCard();start();if(current()&&(mode==='due'||mode==='quick'&&isDue(current())))askRecall();
}
let readingFilter;
function go(name,menuTag=name){
 if(page==='home'&&!shelfKey&&!libraryReturn&&mode==='allCards'&&!topic&&!query)
   feedTrail=deck.slice(0,pos+1).map(a=>a.id);
 rememberBrowse();
 finishTouch('cancel');tick(true);hide(false);
 if(page==='library' && name!=='library' && readingFilter){
   ({mode,topic,query}=readingFilter);readingFilter=null;
 }
 if(name==='library' && page!=='library'){
   readingFilter={mode,topic,query};
   if(libraryReturn)({mode,topic,query,shown}=libraryReturn);
   else{mode=mode==='quick'||mode==='section'?'personal':mode;topic='';query='';shown=36}
 }
 applyRefresh();
 const enteringStats=name==='stats'&&page!=='stats';
 log('menu',menuTag,{},null);page=name;
 if(page==='stats'||page==='settings')cfg=JSON.parse(api.status());
 render();
 if(name==='library'&&libraryReturn)main.scrollTop=libraryReturn.scroll;
 if(enteringStats)sendStats();
}
function show(kind,title,html){
 finishTouch('cancel');
 if(!modal)focusBefore=document.activeElement;
 if(!['detail','quiz'].includes(kind))tick(true);
 modal=kind;layer.hidden=false;
 $('#shell').setAttribute('inert','');
 layer.innerHTML=`<section id="sheet" class="${kind}" role="dialog" aria-modal="true" aria-labelledby="modalTitle">
  <div class="sheetHead"><h2 id="modalTitle">${esc(title)}</h2>${noteButton()}${kind==='detail'||kind==='quiz'?btn('inlineFormat','Aa','format','aria-label="'+t('appearance')+'" aria-expanded="false"'):''}${symbol('close','close',t('close'),'round')}</div>
  <div id="sheetBody">${kind==='detail'||kind==='quiz'?'<div id="inlineStyle" hidden>'+appearance()+'</div>':''}${html}</div>${kind==='detail'?reactionStrip():''}</section>`;
 $('#sheetBody').addEventListener('scroll',()=>{interact();depth()},{passive:true});
 $('#sheet [data-act="close"]').focus({preventScroll:true});start();depth();
}
function hide(resume=true){
 if(!modal||modal==='plan'&&planBusy)return;
 folderEditor=null;
 modal='';historyArticle=null;layer.hidden=true;layer.innerHTML='';$('#shell').removeAttribute('inert');
 if(focusBefore && focusBefore.isConnected)focusBefore.focus({preventScroll:true});
 if(resume)start();
}
function goBack(){
 if(noteDialog.open){closeNote(false);return true}
 if(folderEditor?.edit!=null){finishRename(false);return true}
 if(folderEditor?.editProfile!=null||folderEditor?.removing!=null){cancelProfileForm();return true}
 if(motion||touch){finishTouch('cancel');return true}
 if(modal){
   if($('#inlineStyle')&&!$('#inlineStyle').hidden)toggleStyle();
   else hide();
   return true;
 }
 if(page==='browse'){
   if(browseFilter){browseGroup(-1);return true}
   return false;
 }
 if(page==='home'&&inFolder()){backFromFolder();return true}
 if(page==='home'&&libraryReturn){go('library');return true}
 go('browse','home');return true;
}
function toggleStyle(){
 const el=$('#inlineStyle');
 el.hidden=!el.hidden;
 $('[data-act="inlineFormat"]').setAttribute('aria-expanded',String(!el.hidden));
 const body=$('#sheetBody');
 if(!el.hidden){el.dataset.previous=body.scrollTop;body.scrollTop=0}
 else body.scrollTop=Number(el.dataset.previous||0);
}
const skills=['interpret','calculate','diagnose','compare','explain','design'];
const reasons=['mix','discover','interest','advance','practice','review'];
function term(value,limit){
 if(typeof value!=='string'||value.length>limit*2||/[\u0000-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]/.test(value))return '';
 const clean=value.trim();
 return [...clean].length<=limit?clean:'';
}
function terms(values,count,limit){
 if(!Array.isArray(values)||values.length>count)return [];
 return [...new Set(values.map(value=>term(value,limit)).filter(Boolean))];
}
function labels(a){
 return [...new Set([articleFolder(a),...terms(a.tags,24,64)].filter(Boolean))];
}
function learningOf(a){
 const info=a.learning;
 if(!info||typeof info!=='object'||Array.isArray(info)||![1,2,3].includes(info.level)||!skills.includes(info.skill))return null;
 const concepts=terms(info.concepts,3,48),prerequisites=terms(info.prerequisites,3,48),aliases=terms(info.aliases,4,48);
 if(!concepts.length)return null;
 return {level:info.level,skill:info.skill,concepts,prerequisites,aliases};
}
function learningPanel(info){
 if(!info)return '';
 const parts=['concepts','prerequisites','aliases'].filter(k=>info[k].length).map(k=>
   '<dt>'+t(k)+'</dt><dd>'+info[k].map(s=>'<bdi>'+esc(s)+'</bdi>').join(', ')+'</dd>');
 return `<details class="learning"><summary><span>${t('level')} ${info.level}</span>
   <strong>${t('skill_'+info.skill)}</strong>${icon('down',17)}</summary><dl>${parts.join('')}</dl></details>`;
}
function recommendation(a){
 const r=a.recommendation;
 if(!serverFeed()||!r||typeof r!=='object'||Array.isArray(r)||!reasons.includes(r.reason))return '';
 const label=term(r.label,64);
 return `<aside class="reason"><strong>${t('whyCard')}</strong> ${t('reason_'+r.reason)}${label?' <bdi>'+esc(label)+'</bdi>':''}</aside>`;
}
function searchText(a){
 const info=learningOf(a);
 const extra=info?[...info.concepts,...info.prerequisites,...info.aliases]:[];
 return [front(a),...(studyCard(a)?[]:[a.summary,a.body]),a.topic,term(a.folder,128),...labels(a),...extra].join(' ');
}
function detail(){
 const a=current();if(studyCard(a)){askRecall();return}
 if(visit)visit.action=true;log('detail');
 const tags=labels(a),panel=learningPanel(learningOf(a));
 const meta=tags.length?'<div class="labels">'+tags.map(s=>'<span>'+esc(s)+'</span>').join('')+'</div>':'';
 show('detail',a.topic,`<h1>${prose(a.title)}</h1>${panel||meta}${recommendation(a)}<p class="lead">${prose(a.summary)}</p>
 <p class="bodyText">${prose(a.body)}</p>${panel?meta:''}
 ${question(a)}${pauseArticle(a)}${a.sources.length?'<h3>'+t('sources')+'</h3>':''}${a.sources.map((s,i)=>btn('link:'+i,`<span>${esc(s.title)}<small>${esc(new URL(s.url).hostname)}</small></span>${icon('ext',19)}`,'sourceLink')).join('')}`);
}
function askRecall(){
 if(visit)visit.action=true;
 log('question');show('quiz',t('review'),question(current()));
}
function question(a){
 const m=mark(a);
 return `<section class="question"><h3>${t('quiz')}</h3><p>${prose(a.question)}</p><div id="solution">${btn('answer',t('check'),'soft')}</div>
 <small id="dueDate">${m.due&&!isDue(a)?t('scheduled')+' · '+stamp(m.due):''}</small></section>`;
}
function reveal(){
 const a=current();if(!a||!$('#solution')||$('#solution .solution'))return;
 log('answer');
 $('#solution').innerHTML=`<p class="solution" tabindex="-1">${prose(a.answer)}</p>`+
   (mark(a).due>Date.now()?'':`<div class="inline">${btn('grade:no',t('no'),'soft')+btn('grade:yes',t('yes'),'primary')}</div>`);
 $('#solution .solution').focus({preventScroll:true});
 $('#solution').scrollIntoView({block:'nearest'});
}
function grade(yes){
 const a=current(),m=mark(a);if(m.due>Date.now()||!$('#solution .inline'))return;
 m.level=yes?Math.min(5,(m.level||0)+1):0;
 m.due=Date.now()+[1,1,3,7,14,30][m.level]*86400000;save(a);log('recall',yes?'yes':'no');
 $('#solution .inline').remove();
 const due=$('#dueDate');
 due.textContent=t('scheduled')+' · '+stamp(m.due);
 due.setAttribute('role','status');
 const next=mode==='due'?(deck.slice(pos+1).some(isDue)?'reviewNext':'reviewDone'):(pos===deck.length-1?'done':'next');
 due.insertAdjacentHTML('afterend','<div class="answerActions">'+btn('afterGrade',t(next)+icon('right',17),'primary')+btn('returnCard',t('backCard'),'subtle')+'</div>');
 $('.answerActions button').focus({preventScroll:true});
 $('.answerActions').scrollIntoView({block:'nearest'});
 renderCard();
}
function upcoming(items=data){
 const times=items.map(a=>mark(a).due).filter(ts=>ts>Date.now());
 return times.length?Math.min(...times):0;
}
function serverFeed(){return cfg.custom&&cfg.type==='ha'}
function selection(filter={mode,topic,query}){
 const active=filter.mode,q=norm(filter.query.trim());
 const items=data.filter(a=>(!filter.topic||a.topic===filter.topic)&&(!q||norm(searchText(a)).includes(q)));
 if(active==='due')return items.filter(isDue).sort((a,b)=>mark(a).due-mark(b).due);
 if(active==='saved')return items.filter(isFavorite);
 if(active==='newCards')return items.filter(a=>!mark(a).seen);
 if(active!=='personal'||q)return items;
 if(plan.remote)return suggestions(items);
 // Change the starting point among equally ranked cards once per local calendar day.
 if(cfg.localPlan&&items.length)items.push(...items.splice(0,planDay()%items.length));
 const weights=new Map();
 for(const a of data){
   const m=mark(a);
   if(!m.vote&&!m.heart)continue;
   const w=weights.get(a.topic)||{points:0,count:0};
   w.points+=m.heart?2:({kp:1,kn:0,np:1.5,nn:-1}[m.vote]||0);
   w.count++;weights.set(a.topic,w);
 }
 const score=a=>{const w=weights.get(a.topic);return (mark(a).seen?0:5)+(w?w.points/(w.count+2):0)};
 const remaining=new Set(items),sorted=items.slice().sort((a,b)=>score(b)-score(a)),out=[];
 while(sorted.length){
   // Interleave disciplines. Every third slot goes to the first unread original suggestion.
   let choice=out.length%3===2?items.find(a=>!mark(a).seen && remaining.has(a) && a.topic!==out[out.length-1].topic):null;
   if(!choice)choice=sorted.find(a=>!out.length||a.topic!==out[out.length-1].topic)||sorted[0];
   remaining.delete(choice);out.push(choice);sorted.splice(sorted.indexOf(choice),1);
 }
 return suggestions(out);
}
function startQuick(){
 const ranked=personalCards();
 const allowed=new Set(ranked);
 const due=selection({mode:'due',topic:'',query:''}).filter(a=>allowed.has(a));
 const fresh=ranked.filter(a=>!mark(a).seen);
 const prior=ranked.filter(a=>mark(a).seen&&!isDue(a));
 const order=plan.order||cfg.localPlan?ranked:[...new Set([...due.slice(0,1),...fresh,...prior,...due.slice(1)])];
 const pick=order.filter(a=>!recentSet.has(a.id)).concat(order.filter(a=>recentSet.has(a.id))).slice(0,5);
 if(recentSet.size+pick.length>=data.length)recentSet.clear();
 pick.forEach(a=>recentSet.add(a.id));
 openSelection(0,pick,true);
}
function filters(){
 return ['allCards','personal','saved','newCards','due'].map(k=>btn('filter:'+k,t(k)+(k==='due'&&data.some(isDue)?' · '+data.filter(isDue).length:''),'chip '+(mode===k?'chosen':''),'aria-pressed="'+(mode===k)+'"')).join('');
}
function topics(){
 const topics=[...new Set(data.map(a=>a.topic))];
 show('topics',t('selectTopic'),(page==='home'?pauseArticle(current()):'')+`<div class="chips">${filters()}</div>`+['',...topics].map((s,i)=>btn('topic:'+i,`<span>${esc(s||t('all'))}</span><b>${s?data.filter(a=>a.topic===s).length:data.length}</b>`,'topicRow '+(topic===s?'chosen':''),'aria-pressed="'+(topic===s)+'"')).join(''));
 log('menu','topics',{},null);
}
function library(){
 const shortcut=folderShortcut();
 main.innerHTML=`<div class="pad"><div class="libraryTitle"><h1>${t('library')}</h1>${shortcut}</div>
 <label class="search">${icon('search',20)}<input type="search" id="q" placeholder="${t('search')}" aria-label="${t('search')}" value="${esc(query)}"></label>
 <div class="chips">${filters()}</div><div id="shortcuts"></div><div class="listHead">${btn('topics','<span>'+esc(topic||t('all'))+'</span>'+icon('down',16),'subtle')}<small id="count" role="status"></small></div><div id="list"></div></div>`;
 $('#q').addEventListener('input',e=>{query=e.target.value;list(36)});
 $('#q').addEventListener('change',()=>log('search',query?'query':'clear',{},null));
 list(shown);
}
function list(limit=36){
 const items=selection();
 shown=limit;visibleList=items.slice(0,limit);
 const next=upcoming(),ready=data.filter(isDue).length;
 const quick=!topic&&!query&&['allCards','personal'].includes(mode);
 const n=quick?Math.min(5,mode==='personal'?items.length:personalCards().length):0;
 const intro=$('#shortcuts');
 intro.innerHTML=n?
    btn('quick',`<span class="miniStack">${icon('stack',27)}</span><span><b>${t('quickTitle')}</b><small>${t('quick')} · ${n} ${t(n===1?'cardOne':n<5?'cardFew':'cardMany')}</small></span>${icon('right',21)}`,'quick'):'';
 $('#count').textContent=t('results')+' · '+items.length;
 if(!items.length&&mode==='personal'&&!topic&&!query){$('#list').innerHTML=planEmpty();return}
 const empty=mode==='due'&&!query&&!topic&&!ready?(next?`<b>${t('readyDone')}</b><br>${t('nextDue')} · ${stamp(next)}`:t('emptyDue')):t('noMatches');
 $('#list').innerHTML=(mode==='personal'?'<p class="hint">'+(serverFeed()?t('rankedHint'):t('personalHint'))+'</p>':'')+(visibleList.map((a,i)=>{
   const m=mark(a),info=learningOf(a),label=isDue(a)?t('reviewReady'):m.due?stamp(m.due):info?t('level')+' '+info.level:'';
   const folder=articleFolder(a);
   const meta=[a.topic,label,folder!==a.topic?folder:''].filter(Boolean).map(s=>'<bdi>'+esc(s)+'</bdi>').join(' · ');
   return btn('open:'+i,`<div class="mini">${plate(a)}</div><span><small>${meta}</small><b>${prose(front(a))}</b></span>${isFavorite(a)?icon('heart',17,true):''}`,'entry');
 }).join('')||`<p class="none">${empty}</p>${btn('reset',t('reset'),'soft')}`)+(items.length>limit?btn('more:'+(limit+36),t('more'),'soft'):'');
}
function openSelection(i,items=selection(),quick=false,shelf=null){
 shelfKey=shelf?.key||'';shelfTitle=shelf?.title||'';
 if(page==='library')libraryReturn={mode,topic,query,shown,scroll:main.scrollTop};
 else if(!quick)libraryReturn=null;
 tick(true);previousVisit=null;hide(false);readingFilter=null;
 if(quick){mode='quick';topic='';query=''}
 deck=items;pos=i;page='home';
 log('select',mode);render();
 if(current()&&(mode==='due'||quick&&isDue(current())))askRecall();
}
function openListed(i){
 const a=visibleList[i];if(!a)return;
 const items=selection(),index=items.findIndex(b=>b.id===a.id);
 if(index<0){list(shown);return}
 openSelection(index,items);
}

let report;
function refreshPanel(){
 const scroll=main.scrollTop;
 cfg=JSON.parse(api.status());
 if(page==='stats')stats();
 if(page==='settings')settings();
 main.scrollTop=scroll;
}
function sendStats(action='pullStats'){
 if(!cfg.paired||statsBusy||syncBusy)return;
 statsBusy=true;statsError='';refreshPanel();
 api[action]();
}
function sessionEnded(){
 planBusy=false;planDraft=null;
 if(JSON.parse(api.status()).paired)return;
 // Do not save an editor or visit under the following reader's identity.
 clearTimeout(noteTimer);noteTimer=0;activeNote=sendingNote=unsentNote=null;notePending=false;
 if(noteDialog.open){noteDialog.close();noteDialog.replaceChildren()}
 finishTouch('cancel');cancelMotion();visit=previousVisit=null;hide(false);
 report=historyArticle=null;statsError=syncError=confirmAction='';
 statsBusy=erasePending=false;
 if(page==='home')page='browse';
 readState();render();notice('expired');
}
function resetDeniedFeed(error){
 if(error!=='AUTH')return false;
 const next=JSON.parse(api.status());
 if(cfg.paired&&!next.paired){sessionEnded();return true}
 if(cfg.type!=='ha')return false;
 // A rejected new credential leaves the current, authorised source intact.
 if(next.saved&&next.type==='ha'&&(!cfg.custom||next.custom))return false;
 if(noteDialog.open)closeNote(false);
 finishTouch('cancel');visit=null;hide(false);readState();report=null;
 render();notice('AUTH');return true;
}
function onStats(error){
 const erasing=erasePending;erasePending=false;
 statsBusy=false;statsError=error||'';
 if(resetDeniedFeed(error)){if(erasing)notice('ERASE');return}
 refreshPanel();
 if(error&&page!=='stats'&&page!=='settings')notice(error);
}
function progressPanel(){
 const seen=data.filter(a=>mark(a).seen).length;
 const count=data.filter(isDue).length,next=upcoming();
 const numbers=[['visited',seen],['rated',data.filter(a=>mark(a).vote).length],['saved',data.filter(isFavorite).length]];
 return `<section class="local"><div class="listHead"><strong>${t('localProgress')}</strong><small>${seen} / ${data.length}</small></div>
 <div class="progress"><i style="width:${100*seen/Math.max(1,data.length)}%"></i></div>
 <div class="numbers">${numbers.map(([k,n])=>`<div><b>${n}</b><small>${t(k)}</small></div>`).join('')}</div>
 ${count?btn('reviewNow',icon('timer',18)+t('reviewAll')+' · '+count+icon('right',17),'primary'):next?`<small>${t('nextDue')} · ${stamp(next)}</small>`:''}</section>`;
}
function metricRow([key,value]){
 if(key!=='recalls')return item(t(key),value);
 const [right,total]=value;
 if(!Number.isSafeInteger(total)||!Number.isSafeInteger(right)||total<=0||right<0||right>total)return item(t(key),'—');
 const rate=Math.round(100*right/total)+(lang==='cs'?' %':'%');
 return `<div class="row"><span>${t(key)}<br><small>${t('correctCount')} ${right} · ${t('incorrectCount')} ${total-right}</small></span><strong>${rate}</strong></div>`;
}
function stats(){
 const top='<div class="pad"><h1>'+t('stats')+'</h1>'+progressPanel()+accountPanel(false);
 if(!cfg.paired){report=null;main.innerHTML=top+'</div>';return}
 report=JSON.parse(api.summary()||'{}')||{};
 report.rows=Object.assign(Object.create(null),report.rows);
 const entries=Object.entries(report.rows), sum=k=>entries.reduce((n,[,r])=>n+(r[k]||0),0);
 const views=sum('visits'), returns=entries.reduce((n,[,r])=>n+Math.max(0,r.visits-1),0);
 const pairs=[['visits',views],['returns',returns],['visible',duration(sum('visible'))],['active',duration(sum('active'))],['held',duration(sum('held'))],['ready',sum('ready')+' / '+sum('holds')],['readyTime',duration(sum('readyTime'))],['skips',sum('skips')],['sourcesHit',sum('sources')],['recalls',[sum('correct'),sum('attempts')]],['sessions',report.sessions||0],['days',report.days||0]];
 main.innerHTML=top+`<p>${t('period')} · ${cfg.custom?t(cfg.type):t('starter')}</p>
 <div class="tiles">${pairs.slice(0,6).map(([k,v])=>`<div><small>${t(k)}</small><b>${v}</b></div>`).join('')}</div>
 ${pairs.slice(6).map(metricRow).join('')}<p class="hint">${t('metricHelp')}</p>
 <h3>${t('byCard')}</h3>${data.filter(a=>report.rows[a.id]).sort((a,b)=>report.rows[b.id].last-report.rows[a.id].last).map(a=>btn('history:'+data.indexOf(a),`<span>${prose(front(a))}</span><b>${duration(report.rows[a.id].active)}</b>`,'topicRow')).join('')||'<p>'+t('empty')+'</p>'}
 <h3>${t('menus')}</h3>${(report.menus||[]).map(([,key,n])=>item(key.startsWith('topic/')?key.slice(6):t(key),n)).join('')}</div>`;
}
function historyCard(a){
 historyArticle=a;
 const r=report.rows[a.id],m=mark(a);
 show('history',t('history'),`<h2>${prose(front(a))}</h2>${m.vote?'<p>'+t(m.vote)+'</p>':''}`+
 [['visits',r.visits],['returns',Math.max(0,r.visits-1)],['visible',duration(r.visible)],['active',duration(r.active)],['held',duration(r.held)],['ready',r.ready+' / '+r.holds],['readyTime',duration(r.readyTime)],['depth',r.depth+' %'],['skips',r.skips],['sourcesHit',r.sources],['recalls',[r.correct,r.attempts]]].map(metricRow).join(''));
}
function mixDescription(s){
 if(activeProfile(plan.mix).weighted)return t('weightHint');
 if(!s.learning)return t('planStudyOff');
 const roles=Object.values(s.roles);
 if(!roles.includes('study'))return t('planAssign');
 if(!roles.includes('fun'))return t('planStudyOnly');
 return t(s.interval===1?'planOne':s.interval<5?'planFew':'planRatio').replace('{n}',s.interval);
}
function planPanel(){
 if(plan.legacy)return '';
 const s=plan.settings;
 const text=s.limit?t('planLimitValue').replace('{n}',s.limit):t('planUnlimited');
 return '<h3>'+t('planTitle')+'</h3><section class="box feedSetup">'+
   btn('editPlan','<span><b>'+t(cfg.invisible?'planPreview':'planEdit')+'</b><small>'+esc(mixDescription(s))+
     '</small></span>'+icon('right',19),'topicRow')+
   '<p class="hint">'+esc(text)+' · '+esc(s.time)+(plan.zone?' · '+esc(plan.zone):'')+'</p></section>';
}
function planSwitch(k,title,checked){
 return btn('planToggle:'+k,'<span>'+t(title)+'</span><i></i>','toggle',
   'role="switch" aria-checked="'+checked+'"');
}
function options(start,end,value){
 let out='';
 for(let i=start;i<=end;i++)out+='<option value="'+i+'"'+(i===value?' selected':'')+'>'+i+'</option>';
 return out;
}
function planInputs(){
 const s=planDraft;
 const folders=[...plan.folders.values()];
 const choices=folders.map((f,i)=>{
   const path=[folderLabel(f)],seen=new Set([f.id]);
   for(let p=plan.folders.get(f.parent);p&&!seen.has(p.id);p=plan.folders.get(p.parent)){
     seen.add(p.id);path.unshift(folderLabel(p));
   }
   const name=path.join(' / ');
   return '<label class="planLine"><span>'+esc(name)+' <small>('+f.count+')</small></span>'+
     '<select data-folder="'+i+'">'+roleTypes.map(role=>'<option value="'+role+'"'+
       (role===s.roles[f.id]?' selected':'')+'>'+t('role_'+role)+'</option>').join('')+'</select></label>';
 }).join('');
 const groups='<h3>'+groupHeading()+'</h3><p class="hint">'+t('planRoles')+'</p>'+choices;
 const place=plan.remote?t('planAccount'):t('planDevice');
 const zone=plan.zone||t('planLocalTime');
 return '<p class="hint">'+(cfg.invisible?t('planReadonly'):place)+'</p>'+
  planSwitch('learning','planLearn',s.learning)+
  '<label class="planLine"><span>'+t('planInterval')+'</span><select id="planInterval">'+options(1,50,s.interval)+'</select></label>'+
  '<p id="planMix" class="hint" aria-live="polite"></p>'+
  '<h3>'+t('planViews')+'</h3>'+
  '<label class="planLine"><span>'+t('planLimit')+'</span><select id="planLimit"><option value="0">'+t('planUnlimited')+'</option>'+options(1,100,s.limit)+'</select></label>'+
  planSwitch('keepFavorites','planHearts',s.keepFavorites)+
  '<p class="hint">'+t('planManual')+'</p>'+
  '<label class="planLine"><span>'+t('planTime')+'</span><input id="planTime" type="time" required value="'+s.time+'"></label>'+
  '<p class="hint">'+esc(zone)+' · '+t(plan.remote?'planDaily':'planLocalDaily')+'</p>'+
  groups+
  '<p id="planError" class="error" role="alert"></p>';
}
function refreshPlanControls(){
 const s=planDraft;
 const lock=cfg.invisible||planBusy;
 for(const node of layer.querySelectorAll('button,input,select')){
   node.disabled=planBusy||lock&&node.dataset.act!=='close'||
     (!s.learning||activeProfile(plan.mix).weighted)&&node.id==='planInterval'||!s.limit&&node.dataset.act==='planToggle:keepFavorites';
 }
 for(const key of ['learning','keepFavorites'])
   layer.querySelector('[data-act="planToggle:'+key+'"]').setAttribute('aria-checked',String(s[key]));
 $('#planMix').textContent=mixDescription(s);
 const send=layer.querySelector('[data-act="savePlan"]');
 if(send)send.textContent=t(planBusy?'planSaving':'planSave');
}
function openPlan(){
 if(planBusy||syncBusy||statsBusy||plan.legacy){notice('planBusy');return}
 planDraft={...plan.settings,roles:Object.assign(Object.create(null),plan.settings.roles)};
 show('plan',t('planTitle'),planInputs());
 if(!cfg.invisible)$('#sheet').insertAdjacentHTML('beforeend','<footer class="planFoot">'+
   btn('close',t('cancel'),'soft')+btn('savePlan',t('planSave'),'primary')+'</footer>');
 const groups=[...plan.folders.keys()];
 $('#sheetBody').addEventListener('change',e=>{
   if(planBusy||cfg.invisible)return;
   const node=e.target;
   if(node.id==='planTime')planDraft.time=node.value;
   else if(node.id==='planInterval')planDraft.interval=Number(node.value);
   else if(node.id==='planLimit')planDraft.limit=Number(node.value);
   else if(node.dataset.folder!==undefined)planDraft.roles[groups[Number(node.dataset.folder)]]=node.value;
   refreshPlanControls();
 });
 refreshPlanControls();
}
function savePlan(){
 if(modal!=='plan'||cfg.invisible||planBusy||!$('#planTime').reportValidity())return;
 planDraft.time=$('#planTime').value;
 planBusy=true;$('#planError').textContent='';refreshPlanControls();
 try{api.savePlan(JSON.stringify(planPayload(planDraft)))}
 catch{onPlanSaved('SERVER')}
}
// The folder picker is independent of the suggestion queue. A reader may
// always open a permitted folder manually, including one skipped by the Feed.
let folderEditor=null,folderReturn=null;
const folderLast=new Map();
const inFolder=()=>shelfKey.startsWith('folder/');
const folderKey=a=>plan.remote?a.folder:localGroup(a);
function folderShortcut(){
 return btn('folderPlan',icon('folder',19)+'<span>'+t('planFolders')+'</span>','folderPlan',
   'aria-haspopup="dialog" aria-label="'+esc(t('folderManage'))+'"');
}
function folderTree(){
 const entries=[...plan.folders.values()],children=new Map(),ordered=[],seen=new Set();
 for(const f of entries){
   if(!children.has(f.parent))children.set(f.parent,[]);
   children.get(f.parent).push(f);
 }
 function add(root){
   const queue=[[root,[]]];
   while(queue.length){
     const [f,path]=queue.pop();
     if(seen.has(f.id))continue;
     seen.add(f.id);ordered.push({f,path});
     const nested=children.get(f.id)||[];
     for(let i=nested.length-1;i>=0;i--)queue.push([nested[i],[...path,f]]);
   }
 }
 for(const f of entries)if(!plan.folders.has(f.parent))add(f);
 for(const f of entries)if(!seen.has(f.id))add(f);
 return ordered;
}
function profileChoice(p,i,active,canEdit){
 const name=profileName(p);
 const mode=p.weighted?t('mixWeighted'):p.learning?t('profileInterval').replace('{n}',p.interval):t('role_fun');
 const title='<span><bdi>'+esc(name)+'</bdi><small>'+esc(mode)+'</small></span>';
 const choose=canEdit?btn('useProfile:'+i,(active?icon('check',18):'<i></i>')+title,'profilePick',
   'aria-pressed="'+active+'" aria-label="'+esc(t('profileApply')+' · '+name)+'"'):'<div class="profilePick">'+title+'</div>';
 const tools=canEdit&&p.id!=='default'?symbol('renameProfile:'+i,'pen',t('profileRename')+' · '+name,'folderPen')+
   symbol('deleteProfile:'+i,'trash',t('profileDelete')+' · '+name,'folderPen'):'';
 return '<div class="profileRow'+(active?' current':'')+'">'+choose+tools+'</div>';
}
function profilesPanel(){
 const e=folderEditor,profiles=e.mix.profiles;
 if(e.removing!=null){
   const f=profiles[e.removing];
   return '<div class="profileForm"><p>'+esc(t('profileConfirm').replace('{name}',profileName(f)))+'</p><div class="inline">'+
     btn('cancelProfile',t('cancel'),'soft')+btn('confirmDeleteProfile',t('profileDeleteAction'),'primary')+'</div></div>';
 }
 if(e.editProfile!=null){
   const creating=e.editProfile<0,name=creating?'':profiles[e.editProfile].name;
   return '<div class="profileForm"><label class="field">'+t('profileName')+
     '<input type="text" id="profileName" autocomplete="off" dir="auto" maxlength="40" value="'+esc(name)+'"></label>'+
     '<p id="profileError" class="error" role="alert"></p><div class="inline">'+btn('cancelProfile',t('cancel'),'soft')+
     btn('saveProfileName',t(creating?'profileMake':'folderDone'),'primary')+'</div></div>';
 }
 return profiles.map((p,i)=>profileChoice(p,i,p.id===e.mix.active,e.write)).join('')+
   (e.write?(profiles.length<12?btn('newProfile',icon('plus',17)+t('profileNew'),'soft newProfile'):'<p class="hint">'+t('profileLimit')+'</p>')+
   '<p class="hint">'+t('profileChanged')+'</p>':'')+'<p class="hint">'+t('profileHelp')+'</p>';
}
function openProfileForm(index,remove=false){
 const e=folderEditor;
 if(!e?.write||planBusy||!plan.extended||index>=0&&e.mix.profiles[index]?.id==='default')return;
 if(remove)e.removing=index;
 else e.editProfile=index;
 displayFolderTab('profiles');
 if(!remove){$('#profileName').focus();$('#profileName').select()}
}
function cancelProfileForm(){
 const e=folderEditor;
 e.editProfile=e.removing=null;
 displayFolderTab('profiles');
}
function useProfile(i,storePrevious=true){
 const e=folderEditor,mix=e.mix,p=mix.profiles[i];
 if(!e.write||planBusy||!p||mix.active===p.id)return;
 if(storePrevious)Object.assign(activeProfile(mix),profileFields(planDraft));
 mix.active=p.id;
 e.before=copyMix(p);
 Object.assign(planDraft,profileFields(p));
 folderList();
 displayFolderTab('profiles');
}
function saveProfileName(){
 const e=folderEditor,i=e?.editProfile;
 if(!e?.write||planBusy||i==null)return;
 const raw=$('#profileName').value,name=term(raw,40),profiles=e.mix.profiles;
 const key=s=>s.normalize('NFKC').replace(/\s+/gu,' ').trim().toLowerCase();
 if(!name||name.length>40||/[\p{Cf}\p{Cc}\p{Zl}\p{Zp}]/u.test(raw)||['default','výchozí'].includes(key(name))||
   profiles.some((p,n)=>i!==n&&key(p.name)===key(name))){
   $('#profileError').textContent=t('profileInvalid');return;
 }
 if(i<0){
   if(profiles.length>=12)return;
   let id=1;
   while(profiles.some(p=>p.id==='profile-'+id))id++;
   const p={...copyMix(activeProfile(e.mix)),...profileFields(planDraft),id:'profile-'+id,name};
   // Save as a copy. Edits made in this panel must not overwrite the source profile.
   const old=activeProfile(e.mix);
   Object.assign(old,e.before,{name:old.name});
   profiles.push(p);e.editProfile=null;
   useProfile(profiles.length-1,false);
 }else{
   profiles[i].name=name;
   cancelProfileForm();
 }
}
function deleteProfile(){
 const e=folderEditor;
 if(!e?.write||planBusy||e.removing==null)return;
 const rows=e.mix.profiles,p=rows[e.removing];
 if(!p||p.id==='default')return;
 rows.splice(e.removing,1);e.removing=null;
 if(p.id===e.mix.active)useProfile(rows.findIndex(p=>p.id==='default'),false);
 else displayFolderTab('profiles');
}
function pinFolder(i){
 const e=folderEditor;
 if(!e?.write||!plan.extended||planBusy)return;
 const f=e.rows[i].f,pins=activeProfile(e.mix).pins,index=pins.indexOf(f.id);
 if(index>=0)pins.splice(index,1);
 else if(pins.length>=8){$('#planError').textContent=t('pinLimit');return}
 else pins.push(f.id);
 $('#planError').textContent='';
 const trigger=$('[data-act="pinFolder:'+i+'"]');
 trigger.setAttribute('aria-pressed',String(index<0));
 trigger.setAttribute('aria-label',t(index<0?'unpinFolder':'pinFolder')+' · '+folderLabel(f,e.names));
 folderButtons();
}
function feedShortcuts(){
 if(!plan.extended||!isFeed())return '';
 const {profiles}=plan.mix,{pins}=activeProfile(plan.mix);
 const entries=pins.map((id,i)=>{
   const f=plan.folders.get(id);
   if(!f)return '';
   const name=folderLabel(f);
   return btn('openPin:'+i,icon('pin',15)+'<bdi>'+esc(name)+'</bdi>','openPin',
     'aria-label="'+esc(t('pinOpen')+' · '+name)+'"'+(f.count?'':' disabled'));
 }).join('');
 const selector=profiles.length>1&&!cfg.invisible?'<label class="quickSelect">'+
   '<select id="quickProfile" aria-label="'+t('profileActive')+'">'+profiles.map(p=>
     '<option value="'+esc(p.id)+'"'+(p.id===plan.mix.active?' selected':'')+'>'+esc(profileName(p))+'</option>').join('')+
   '</select>'+icon('down',15)+'</label>':'';
 return entries||selector?'<div id="feedQuick">'+selector+entries+'</div>':'';
}
function quickProfile(node){
 const id=node.value;
 node.value=plan.mix.active;
 if(id===plan.mix.active||cfg.invisible||!plan.extended)return;
 const index=plan.mix.profiles.findIndex(p=>p.id===id);
 if(index<0||!openFolders())return;
 useProfile(index);saveFolders();
}
function quickPin(i){
 const f=plan.folders.get(activeProfile(plan.mix).pins[i]);
 if(page==='home'&&isFeed()&&f?.count)enterFolder(f);
}
function weightEditor(f,i,profile){
 const value=folderWeight(profile,f.id);
 return '<div class="weightLine" data-weight-row="'+i+'">'+
   '<label><span>'+t('weightLabel')+'</span><input type="number" inputmode="numeric" min="0" max="100" step="1" '+
   'aria-label="'+esc(t('weightLabel')+' · '+folderLabel(f,folderEditor.names))+'" data-weight="'+i+'" value="'+value+'"></label>'+
   '<input type="range" min="0" max="100" step="1" data-slide="'+i+'" value="'+value+'" aria-label="'+
   esc(t('weightLabel')+' · '+folderLabel(f,folderEditor.names))+'"><output aria-label="'+t('weightPercent')+'"></output></div>';
}
function refreshWeights(){
 const e=folderEditor,profile=activeProfile(e.mix);
 const modes=$('#mixToggle');
 if(!modes)return;
 for(const b of modes.querySelectorAll('button'))b.setAttribute('aria-pressed',String((b.dataset.act==='mixWeighted')===profile.weighted));
 const sum=weightTotal(planDraft,profile);
 const number=e.percent||(e.percent=new Intl.NumberFormat(lang==='cs'?'cs-CZ':'en-GB',{maximumFractionDigits:1}));
 $('#mixHelp').textContent=profile.weighted?t(sum?'weightHint':'weightNone'):'';
 for(const row of $('#folderRows').querySelectorAll('[data-weight-row]')){
   const f=e.rows[Number(row.dataset.weightRow)].f;
   const amount=f.count?activeWeight(planDraft,profile,f.id):0;
   const share=sum?100*amount/sum:0;
   row.querySelector('output').textContent=number.format(share)+
     (lang==='cs'?' %':'%');
   row.classList.toggle('inactive',amount===0);
 }
}
function adjustWeight(node,commit=false){
 const e=folderEditor;
 if(!e?.write||planBusy||!plan.extended)return;
 const index=Number(node.dataset.weight??node.dataset.slide);
 const f=e.rows[index].f,profile=activeProfile(e.mix);
 if(!commit&&node.value==='')return;
 const value=node.value===''?folderWeight(profile,f.id):Math.min(100,Math.max(0,Math.round(Number(node.value))));
 if(!Number.isFinite(value))return;
 profile.weights[f.id]=value;
 for(const input of node.closest('.weightLine').querySelectorAll('input')){
   if(input!==node||commit||Number(node.value)!==value)input.value=value;
 }
 folderButtons(true);
}
function chooseWeightMode(weighted){
 const e=folderEditor;
 if(!e?.write||!plan.extended||planBusy)return;
 activeProfile(e.mix).weighted=weighted;
 folderList();
}
function pauseButtons(topic,index,mix){
 const paused=pausedTopic(topic,mix),action=index==null?'snoozeCurrent:':'snooze:'+index+'.';
 const until=paused?'<small>'+esc(t('snoozeUntil').replace('{date}',stamp(mix.snoozed[topic])))+'</small>':'';
 return until+'<div class="pauseButtons">'+(paused?btn(action+'0',t('snoozeResume'),'soft'):
   btn(action+'7',t('snoozeWeek'),'soft')+btn(action+'30',t('snoozeMonth'),'soft'))+'</div>';
}
function pauseArticle(a){
 if(!a||cfg.invisible||!plan.extended)return '';
 return '<div class="pauseArticle"><span>'+icon('timer',17)+t('snoozeTitle')+' · <bdi>'+esc(a.topic)+'</bdi></span>'+
   pauseButtons(a.topic,null,plan.mix)+'</div>';
}
function topicRows(){
 const e=folderEditor,q=norm($('#pauseSearch').value.trim());
 const items=e.topics.map((topic,i)=>({topic,i,paused:pausedTopic(topic,e.mix)})).filter(r=>norm(r.topic).includes(q));
 items.sort((a,b)=>Number(b.paused)-Number(a.paused));
 $('#pauseList').innerHTML=items.map(({topic,i,paused})=>
   '<div class="topicPause"><strong>'+esc(topic)+'</strong>'+(e.write?pauseButtons(topic,i,e.mix):
     paused?'<small>'+esc(t('snoozeUntil').replace('{date}',stamp(e.mix.snoozed[topic])))+'</small>':'')+'</div>').join('')||
   '<p class="none">'+t('noMatches')+'</p>';
}
function setSnooze(i,days){
 const e=folderEditor;
 if(!e?.write||planBusy||!plan.extended||![0,7,30].includes(days)||!e.topics[i])return;
 const topic=e.topics[i],pauses=e.mix.snoozed;
 for(const key of Object.keys(pauses))if(pauses[key]<=Date.now())delete pauses[key];
 if(days&&!hasRole(pauses,topic)&&Object.keys(pauses).length>=100){$('#planError').textContent=t('snoozeLimit');return}
 if(!days)delete pauses[topic];
 else Object.defineProperty(pauses,topic,{value:Date.now()+days*DAY_MS,enumerable:true,writable:true,configurable:true});
 $('#planError').textContent='';
 topicRows();folderButtons();return true;
}
function pauseCurrent(days){
 const a=current();
 if(!a||cfg.invisible||!plan.extended||!openFolders())return;
 displayFolderTab('topics');
 const index=folderEditor.topics.indexOf(a.topic);
 if(setSnooze(index,days))saveFolders();
}
function progressRows(){
 const e=folderEditor,groups=new Map();
 for(const {f} of e.rows)groups.set(f.id,{unread:0,right:0,total:0});
 for(const a of data){
   const group=groups.get(folderKey(a));
   if(!group)continue;
   if(!seenCount(a))group.unread++;
   const m=marks[a.id];
   const answer=m?.due>0&&Number.isInteger(m.level)?(m.level>0?'yes':'no'):plan.answers[a.id];
   if(answer==='yes'||answer==='no'){
     group.total++;
     if(answer==='yes')group.right++;
   }
 }
 return '<p class="hint">'+t(plan.remote&&plan.extended?'folderProgressHA':'folderProgressHelp')+'</p>'+
   e.rows.map(({f,path},i)=>{
     const {unread,right,total}=groups.get(f.id),rate=total?Math.round(100*right/total)+(lang==='cs'?' %':'%'):'—';
     const hint=total?t('folderAnswerSummary').replace('{right}',right).replace('{total}',total):t('folderNoAttempts');
     const label=[...path,f].map(p=>folderLabel(p,e.names)).join(' / ');
     return '<section class="folderProgress">'+btn('readFolder:'+i,'<bdi>'+esc(label)+'</bdi>'+icon('right',16),'openProgress')+
       '<div><span>'+t('newCards')+'<b>'+unread+' / '+f.count+'</b></span><span>'+t('folderRate')+'<b>'+rate+'</b></span></div>'+
       '<small>'+esc(hint)+'</small></section>';
   }).join('');
}
function displayFolderTab(tab){
 const e=folderEditor;
 if(!e||planBusy||!['folders','profiles','topics','progress'].includes(tab))return;
 if(!plan.extended&&['profiles','topics'].includes(tab))return;
 if(tab!=='profiles')e.editProfile=e.removing=null;
 e.tab=tab;
 for(const b of $('#folderTabs').querySelectorAll('button'))b.setAttribute('aria-pressed',String(b.dataset.act==='folderTab:'+tab));
 $('#folderSelection').hidden=tab!=='folders';
 const extra=$('#folderExtra');extra.hidden=tab==='folders';
 $('#planError').textContent='';
 extra.innerHTML=tab==='profiles'?profilesPanel():tab==='progress'?progressRows():tab==='topics'?
   '<label class="search">'+icon('search',18)+'<input type="search" id="pauseSearch" placeholder="'+t('snoozeSearch')+
   '" aria-label="'+t('snoozeSearch')+'"></label><p class="hint">'+t('snoozeHelp')+'</p><div id="pauseList"></div>':'';
 if(tab==='topics'){$('#pauseSearch').addEventListener('input',topicRows);topicRows()}
 if(tab==='folders')folderList();
 $('#sheetBody').scrollTop=0;folderButtons();
}
function folderChanges(){
 const e=folderEditor;
 const names=e.rows.some(({f})=>(e.names[f.id]||'')!==(e.initial[f.id]||''));
 const settings=JSON.stringify(planDraft)!==JSON.stringify(plan.settings)||
   plan.extended&&JSON.stringify(e.mix)!==e.originalMix;
 return {names,settings,dirty:names||settings};
}
function roleGroup(index,role,name){
 return '<div class="folderRoles" role="group" aria-label="'+esc(name)+'">'+roleTypes.map(r=>
   btn('folderRole:'+index+'.'+r,t('role_'+r),r,'aria-pressed="'+(role===r)+'"')).join('')+'</div>';
}
function folderRow({f,path},i){
 const e=folderEditor,name=folderLabel(f,e.names);
 const pathText=path.map(p=>folderLabel(p,e.names)).join(' / ');
 const count=f.count+' '+t(f.count===1?'cardOne':f.count<5?'cardFew':'cardMany');
 const caption=pathText?'<small>'+esc(pathText)+'</small>':'';
 const opener=btn('readFolder:'+i,'<span>'+caption+'<bdi>'+esc(name)+'</bdi></span><small>'+esc(count)+'</small>'+
   (f.count?icon('right',16):''),'folderOpen',f.count?'':'disabled');
 const edit=e.rename?symbol('renameFolder:'+i,'pen',t('folderEdit')+' · '+name,'folderPen'):'';
 const profile=activeProfile(e.mix),pinned=profile.pins.includes(f.id);
 const pin=e.write&&plan.extended?symbol('pinFolder:'+i,'pin',t(pinned?'unpinFolder':'pinFolder')+' · '+name,
   'folderPin','aria-pressed="'+pinned+'"'):'';
 const weight=profile.weighted?(e.write?weightEditor(f,i,profile):
   '<small class="folderReadonly">'+t('weightLabel')+' '+folderWeight(profile,f.id)+'</small>'):'';
 const controls=e.write?roleGroup(i,planDraft.roles[f.id],name):
   plan.legacy?'':'<small class="folderReadonly">'+t('role_'+planDraft.roles[f.id])+'</small>';
 return '<section class="folderRow'+(path.length?' child':'')+'" data-index="'+i+'">'+
   '<div class="folderHead">'+opener+pin+edit+'</div>'+controls+weight+'</section>';
}
function folderList(){
 const e=folderEditor,q=norm($('#folderSearch').value.trim());
 e.matches=[];
 e.rows.forEach(({f,path},i)=>{
   if(!q||[...path,f].some(p=>norm(folderLabel(p,e.names)+' '+folderLabel(p,null)).includes(q)))e.matches.push(i);
 });
 const group=$('#folderGroup');
 group.hidden=!e.write||!e.matches.length;
 $('#folderMatches').textContent='('+e.matches.length+')';
 $('#folderRows').innerHTML=e.matches.map(i=>folderRow(e.rows[i],i)).join('')||
   '<p class="none">'+t(e.rows.length?'folderEmpty':'planNotYet')+'</p>';
 folderButtons();
}
function folderButtons(weightsOnly=false){
 const e=folderEditor,dirty=folderChanges().dirty;
 const title=$('#mixActive');
 if(title)title.textContent=profileName(activeProfile(e.mix));
 refreshWeights();
 const toggle=$('[data-act="folderLearning"]');
 if(toggle){
   toggle.setAttribute('aria-checked',String(planDraft.learning));
   const disabled=!planDraft.learning&&Object.values(planDraft.roles).includes('study');
   $('#folderHint').classList.toggle('attention',disabled);
   $('#folderHint').textContent=t(disabled?'folderStudyOff':e.note);
 }
 for(const b of $('#sheet').querySelectorAll(weightsOnly?'#folderFoot button':'button,input')){
   b.disabled=planBusy||b.dataset.act?.startsWith('readFolder:')&&!e.rows[Number(b.dataset.act.split(':')[1])].f.count||
     (b.dataset.act==='undoFolders'||b.dataset.act==='saveFolders')&&(!dirty||e.removing!=null||e.editProfile!=null);
 }
 const saveButton=$('[data-act="saveFolders"]');
 if(saveButton)saveButton.textContent=t(planBusy?'planSaving':'folderSave');
}
function openFolders(){
 if(planBusy||syncBusy||statsBusy){notice('planBusy');return}
 planDraft={...plan.settings,roles:Object.assign(Object.create(null),plan.settings.roles)};
 const write=!cfg.invisible&&!plan.legacy,rename=!cfg.invisible&&typeof api.saveFolderNames==='function';
 const names=Object.assign(Object.create(null),cfg.folderNames||{});
 folderEditor={rows:folderTree(),write,rename,names,initial:{...names},matches:[],tab:'folders',
   mix:copyMix(plan.mix),originalMix:JSON.stringify(plan.mix),before:copyMix(activeProfile(plan.mix)),
   topics:[...new Set(data.map(a=>a.topic))]};
 const learn=write?btn('folderLearning','<span>'+t('folderLearn')+'</span><i></i>','toggle','role="switch"'):'';
 const note=cfg.invisible?'planReadonly':plan.legacy?'folderLegacy':!plan.remote&&!data.some(a=>a.folder)?'folderLocal':'folderHint';
 folderEditor.note=note;
 const bulk='<details id="folderGroup"><summary>'+t('folderAll')+' <span id="folderMatches"></span>'+icon('down',15)+'</summary>'+
   '<p class="hint">'+t('folderApply')+'</p>'+(write?roleGroup('all','',t('folderApply')):'')+'</details>';
 const tabs=plan.extended?['folders','profiles','topics','progress']:['folders','progress'];
 const tabBar='<div id="folderTabs" role="group" aria-label="'+t('planFolders')+'">'+
   tabs.map(key=>btn('folderTab:'+key,t('mix'+key[0].toUpperCase()+key.slice(1)))).join('')+'</div>';
 const mode=!plan.extended?'<p class="hint">'+t('mixUpgrade')+'</p>':write?
   '<div id="mixToggle">'+btn('mixInterval',t('mixInterval'))+btn('mixWeighted',t('mixWeighted'))+'</div><p id="mixHelp" class="hint"></p>':'';
 show('plan',t('planFolders'),'<div id="folderManager">'+tabBar+
   '<div id="folderSelection"><div class="folderTools"><label class="search">'+icon('search',18)+
   '<input type="search" id="folderSearch" placeholder="'+t('folderSearch')+'" aria-label="'+t('folderSearch')+'"></label>'+
   '<div class="folderActions">'+learn+bulk+'</div>'+mode+'</div>'+
   '<p id="folderHint" class="hint">'+t(note)+'</p><div id="folderRows"></div></div>'+
   '<div id="folderExtra" hidden></div></div><div id="folderRename" hidden></div>');
 $('#sheet').classList.add('folders');
 if(plan.extended)$('#modalTitle').insertAdjacentHTML('beforeend','<small id="mixActive"></small>');
 $('#sheet').insertAdjacentHTML('beforeend','<footer id="folderFoot"><p id="planError" role="alert"></p>'+
   ((write||rename)?'<div class="planFoot">'+btn('undoFolders',t('folderRestore'),'soft')+btn('saveFolders',t('folderSave'),'primary')+'</div>':'')+'</footer>');
 $('#folderSearch').addEventListener('input',folderList);
 $('#folderRows').addEventListener('input',e=>{if(e.target.matches('[data-weight],[data-slide]'))adjustWeight(e.target)});
 $('#folderRows').addEventListener('change',e=>{if(e.target.matches('[data-weight],[data-slide]'))adjustWeight(e.target,true)});
 displayFolderTab('folders');return true;
}
function setFolderRole(v){
 const e=folderEditor;
 if(!e?.write||planBusy)return;
 const [which,role]=v.split('.');
 if(!roleTypes.includes(role))return;
 const matching=which==='all'?e.matches:[Number(which)];
 for(const i of matching){
   const f=e.rows[i].f;
   planDraft.roles[f.id]=role;
   for(const b of $('#folderRows').querySelectorAll('[data-index="'+i+'"] .folderRoles button'))
     b.setAttribute('aria-pressed',String(b.classList.contains(role)));
 }
 if(which==='all')$('#folderGroup').open=false;
 $('#planError').textContent='';
 folderButtons();
}
function renameFolder(i){
 const e=folderEditor;
 if(!e?.rename||planBusy)return;
 const f=e.rows[i].f;
 e.edit=i;e.scroll=$('#sheetBody').scrollTop;
 $('#folderManager').hidden=$('#folderFoot').hidden=true;
 const target=$('#folderRename');target.hidden=false;
 target.innerHTML='<label class="field">'+t('folderName')+
   '<input id="folderNameInput" type="text" autocomplete="off" dir="auto" maxlength="80" value="'+esc(folderLabel(f,e.names))+'"></label>'+
   '<p class="hint">'+t(cfg.demoPlan?'folderDemo':'folderNotice')+'</p>'+
   btn('resetFolder',t('folderDefault')+' · '+esc(folderLabel(f,null)),'folderReset')+
   '<p id="nameError" class="error" role="alert"></p><div class="inline">'+btn('cancelRename',t('cancel'),'soft')+
   btn('acceptRename',t('folderDone'),'primary')+'</div>';
 $('#folderNameInput').focus();$('#folderNameInput').select();
}
function finishRename(commit){
 const e=folderEditor;
 if(e?.edit==null||!e.rename)return;
 const i=e.edit,f=e.rows[i].f;
 if(commit){
   const raw=$('#folderNameInput').value,name=term(raw,80);
   if(raw.trim()&&(!name||name.length>80||/[\u2028\u2029]/.test(name))){$('#nameError').textContent=t('folderBadName');return}
   if(!name||name===folderLabel(f,null))delete e.names[f.id];
   else e.names[f.id]=name;
 }
 e.edit=null;
 $('#folderManager').hidden=$('#folderFoot').hidden=false;
 $('#folderRename').hidden=true;$('#folderRename').replaceChildren();
 folderList();$('#sheetBody').scrollTop=e.scroll;
 $('[data-act="renameFolder:'+i+'"]')?.focus({preventScroll:true});
}
function undoFolders(){
 const e=folderEditor;
 if(!e||planBusy)return;
 e.names=Object.assign(Object.create(null),e.initial);
 Object.assign(planDraft,profileFields(plan.settings));
 e.mix=copyMix(plan.mix);e.before=copyMix(activeProfile(plan.mix));
 $('#planError').textContent='';
 displayFolderTab(e.tab);
}
function saveFolders(){
 const e=folderEditor;
 if(!e||cfg.invisible||planBusy||statsBusy||syncBusy){notice('planBusy');return}
 const {dirty,settings}=folderChanges();
 if(!dirty)return;
 $('#planError').textContent='';
 if(!settings){finishFolders();return}
 planBusy=true;folderButtons();
 try{api.savePlan(JSON.stringify(planPayload(planDraft,e.mix)))}
 catch{onPlanSaved('SERVER')}
}
function finishFolders(){
 const e=folderEditor,{names,settings}=folderChanges();
 if(e.rename&&names){
   let ok=false;
   try{ok=api.saveFolderNames(JSON.stringify(e.names))}catch{}
   if(!ok&&!settings){$('#planError').textContent=t('storage');folderButtons();return}
   if(!ok)e.nameFailed=true;
 }
 hide(false);cfg=JSON.parse(api.status());
 if(settings){
   const active=current()?.id;
   pendingFeed=true;applyRefresh();
   if(page==='home'&&isFeed()){
     deck=personalCards();pos=Math.max(0,deck.findIndex(a=>a.id===active));
     if(pos){deck.unshift(deck.splice(pos,1)[0]);pos=0}
     feedCursor=deck[0]?.id||'';feedTrail=[];
   }
 }
 const y=main.scrollTop;
 if(page==='home'&&inFolder())shelfTitle=folderLabel(plan.folders.get(shelfKey.slice(7))||{name:shelfTitle});
 if(page==='browse')rememberBrowse();
 render();if(page==='library')main.scrollTop=y;
 notice(e.nameFailed?'folderPartial':'planSaved');
}
function readFolder(i){
 const e=folderEditor;
 if(!e||planBusy)return;
 if(folderChanges().dirty){$('#planError').textContent=t('folderPending');return}
 enterFolder(e.rows[i].f);
}
function enterFolder(f){
 const items=data.filter(a=>folderKey(a)===f.id);
 if(!items.length)return;
 const id=folderLast.get(f.id),index=Math.max(0,items.findIndex(a=>a.id===id));
 rememberBrowse();
 folderReturn={page,mode,topic,query,shown,scroll:main.scrollTop,readingFilter,libraryReturn,
   ids:deck.map(a=>a.id),pos,shelfKey,shelfTitle,feedTrail:feedTrail.slice(),feedCursor};
 mode='section';topic=query='';
 openSelection(index,items,false,{key:'folder/'+f.id,title:folderLabel(f)});
}
function backFromFolder(){
 if(!inFolder()||!folderReturn){go('browse','home');return}
 tick(true);finishTouch('cancel');
 const prior=folderReturn;folderReturn=null;
 ({page,mode,topic,query,shown,readingFilter,libraryReturn,shelfKey,shelfTitle,feedTrail,feedCursor}=prior);
 const visible=page==='home'&&isFeed()?data.filter(a=>!pausedTopic(a.topic)):data;
 const byId=new Map(visible.map(a=>[a.id,a]));
 deck=prior.ids.map(id=>byId.get(id)).filter(Boolean);
 pos=Math.min(deck.length,prior.ids.slice(0,prior.pos).filter(id=>byId.has(id)).length);
 render();if(page==='library')main.scrollTop=prior.scroll;
}

function onPlanSaved(error){
 if(!planBusy)return;
 planBusy=false;
 if(error){
   if(resetDeniedFeed(error))return;
   if(modal!=='plan'){notice('planFailed');return}
   if(folderEditor){folderButtons();$('#planError').textContent=t('planFailed')+' '+t(error);return}
   refreshPlanControls();
   const target=$('#planError');target.textContent=t('planFailed')+' '+t(error);
   target.scrollIntoView({block:'nearest'});return;
 }
 if(folderEditor){finishFolders();return}
 const fromFeed=page==='home',scroll=main.scrollTop;
 const listState=page==='library'?{mode,topic,query,shown}:null;
 hide(false);readState();
 // A changed plan starts at the top of the new order, not at a hidden bookmark.
 feedCursor='';feedTrail=[];lastPlanRefresh=0;
 if(fromFeed){page='browse';openTab('feed')}
 else{
   if(listState)({mode,topic,query,shown}=listState);
   render();if(listState||page==='settings')main.scrollTop=scroll;
 }
 notice('planSaved');
}

function toggle(k,title){
 return btn('toggle:'+k,`<span>${t(title)}</span><i></i>`,'toggle',`role="switch" aria-checked="${cfg[k]}"`);
}
function sync(raw='',automatic=false,only=false){
 if(syncBusy||statsBusy||planBusy)return;
 syncBusy=true;autoSync=automatic;pairingRequest=only;syncError='';
 if(!only)lastSync=Date.now();
 if(modal==='connect'){
   $('#failure').textContent=t(connectType==='ha'&&!cfg.paired?'signingIn':'working');
   layer.querySelectorAll('button:not(.round),input').forEach(el=>el.disabled=true);
 }else if(page==='settings')settings();
 api.sync(raw);
}
function synced(error){
 syncBusy=false;
 const manual=manualRefresh;manualRefresh=false;
 const reload=$('[data-act="reload"]');if(reload)reload.disabled=false;
 const only=pairingRequest;pairingRequest=false;
 if(error){
  if(resetDeniedFeed(error))return;
  if(!only)syncError=error;
  if(modal==='connect'){
   const login=connectType==='ha'&&!cfg.paired;
   $('#failure').textContent=t(login&&error==='AUTH'?'badLogin':login&&error==='MISSING'?'loginMissing':error);
   layer.querySelectorAll('button,input').forEach(el=>el.disabled=false);
  }else if(page==='settings'||page==='stats'){refreshPanel();if(only)notice(error)}
  else if(!autoSync||manual)notice(error);
  return;
 }
 statsError='';
 if(only){
   tick(true);previousVisit=null;hide(false);readState();render();
   notice('pairedOK');if(page==='stats')sendStats();return;
 }
 if(autoSync){
   cfg=JSON.parse(api.status());pendingFeed=true;
    if(serverFeed()||manual||shelfKey){
     const previous=current()&&current().id;
     const allowed=JSON.parse(api.feed()).articles;
     const ids=new Set(allowed.map(a=>a.id));
     const moved=shelfKey&&previous&&!allowed.some(a=>a.id===previous&&belongsToShelf(a,shelfKey));
     if(moved||data.some(a=>!ids.has(a.id))){
       if(noteDialog.open)closeNote(false);
       finishTouch('cancel');tick(true);hide(false);applyRefresh();
       if(page==='home'){render();return}
     }else if(!modal&&!noteDialog.open&&page==='home'){
       tick(true);applyRefresh();renderCard();start();
     }
   }
   if(!modal && !noteDialog.open && page!=='home'){
     rememberBrowse();applyRefresh();
     if(page==='browse')browse();
      if(page==='library'){const y=main.scrollTop;library();main.scrollTop=manual?0:y}
     if(page==='settings')settings();
     if(page==='stats'){stats();sendStats()}
   }
    notice(manual&&serverFeed()&&page==='home'?'rankReady':'updated');return;
 }
 pendingFeed=false;tick(true);hide(false);api.select(true);readState();
 page='browse';render();log('sync',cfg.type);notice('connectedOK');
}
function maybeRefresh(){
 if(noteDialog.open||cfg.locked||modal||syncBusy||statsBusy||planBusy)return;
 const expired=Object.keys(plan.mix.snoozed).filter(k=>!pausedTopic(k));
 if(!plan.remote&&cfg.localPlan&&(plan.day!==planDay()||expired.length)){
   for(const topic of expired)delete plan.mix.snoozed[topic];
   plan.day=planDay();feedCursor='';feedTrail=[];
   if(page==='browse'){rememberBrowse();browse()}
   if(page==='library'&&mode==='personal')list(shown);
   if(expired.length&&page==='home'&&isFeed()){
     const available=personalCards(),present=new Set(deck.map(a=>a.id));
     deck.push(...available.filter(a=>!present.has(a.id)));
     if(!visit){renderCard();start()}
   }
 }
 if(!cfg.auto||!cfg.custom)return;
 const now=Date.now();
 const daily=plan.remote&&(expired.length||plan.nextAt&&now>=plan.nextAt)&&now-lastPlanRefresh>60000;
 const stale=(page==='home'||page==='browse')&&now-Math.max(cfg.updated||0,lastSync)>21600000;
 if(daily||stale){lastPlanRefresh=now;sync('',true)}
}
function handle(action){
 if(noteDialog.open)return;
 const [k,v]=action.split(':');
 if(!['next','prev','close'].includes(k))interact();
 switch(k){
 case 'feedback':openNote();break;
 case 'next':turn(1,'button');break;
 case 'prev':turn(-1,'button');break;
 case 'again':{
   if(!deck.length&&shelfKey){go('browse','home');break}
   if(isFeed()||mode==='personal'&&!query||shelfKey&&shelfKey!=='saved'&&!inFolder()){
     const cards=personalCards();
     deck=shelfKey?deck.filter(a=>cards.includes(a)):cards;
   }else if(!deck.length){mode='allCards';topic='';query='';deck=data.slice()}
   pos=0;previousVisit=null;render();break;
 }
 case 'fullLibrary':libraryReturn=readingFilter=null;mode='allCards';topic=query='';go('library');break;
 case 'folderPlan':openFolders();break;
 case 'folderTab':displayFolderTab(v);break;
 case 'mixInterval':case 'mixWeighted':chooseWeightMode(k==='mixWeighted');break;
 case 'pinFolder':pinFolder(Number(v));break;
 case 'openPin':quickPin(Number(v));break;
 case 'newProfile':openProfileForm(-1);break;
 case 'renameProfile':openProfileForm(Number(v));break;
 case 'deleteProfile':openProfileForm(Number(v),true);break;
 case 'saveProfileName':saveProfileName();break;
 case 'cancelProfile':cancelProfileForm();break;
 case 'confirmDeleteProfile':deleteProfile();break;
 case 'useProfile':useProfile(Number(v));break;
 case 'snooze':setSnooze(...v.split('.').map(Number));break;
 case 'snoozeCurrent':pauseCurrent(Number(v));break;
 case 'folderRole':setFolderRole(v);break;
 case 'folderLearning':if(folderEditor?.write&&!planBusy){planDraft.learning=!planDraft.learning;folderButtons()}break;
 case 'readFolder':readFolder(Number(v));break;
 case 'renameFolder':renameFolder(Number(v));break;
 case 'resetFolder':$('#folderNameInput').value='';finishRename(true);break;
 case 'cancelRename':finishRename(false);break;
 case 'acceptRename':finishRename(true);break;
 case 'undoFolders':undoFolders();break;
 case 'saveFolders':saveFolders();break;
 case 'editPlan':openPlan();break;
 case 'planToggle':if(modal==='plan'&&!planBusy&&!cfg.invisible&&['learning','keepFavorites'].includes(v)){
   planDraft[v]=!planDraft[v];refreshPlanControls()
 }break;
 case 'savePlan':savePlan();break;
 case 'turnStudy':if(studyCard(current())){askRecall();reveal()}break;
 case 'find':go('library');$('#q').focus();break;
 case 'format':show('format',t('appearance'),appearance()+(current()?'<p class="bodyText">'+prose(studyCard(current())?current().question:current().summary)+'</p>':''));break;
 case 'inlineFormat':toggleStyle();break;
 case 'theme':case 'size':adjust(k,v);break;
 case 'shelf':readShelf(v);break;
 case 'browse':browseGroup(Number(v));break;
 case 'backShelf':backFromFolder();break;
 case 'moreBrowse':rememberBrowse();browseLimit+=24;browse();break;
 case 'why':show('why',t('why'),recommendation(current())+btn('detail',t('read'),'primary'));break;
 case 'quiz':askRecall();break;
 case 'afterGrade':hide(false);advance(1,'button');break;
 case 'returnCard':hide();break;
 case 'quick':startQuick();break;
 case 'reviewNow':mode='due';topic='';query='';openSelection(0);break;
 case 'reload':
   if(!syncBusy&&!statsBusy){manualRefresh=true;$('[data-act="reload"]').disabled=true;notice('working');sync('',true)}break;
 case 'topics':topics();break;
 case 'topic':topic=['',...new Set(data.map(a=>a.topic))][Number(v)];
   if(page!=='library'){mode='allCards';query=''}
   log('filter',topic?'topic/'+topic:'all',{},null);
   if(page==='library'){hide(false);shown=36;library()}else openSelection(0);break;
 case 'filter':mode=v;
   if(page!=='library'){topic='';query=''}
   log('filter',v,{},null);
   if(page==='library'){hide(false);shown=36;library()}else openSelection(0);break;
 case 'reset':topic='';mode='allCards';query='';shown=36;library();break;
 case 'more':list(Number(v));break; case 'open':openListed(Number(v));break;
 case 'page':openTab(v);break;
 case 'rate':case 'react':react(v);break;
 case 'detail':detail();break;
 case 'link':log('source',v);api.open(current().sources[Number(v)].url);break;
 case 'answer':reveal();break;
 case 'grade':grade(v==='yes');break;
 case 'close':if(folderEditor?.edit!=null)finishRename(false);else hide();break;
 case 'history':historyCard(data[Number(v)]);break;
 case 'help':show('help',t('help'),`<p>${t(scrollMode()?'scrollHelp':'how')}</p>`+['heart',...votes].map((r,i)=>`<div class="legend ${i===0?'love':i<3?'known':'novel'} ${r.endsWith('n')?'reverse':''}">${icon(i===0?'heart':'thumb',24)}<span>${t(r)}</span></div>`).join(''));break;
 case 'lang':lang=v;api.pref('lang',v);cfg.lang=v;render();break;
 case 'toggle':{
   const scroll=main.scrollTop;if(v==='metrics'&&!cfg.paired)break;
   api.pref(v,cfg[v]?'0':'1');previousVisit=null;refreshPanel();main.scrollTop=scroll;break;
 }
 case 'transfer':sendStats();break;
 case 'dashboard':api.close();break;
 }
}
document.addEventListener('submit',e=>{
 e.preventDefault();
 if(e.target.id==='config'&&!syncBusy)handle('saveFeed');
});
document.addEventListener('keydown',e=>{
 if(e.key==='Enter'&&!e.isComposing&&e.target.id==='profileName'){e.preventDefault();saveProfileName();return}
 if(e.key==='Enter'&&!e.isComposing&&e.target.id==='folderNameInput'){e.preventDefault();finishRename(true);return}
 if(e.key==='Enter'&&!e.isComposing&&e.keyCode!==229&&e.target.matches('#config input[type=password]')){
   e.preventDefault();if(!syncBusy)handle('saveFeed');
 }
});
document.addEventListener('click',e=>{
 if(e.detail&&suppressTap&&main.contains(e.target)){e.preventDefault();suppressTap=false;return}
 if(e.target===layer){hide();return}
 const b=e.target.closest('button[data-act]');if(!b||b.disabled)return;
 if(modal && !layer.contains(b))return;
 handle(b.dataset.act);
});
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'){goBack();return}
 if(noteDialog.open||modal||page!=='home'||e.target.tagName==='INPUT')return;
 if(e.key==='ArrowRight')turn(1,'keyboard');
 if(e.key==='ArrowLeft')turn(-1,'keyboard');
 if(scrollMode()&&['ArrowDown','ArrowUp','PageDown','PageUp'].includes(e.key)){
   e.preventDefault();
   const step=e.key.endsWith('Down')?1:-1,card=$('#card');
   if(card&&(step>0?card.scrollTop+card.clientHeight<card.scrollHeight-2:card.scrollTop>2)){
     card.scrollTop+=step*card.clientHeight*.8;
   }else turn(step,'keyboard');
 }
});
window.addEventListener('resize',()=>{finishTouch('cancel');measureCard()});
if(document.fonts)document.fonts.ready.then(measureCard);
readState();render();if(api.ready)api.ready();log('open','',{},null);maybeRefresh();
