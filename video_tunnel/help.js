'use strict';

const guideActive=()=>Number.isInteger(model?.guideStep)&&model.guideStep>=0&&model.guideStep<5;
const guideIndex=()=>guideActive()?model.guideStep:0;
const guideNames=()=>[
 t('Find Immich','Najít Immich'),t('Install a client','Instalovat klienta'),
 t('Pair and test','Spárovat a otestovat'),t('Set up encoding','Nastavit kódování'),
 t('Verify a conversion','Ověřit převod')
];
const guideStepButton=(step,label,cls='')=>btn('guideStep',label,cls,'data-step="'+step+'"');
function guideReminder(){
 if(!guideActive()||section==='guide')return '';
 return '<div class="guide-reminder">'+icon('guide')+'<span>'+safe(names().guide)+' · '+(guideIndex()+1)+' / 5</span>'+
  jump('guide',t('Continue setup','Pokračovat v nastavení'))+'</div>';
}
async function changeGuideStep(button){
 const step=button.dataset.step==='end'?null:Number(button.dataset.step);
 pending=true;button.disabled=true;
 try{
  await post({action:'guideStep',step});
  model.guideStep=step;
  navigate(step===null?'overview':'guide');
 }catch(err){toast(message(err.message));}
 finally{pending=false;button.disabled=false;}
}
function guideContent(i){
 const p=value=>'<p>'+safe(value)+'</p>';
 const pills=items=>'<ul class="guide-state">'+items.map(v=>'<li>'+safe(v)+'</li>').join('')+'</ul>';
 const devices=Object.entries(model.peers),rows=model.encoders;
 if(i===0){
  return p(t('This guide connects the Immich add-on to local or remote video encoders. Watchdogs and custom scripts are optional. You can also skip setup and use those features on their own.',
   'Průvodce propojí doplněk Immich s místním nebo vzdáleným kodérem videí. Pokud chceš používat jen hlídače nebo vlastní skripty, můžeš průvodce přeskočit.'))+
   '<h3>'+safe(t('Immich installations','Instalace Immichu'))+'</h3>'+
   (rows.length?pills(rows.map(row=>row.slug+' · '+(row.issue?t('Check configuration','Zkontroluj konfiguraci'):row.installed?t('Router files installed','Soubory směrování nainstalovány'):t('Detected','Nalezeno')))):
    p(t('No supported installation found. In Home Assistant, check that the Immich app from Alexbelgium is installed and its configuration folder is available to Expander. Reload after installation.',
     'Nenašel jsem podporovanou instalaci. V Home Assistantu ověř, že máš nainstalovanou aplikaci Immich od Alexbelgium a Expander má dostupnou její složku s nastavením. Po instalaci stránku obnov.'))+btn('reloadApp',t('Check again','Zkontrolovat znovu')))+
   p(t('You can leave the guide to change settings. Return using the reminder above each page. The current step is shared by the administrators of this installation.',
    'Při nastavování můžeš z průvodce odejít. Zpět se dostaneš přes lištu nahoře. Aktuální krok sdílejí správci této instalace.'));
 }
 if(i===1){
  return p(t('For remote encoding, open the installer on the computer that will encode videos. Use a private LAN or VPN. Never forward the encoder port from the public internet.',
   'Klienta nainstaluj na počítač, který má kódovat videa. Připoj ho přes domácí síť nebo VPN. Port kodéru nepřesměrovávej z internetu.'))+
   companionGuide().replace('<details class="companion">','<details class="companion" open>')+
   guideStepButton(3,t('Skip PC setup','Přeskočit nastavení PC'));
 }
 if(i===2){
  return p(t('Open Pairing on the computer, copy the complete code and choose Pair computer below. Start with one video. The code grants access to the encoder. Keep it private and clear it from your clipboard after pairing.',
   'Na počítači otevři Párování, zkopíruj celý kód a níže zvol Spárovat počítač. Začni s jedním videem. Kód umožňuje přístup ke kodéru. Nikomu ho neposílej a po spárování ho odstraň ze schránky.'))+
   btn('newPeer',t('Pair computer','Spárovat počítač'),'primary')+
   (devices.length?'<div class="guide-links">'+devices.map(([id,d])=>jump('device',d.name,'peer-'+id)).join('')+'</div>':'')+
   p(t('Open the paired device, expand Connection and pairing, then run Test connection and Test video. A successful sample returns 12 frames. You can return here without changing the saved pairing.',
    'Otevři spárované zařízení, rozbal Spojení a párování a zvol Ověřit spojení a Otestovat video. Úspěšný test vrátí 12 snímků. Do průvodce se můžeš vrátit bez změny párování.'));
 }
 if(i===3){
  return p(t('Open Encoding rules. Add the paired computer in Load distribution and drag it to the desired priority. For local encoding, leave only Raspberry Pi enabled. Saving the rules installs the router files.',
   'Otevři Pravidla kódování. V Rozdělení zátěže přidej spárovaný počítač a přetáhni ho na požadované místo. Pro místní kódování nech zapnuté jen Raspberry Pi. Uložením pravidel se připraví soubory směrování.'))+
   jump('routing',names().routing,'','primary')+
   p(t('In the Immich app configuration, note the previous FFMPEG_PATH. In env_vars set FFMPEG_PATH to this path and keep all other variables unchanged.',
    'V konfiguraci aplikace Immich si poznamenej původní hodnotu FFMPEG_PATH. V env_vars nastav FFMPEG_PATH na tuto cestu a ostatní proměnné ponech beze změny.'))+
   '<div class="guide-path"><code>/config/video-tunnel/route.py</code>'+btn('copyPath',t('Copy path','Kopírovat cestu'))+'</div>'+
   p(t('If you changed the path, wait for current conversions to finish, save and restart only the Immich app. The API key is optional and is used to synchronize the video queue limit.',
    'Pokud jsi měnil cestu, počkej na dokončení běžících převodů, ulož konfiguraci a restartuj jen aplikaci Immich. Klíč API je volitelný a slouží k synchronizaci limitu fronty videí.'));
 }
 return p(t('Request one short H.264 conversion in Immich. In Offloading, look for its progress and encoder. Check the result in History and play the web copy in Immich. Finishing this guide does not start a job or change the rules.',
  'V Immichu spusť jeden krátký převod do H.264. V Offloadingu zkontroluj průběh a jméno kodéru. V Historii ověř výsledek a v Immichu přehraj webovou kopii. Dokončení průvodce nespustí žádnou úlohu ani nezmění pravidla.'))+
  '<div class="guide-links">'+jump('offload','Offloading','','primary')+jump('history',names().history)+jump('help',t('Troubleshooting','Řešení problémů'))+'</div>'+
  p(t('Optional watchdogs require a separate monitoring agent. Check its last report before enabling automatic actions.',
   'Volitelné hlídače vyžadují samostatného agenta. Než zapneš automatické zásahy, ověř jeho poslední hlášení.'))+jump('guards',names().guards);
}
function guidePage(){
 const titles=guideNames(),i=guideIndex();
 return head(names().guide,t('Video encoding in five steps','Kódování videí v pěti krocích'),guideStepButton('end',t('Skip setup','Přeskočit průvodce')))+
  '<div class="guide-steps" role="group" aria-label="'+safe(names().guide)+'">'+titles.map((title,n)=>
   '<button type="button" data-act="guideStep" data-step="'+n+'" '+(n===i?'aria-current="step"':'')+' aria-label="'+safe((n+1)+' · '+title)+'"><b>'+(n+1)+'</b><span>'+safe(title)+'</span></button>').join('')+'</div>'+
  '<article class="guide-page"><h3>'+safe(t('Step ','Krok ')+(i+1)+' / 5')+'</h3><h2>'+safe(titles[i])+'</h2>'+
   guideContent(i)+'<div class="guide-footer">'+(i?guideStepButton(i-1,t('Back','Zpět')):jump('help',names().help))+
   (i===4?guideStepButton('end',t('Finish setup','Dokončit průvodce'),'primary'):guideStepButton(i+1,t('Next','Další'),'primary'))+'</div></article>';
}

