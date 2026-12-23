'use strict';
// A same-origin Ingress document supplies a narrow API. It owns authentication,
// the event queue and all network requests. This frame never receives a token.
window.Reader=window.parent.knowledgeReader.attach(window);
const webText=(cs,en)=>lang==='en'?en:cs;
strings.localProgress=['Ve webové čtečce','In the web reader'];
strings.period=['Posledních 90 dní','Last 90 days'];
strings.openSource=['Obnovit články a hodnocení','Refresh articles and feedback'];
strings.updated=['Články a hodnocení jsou aktuální','Articles and feedback updated'];
strings.WEB=['Nepodařilo se spojit s doplňkem. Zkus to znovu.','Cannot reach the add-on. Try again.'];
function accountPanel(settingsPage){
  const info=cfg.invisible?
    webText('Neviditelný režim zobrazuje stav čtenáře. Prohlížení, reakce ani odpovědi se neukládají. Náměty jsou vypnuté.',
            'Invisible mode shows this reader’s saved activity. Views, reactions and answers are not saved. Feedback is off.'):
    settingsPage?
    webText('Čas čtení, hodnocení i výsledky otázek se ukládají do historie tohoto účtu na Home Assistantu.',
            'Reading time, reactions and quiz results are saved to this Home Assistant account.'):
    webText('Statistiky zahrnují čtení na webu a doručená data z telefonu pro tento účet.',
            'Statistics include web activity and phone activity received for this account.');
  return '<section class="box analytics">'+item(webText('Účet','Account'),cfg.displayName)+
    '<p class="hint">'+info+'</p>'+
    (settingsPage?'':(statsError?'<p role="alert" class="error">'+t(statsError)+'</p>':'')+
    btn('transfer',icon('refresh',17)+webText('Obnovit historii','Refresh history'),'soft',statsBusy?'disabled':''))+
    btn('dashboard',icon('stats',17)+webText('Zpět do panelu','Back to dashboard'),'soft')+'</section>';
}
function settings(){
  main.innerHTML='<div class="pad"><h1>'+t('settings')+'</h1><section class="look">'+appearance()+'</section>'+(typeof planPanel==='function'?planPanel():'')+
    '<h3>Home Assistant</h3>'+accountPanel(true)+
    '<h3>'+t('lang')+'</h3><div class="seg">'+
    ['cs','en'].map(l=>btn('lang:'+l,l==='cs'?'Čeština':'English',lang===l?'chosen':'','aria-pressed="'+(lang===l)+'"')).join('')+
    '</div><small class="version">Install Knowledge · Home Assistant</small></div>';
}
const prefersNight=matchMedia('(prefers-color-scheme: dark)');
prefersNight.addEventListener?.('change',e=>systemTheme(e.matches));
document.addEventListener('keydown',e=>{
  if(e.key==='Escape' && !noteDialog.open && !modal && page==='browse' && !browseFilter && !motion && !touch){
    e.stopImmediatePropagation();api.close();
  }
},true);

// The entire desktop viewport accepts the same wheel gesture as the card.
// Reuse the reader's inertia guard; a long card consumes its text scroll first.
document.addEventListener('wheel',e=>{
  if(noteDialog.open||e.ctrlKey||!e.deltaY||Math.abs(e.deltaX)>Math.abs(e.deltaY)||modal||
     page!=='home'||!scrollMode()||main.contains(e.target))return;
  e.preventDefault();
  const wheel=new WheelEvent('wheel',{deltaY:e.deltaY,deltaMode:e.deltaMode,cancelable:true});
  if(main.dispatchEvent(wheel)){
    const card=$('#card')||$('#frame .empty');
    if(card)card.scrollTop+=e.deltaY*(e.deltaMode===1?18:e.deltaMode===2?card.clientHeight:1);
  }
},{passive:false});

function readerLanguage(value){
  if (value !== 'cs' && value !== 'en' || lang === value) return;
  if (noteDialog.open) closeNote(false);
  if (modal) hide(false);
  cfg.lang = lang = value;
  render();
}
document.addEventListener('DOMContentLoaded',()=>{
  if (cfg.invisible) {
    // The shared Android renderer has already created its first header.
    document.querySelectorAll('button[data-act="feedback"]').forEach(node=>node.remove());
    noteButton = () => '';
  }
  const edge=document.createElement('div');
  edge.id='edgeControls';
  const controls=[-1,1].map(step=>{
    const button=document.createElement('button');
    button.type='button';
    button.innerHTML=icon(step<0?'left':'right',23);
    button.onclick=()=>turn(step,'button');
    edge.append(button);
    return button;
  });
  const update=()=>{
    edge.hidden=page!=='home'||!current()||!scrollMode();
    controls[0].disabled=pos===0;
    for(const [i,name] of ['prev',pos===deck.length-1?'done':'next'].entries()){
      const label=t(name)+(i?' (↓)':' (↑)');
      controls[i].setAttribute('aria-label',label);
      controls[i].title=label;
    }
  };
  $('#shell').append(edge);
  const changes=new MutationObserver(update);
  changes.observe(main,{childList:true});
  changes.observe(document.documentElement,{attributes:true,attributeFilter:['data-reading-mode']});
  update();
});