// Keep instructions local and searchable even if the desktop is unreachable.
function helpTopics(){
 return [
 ['setup','guide',t('Set up the first encoder','První nastavení kodéru'),t('Installation, pairing, priority and verification','Instalace, párování, pořadí a ověření'),[
  t('Start the guide to check Immich, download the desktop client and try a short video. You can also use local encoding without a PC.','Spusť průvodce, ověř instalaci Immichu, stáhni klienta a vyzkoušej krátké video. Můžeš také kódovat místně bez PC.'),
  t('If you are upgrading an existing system, keep its previous pairing. You only need to set the router path once.','U již nastavené instalace zachovej párování. Cestu ke směrovacímu skriptu stačí nastavit jednou.')
 ],'guide'],
 ['connection','link',t('The computer is unreachable','Počítač je nedostupný'),t('Network, firewall and pairing code','Síť, firewall a párovací kód'),[
  t('Check that the client is running. In its network settings, enter the private address of Home Assistant. For a VPN, make sure both devices are connected.','Ověř, že klient běží. V nastavení sítě klienta uveď soukromou adresu Home Assistantu. Při použití VPN připoj obě zařízení.'),
  t('Allow the selected TCP port (default 5050) only from Home Assistant. Keep the firewall enabled. Confirm the client permits this network.','Povol vybraný port TCP (výchozí 5050) pouze z Home Assistantu. Firewall nech zapnutý. Zkontroluj, že klient na této síti povoluje práci.'),
  t('Open the computer and run Test connection under Connection and pairing. If its address or key changed, edit the existing pairing and paste the new code only into the password field.','V detailu počítače rozbal Spojení a párování a zvol Ověřit spojení. Pokud se změnila adresa nebo klíč, uprav stávající párování a nový kód vlož pouze do chráněného pole.')
 ],'pairing'],
 ['admission','chip',t('Connected but idle','Připojeno, ale nekóduje'),t('Priority, Raspberry Pi, pauses, GPU and limits','Pořadí, Raspberry Pi, pozastavení, GPU a limity'),[
  t('In Load distribution, parallel devices receive work in order. Only one device in the lower group can encode at once. A full device in that group waits for a slot before taking more work.','V Rozdělení zátěže dostávají horní kodéry práci podle pořadí. Ze spodní skupiny smí pracovat jen jeden kodér. Pokud má plno, další video čeká na volné místo.'),
  t('Choose when standby devices may join and save the rules. Check the live readings in each row to see which encoders are ready.','Vyber, kdy se má zapojit spodní skupina, a ulož pravidla. V řádcích zařízení uvidíš, které kodéry jsou právě připravené.'),
  t('Open the device. Check both pause controls, the client network and idle policy, available slots, and the hardware encoder test. Try automatic H.264 or software encoding if the GPU test fails.','Otevři zařízení. Zkontroluj pozastavení na obou stranách, povolenou síť, podmínku nečinnosti, volnou kapacitu a test kodéru. Při chybě GPU zkus automatickou volbu H.264 nebo kódování procesorem.'),
  t('Verify that the Immich video queue is running and has work. Remote encoders take supported H.264 video jobs. Thumbnails always stay local.','Ověř, že fronta videí v Immichu běží a má co zpracovat. Počítače přebírají podporované převody do H.264. Miniatury se vytvářejí místně.')
 ],'routing'],
 ['waiting','clock',t('Why is a video waiting?','Proč video čeká?'),t('Active conversions, waiting for an encoder and failed attempts','Aktivní převody, čekání na kodér a neúspěšné pokusy'),[
  t('After a failed transfer another device can take over, or the same encoder can retry once after 20 seconds. Jobs skip an unreachable PC for up to 15 seconds. If all eligible encoders are busy, paused or offline, the job stays active without a time limit. Check Offloading, resume a device or allow a fallback.','Po chybě může převod převzít jiné zařízení. Stejný kodér má po 20 sekundách ještě jeden pokus. Nedostupný počítač se až na 15 sekund přeskočí. Pokud jsou všechny vhodné kodéry obsazené, pozastavené nebo offline, úloha zůstane aktivní bez časového limitu. V Offloadingu zkontroluj důvod čekání, obnov příjem úloh nebo povol záložní kodér.'),
  t('If two 4K videos stop together on Linux, check the service journal for oom-kill. The VA-API route limits decoding to one thread per video to reduce memory usage.','Když se na Linuxu zastaví dvě 4K videa současně, zkontroluj v protokolu služby hlášení oom-kill. U VA-API používá dekodér jedno vlákno na video, aby šetřil paměť.'),
  t('Offloading counts active conversions separately from videos already assigned by Immich that are waiting for an encoder. The remaining queue is visible in Immich. A dash means no current reading.','Offloading zvlášť počítá běžící převody a videa, která už Immich předal k převodu a čekají na kodér. Zbytek fronty uvidíš v Immichu. Pomlčka znamená, že k počtu chybí údaje.'),
  t('Each waiting video shows the latest reason and time spent waiting. Check capacity, pause controls and the rules for the lower group. A full standby encoder does not pass work to a second standby device.','U čekajícího videa najdeš poslední důvod a dobu čekání. Zkontroluj volná místa, pozastavení a pravidla spodní skupiny. Pokud má samostatný kodér plno, další samostatný kodér se nezapojí.'),
  t('In History, check the attempt on each computer. EncoderExit:1 is an exit code. The adjacent diagnostic can identify a format, driver or connection problem. If the cause is missing, test the computer and check the FFmpeg log.','V Historii zkontroluj pokus na každém počítači. EncoderExit:1 je návratový kód. Vedle něj najdeš případný důvod, například chybu formátu, ovladače nebo spojení. Pokud příčina chybí, otestuj počítač a zkontroluj protokol FFmpegu.')
 ],'offload'],
 ['progress','film',t('Missing progress or failed video','Chybí průběh nebo selhal převod'),t('FFMPEG_PATH, delayed readings and playback','FFMPEG_PATH, zpožděné údaje a přehrávání'),[
  t('Wait for a new reading. During a short outage the last position is read-only for up to 45 seconds. In History check the encoder, result and previous attempts.','Počkej na nové údaje. Při krátkém výpadku zůstane poslední poloha až 45 sekund jen pro čtení. V Historii zkontroluj kodér, výsledek a předchozí pokusy.'),
  t('Run Test video from the device. If it passes but no real video appears, verify FFMPEG_PATH=/config/video-tunnel/route.py in the intended Immich installation. Test one short file before retrying a batch.','V detailu zařízení spusť Otestovat video. Když test projde a skutečná videa se neukážou, ověř FFMPEG_PATH=/config/video-tunnel/route.py ve správné instalaci Immichu. Než zopakuješ celou dávku, zkus jeden krátký soubor.'),
  t('Skip video stops only this conversion. Keep the original in place while the job runs.','Přeskočit video zastaví jen daný převod. Během zpracování ponech originál na místě.')
 ],'history'],
 ['ai','ai',t('AI offloading','Offloading AI'),t('Smart search, face detection and OCR','Chytré vyhledávání, detekce obličejů a OCR'),[
  t('Pair a trusted computer. Run the matching version of Immich Machine Learning on that computer at 127.0.0.1:13003, then allow the required tasks in the client. Keep this port private.','Spáruj důvěryhodný počítač. Spusť na něm odpovídající verzi Immich Machine Learning na adrese 127.0.0.1:13003 a povol požadované úlohy v klientovi. Port ponech přístupný jen místně.'),
  t('Open AI tasks, select a task and assign computers. The first available computer in the parallel group has priority. Check the per-task limits, save your rules and enable the switch.','Otevři AI úlohy, vyber úlohu a přiřaď jí počítače. Přednost má první dostupný počítač v paralelní skupině. Zkontroluj limity, ulož pravidla a zapni přepínač.'),
  t('Under Encoding rules, connect a key with adminConfig.read and adminConfig.update. Allow Immich changes. In AI tasks, select Connect Immich and confirm. Selected devices will receive previews and search queries.','V Pravidlech kódování připoj klíč s právy adminConfig.read a adminConfig.update. Povol změny v Immichu. V AI úlohách zvol Připojit Immich a potvrď. Vybraná zařízení dostanou náhledy a vyhledávací dotazy.'),
  t('To undo routing, restore the original URLs in AI tasks before removing this app. Disabling a single task sends it to the original service. Face grouping stays on the server.','Pro návrat obnov původní adresy v AI úlohách ještě před odebráním doplňku. Vypnutím konkrétní úlohy ji předáš původní službě. Seskupování tváří zůstává na serveru.')
 ],'ai'],
 ['queue','settings',t('Immich queue limit differs','Limit v Immichu nesouhlasí'),t('API access, synchronization and permissions','Přístup přes API, synchronizace a oprávnění'),[
  t('Compare the saved capacity with the actual limit. Paused and offline computers still count. Check that the intended installation is linked before allowing automatic updates.','Porovnej uloženou kapacitu se skutečným limitem. Počítají se i pozastavené a nedostupné počítače. Před povolením změn ověř propojenou instalaci.'),
  t('The key wizard needs the internal Immich port and only adminConfig.read and adminConfig.update. If updates are disabled, set the video queue manually in Immich.','Průvodce klíčem potřebuje vnitřní port Immichu a pouze oprávnění adminConfig.read a adminConfig.update. Pokud jsou změny zakázané, nastav frontu videí ručně v Immichu.'),
  t('Keep keys, passwords and pairing codes out of screenshots and logs. If a key was shared, verify a replacement before revoking the old one in Immich.','Klíče, hesla a párovací kódy nevkládej do snímků obrazovky ani protokolů. Při vyzrazení klíče nejprve ověř náhradní a potom starý zruš v Immichu.')
 ],'routing'],
 ['video-guard','film',t('More active jobs than video encoders','Immich hlásí více aktivních úloh než kodérů'),t('Stuck video conversions, job IDs and automatic recovery','Zaseknuté převody videí, čísla úloh a automatická obnova'),[
  t('Open Stuck video conversions in Watchdog and refresh the report. Compare active jobs with matched encoders. A momentary difference during startup or completion is normal.','V Hlídači otevři Zaseknuté převody videí a zvol Načíst hlášení. Porovnej aktivní úlohy s běžícími kodéry. Při spuštění nebo dokončení se počty mohou krátce lišit.'),
  t('Check the last report and the job IDs under observation. A missing encoder alone does not confirm a stuck job. Set the observation period and enable automatic recovery only after reviewing the safeguards.','Ověř čas poslední kontroly a čísla sledovaných úloh. Samotná absence kodéru ještě nepotvrzuje zaseknutí. Nastav dobu sledování a před zapnutím automatické obnovy si přečti podmínky zásahu.'),
  t('During recovery, new videos may wait for running conversions to finish. Check Activity history and the last verified recovery before intervening.','Při obnově mohou nová videa čekat na dokončení běžících převodů. Před ručním zásahem zkontroluj Historii činnosti a poslední ověřenou obnovu.')
 ],'guards'],
 ['agent','guards',t('A watchdog is not reporting','Hlídač nehlásí stav'),t('Last check, agent and automatic recovery','Poslední kontrola, agent a automatická obnova'),[
  t('Compare the switch with the agent’s reported mode and last check. Turning on a policy alone does not install its agent.','Porovnej přepínač se stavem hlášeným agentem a časem poslední kontroly. Samotné zapnutí pravidla agenta nenainstaluje.'),
  t('The optional agent runs in Advanced SSH & Web Terminal. Verify that one copy is running. Use the documented setup before enabling recovery. A backup or active video can defer recovery.','Volitelný agent běží v Advanced SSH & Web Terminal. Ověř, že běží jediná kopie. Před povolením obnovy projdi postup v dokumentaci. Záloha nebo aktivní převod může zásah odložit.')
 ],'guards'],
 ['lua','scripts',t('A script failed','Skript selhal'),t('Lua, parameters and scheduled runs','Lua, parametry a plánované spouštění'),[
  t('Open the script and check the last output. Parameters must be a flat JSON object. Start with return 42 and use Test run before enabling the schedule.','Otevři skript a zkontroluj poslední výstup. Parametry musí být objekt JSON bez vnořených struktur. Začni s return 42 a před zapnutím rozvrhu zvol Otestovat.'),
  t('Scripts can read params, context.encoders and context.watchdogs. File, shell and network access is disabled. A run has one second of CPU time and 4 KB of output.','Skripty čtou params, context.encoders a context.watchdogs. Nemají přístup k souborům, příkazové řádce ani síti. Jeden běh má sekundu času procesoru a 4 KB výstupu.')
 ],'scripts'],
 ['restore','retry',t('Return to local encoding','Návrat k místnímu kódování'),t('Pause computers or remove the tunnel','Pozastavení počítačů nebo odebrání tunelu'),[
  t('Leave only Raspberry Pi enabled and save the rules. This preserves pairing. Wait for existing transfers to finish.','Nech zapnuté jen Raspberry Pi a ulož pravidla. Párování zůstane zachované. Počkej na dokončení aktivních převodů.'),
  t('For full removal, restore the previous FFMPEG_PATH in Immich or remove that variable if it was absent. Restart only Immich, verify local encoding, then follow Remove tunnel files under Encoding rules.','Při úplném odebrání vrať v Immichu původní FFMPEG_PATH. Pokud tam dříve nebyla, odeber ji. Restartuj jen Immich, ověř místní převod a v Pravidlech kódování postupuj podle části Odebrat tunel z této instalace.')
 ],'routing']
 ];
}
function helpPage(){
 return head(names().help,t('Installation and troubleshooting','Instalace a řešení problémů'),jump('guide',guideActive()?t('Continue setup','Pokračovat v nastavení'):names().guide,'','primary'))+
  '<label class="filter">'+icon('search')+'<input type="search" id="help-filter" aria-label="'+safe(t('Search help','Hledat v nápovědě'))+'" placeholder="'+safe(t('Search help','Hledat v nápovědě'))+'"></label>'+
  helpTopics().map(([id,glyph,title,summary,steps,target])=>card('help-'+id,title,summary,glyph,'','',()=>
   '<ol class="help-list">'+steps.map(item=>'<li>'+safe(item)+'</li>').join('')+'</ol><div class="guide-links">'+jump(target,names()[target],id==='video-guard'?'video':'')+
   (id==='agent'?'<a target="_blank" rel="noopener noreferrer" href="https://github.com/Jirkas-prog/home-assistant-addons/tree/main/video_tunnel#watchdog">'+safe(t('Agent setup instructions','Návod k nastavení agenta'))+'</a>':'')+'</div>')).join('')+
  '<p hidden id="no-help">'+safe(t('No matching topic. Try a shorter search.','Žádná shoda. Zkus kratší dotaz.'))+'</p>';
}
function filterHelp(value){
 const q=normalizeLabel(value),topics=helpTopics();
 const cards=[...document.querySelectorAll('#main .card')];
 cards.forEach((card,i)=>{card.hidden=!normalizeLabel(topics[i].slice(2,5).flat().join(' ')).includes(q);});
 $('#no-help').hidden=cards.some(card=>!card.hidden);
}
