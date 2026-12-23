'use strict';
const shapes={
 phone:'<rect x="6" y="2" width="12" height="20" rx="3"/><path d="M11 18h2"/>',
 spark:'<path d="M12 2c1 7 3 9 10 10-7 1-9 3-10 10-1-7-3-9-10-10 7-1 9-3 10-10Z"/>',
 pin:'<path d="m15 3 6 6-2 2-1.6-.4-4.2 4.2.3 2.7-1.5 1.5-7-7 1.5-1.5 2.7.3 4.2-4.2L13 5zM8.5 15.5 3 21"/>',
 trash:'<path d="M3 6h18M9 6V3h6v3m-9 0 1 14h10l1-14m-8 4v6m4-6v6"/>',
 plus:'<path d="M5 12h14M12 5v14"/>',
 pen:'<path d="m15 5 4 4M4 20l5-1L21 7a2.1 2.1 0 0 0 0-3l-1-1a2.1 2.1 0 0 0-3 0L5 15z"/>',
 folder:'<path d="M2.5 6a2 2 0 0 1 2-2H10l2.5 2.8h7a2 2 0 0 1 2 2V18a2 2 0 0 1-2 2h-15a2 2 0 0 1-2-2zM3 10h18"/>',
 stack:'<path d="m2 8 10-5 10 5-10 5zM2 12l10 5 10-5M2 16l10 5 10-5"/>',
 heart:'<path d="M20.5 5.5a5.3 5.3 0 0 0-7.5 0l-1 1-1-1a5.3 5.3 0 0 0-7.5 7.5l8.5 8 8.5-8a5.3 5.3 0 0 0 0-7.5Z"/>',
 thumb:'<path d="M7.5 10 12 3q.7-1 1.8-.5 2 .8 1.1 4L14.2 9H20a2 2 0 0 1 1.9 2.6L19.6 19a2.8 2.8 0 0 1-2.7 2H10a5 5 0 0 1-2.5-.8ZM2 10h5.5v11H2z"/>',
 home:'<path d="M3 4.5q4-1.6 9 1.6 5-3.2 9-1.6v14Q17 17 12 20q-5-3-9-1.5zM12 6v14"/>',
 feed:'<path d="M6 2h12M6 22h12"/><rect x="3" y="5.5" width="18" height="13" rx="3"/><path d="m9 13.5 3-3 3 3"/>',
 library:'<path d="M4 4v16M9 4v16M14 5l5 15M3 6h2M8 16h2M14 8l2-.7"/>',
 stats:'<path d="M4 20v-6m8 6V4m8 16V9" stroke-width="2.8"/>',
 settings:'<path d="M3 7h3m5 0h10m-18 10h10m5 0h3"/><circle cx="8.5" cy="7" r="2.5"/><circle cx="15.5" cy="17" r="2.5"/>',
 right:'<path d="M4 12h16m-7-7 7 7-7 7"/>',left:'<path d="M20 12H4m7-7-7 7 7 7"/>',
 down:'<path d="m6 9 6 6 6-6"/>',close:'<path d="m6 6 12 12M6 18 18 6"/>',
 refresh:'<path d="M20 11a8 8 0 1 0-2 7M20 4v7h-7"/>',
 ext:'<path d="M14 4h6v6m0-6L9 15m1-10H4v15h15v-6"/>',
 check:'<path d="m4 12 5 5L20 6"/>',timer:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
 help:'<circle cx="12" cy="12" r="9"/><path d="M9 9a3 3 0 1 1 4.2 2.8Q12 12.4 12 14m0 3h.01"/>',
 mail:'<rect x="2.25" y="4.25" width="19.5" height="15.5" rx="3"/><path d="m3.3 6 7.5 6.1a1.9 1.9 0 0 0 2.4 0L20.7 6"/>',
 search:'<circle cx="10" cy="10" r="6.5"/><path d="m15 15 6 6"/>',
 cloud:'<path d="M6 18a4.5 4.5 0 0 1-.7-8.9A6.7 6.7 0 0 1 18 8.5a4.8 4.8 0 1 1 .3 9.5Z"/>',
 bookmark:'<path d="M6 4q0-1 1-1h10q1 0 1 1v17l-6-4-6 4z"/>'
};
function icon(k,size=23,filled=false){return '<svg aria-hidden="true" width="'+size+'" height="'+size+'" viewBox="0 0 24 24" fill="'+(filled?'currentColor':'none')+'" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round">'+shapes[k]+'</svg>'}
const logo='<img class="brandIcon" src="brand.png" width="38" height="38" alt="">';
function plate(a){
 // Classify locally. Only fixed drawing instructions and numbers enter the SVG.
 // The server namespaces IDs, so the artwork follows subject and title instead.
 const fold=value=>typeof value==='string'?value.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase():'';
 const topic=fold(a.topic), title=fold(a.title);
 const clues=topic+' '+title+' '+(Array.isArray(a.tags)?a.tags.slice(0,12).map(fold).join(' '):'');
 // All covers ship with the APK. Feed text never becomes a path or HTML attribute.
 if(/\brf\b|radiofrek|antenn|mikrovln/.test(topic)){
   const photo=/radom|novym krytem/.test(clues)?'cover':
     /vibrometr|vychylk/.test(clues)?'shaker':
     /tdm-mimo|vozik|doppler/.test(clues)?'radar':
     /fmcw|radar/.test(clues)?'road':
     /druzic|satelit/.test(clues)?'satellite':
     /fresnel|mikrovlnny spoj/.test(clues)?'towers':
     /polariza|osovy pomer/.test(clues)?'helix':
     /paprsek|svazk|anten|pole miri/.test(clues)?'antenna':
     /prevod modu|rozdilovy par|souhlasny signal/.test(clues)?'tracks':
     /sumov[ye]|\benr\b/.test(clues)?'noise':
     /pripravku|parametr s21/.test(clues)?'fixture':
     /aclr|dvema tony|spektralni analyzator/.test(clues)?'analyzer':
     /predistor|predzkres|\bdpd\b/.test(clues)?'rack':
     /kompres|p1db/.test(clues)?'power':
     /zesilovac|budic|lna\b|prevodnik/.test(clues)?'chip':'lab';
   return '<img src="'+photo+'.jpg" class="art photo '+photo+'" alt="" draggable="false">';
 }
 let hash=7;
 for(const c of topic+title)hash=(hash*31+c.charCodeAt(0))%65521;
 let motif, tone, variant=0;
 if(/\brf\b|radiofrek|antenn|anten[ay]|mikrovln|radar|\bvna\b|radio frequency|spektralni analy|spectrum analy/.test(clues)){
   tone=0;
   if(/paprsek|svazk|anten|beam|radar/.test(clues))motif='dish';
   else if(/zesilovac|lna\b|filtr|jitter|vzorkov|adc\b|zrcadl|kvadratur|\bmodulac|amplifier/.test(clues)){
     motif='chip';tone=/jitter|vzorkov|adc\b/.test(clues)?2:/lna\b|filtr|zesilovac|amplifier/.test(clues)?3:0;
     variant=tone===3?3:tone===0?2:0;
   }else{
     motif='scope';
     variant=/odraz|reflektometr|reflectometr/.test(clues)?1:/zpozden|delay|phase|fazov/.test(clues)?2:0;
     if(/\bsum|noise/.test(clues))variant=4;
     tone=variant===4?1:variant===1?2:0;
   }
 }else if(/^(vztahy|relationships)/.test(topic)){
   motif='talk';variant=/podekov|gratitude/.test(title)?2:/dveri|rozhovor/.test(title)?1:0;
   tone=[1,3,0][variant];
 }else if(/^(ze zivota|everyday life)/.test(topic)){
   motif='daily';variant=/kalendar|pasmo|calendar/.test(title)?2:/form[ay]|testa|recept/.test(title)?1:0;
   tone=[0,1,3][variant];
 }else if(/^(kuriozity|curiosities)/.test(topic)){
   motif='lens';variant=/vznasi|zvazit|vesmir/.test(title)?2:/chobotnice/.test(title)?1:0;
   tone=[3,0,2][variant];
 }else if(/hudb|music|zvuk|akusti|audio|sound/.test(clues)){
   motif='scope';tone=1;variant=3;
 }else if(/vesmir|astronom|hvezd|planet|kosm|space|paralax|galax|mapy|mapov|zemepis|geograf|geograph|navigac/.test(clues)){
   motif='orbit';variant=/mapy|mapov|zemepis|geograf|geograph|navigac/.test(clues)?1:0;tone=variant?3:2;
 }else if(/^(klima|climate|zeme\b|earth|geolog|prirod|art\b|umeni|krajina)|\bmore\b|ocean|zemetres|wave|vln[aeuy]/.test(clues)){
   motif='land';variant=/klima|climate|zemetres|geolog|zeme\b|prirod/.test(topic)?1:0;
   tone=/klima|climate/.test(topic)?2:variant?3:1;
 }else if(/statistik|statistic|ekonom|econom|finance|inflat|inflac|pravdepodobnost|procent|rozpocet|math|matemat/.test(clues)){
   motif='chart';variant=/ekonom|econom|finance|inflat|inflac|rozpocet/.test(clues)?1:0;
   tone=variant?3:/interval|prumer|average/.test(clues)?2:1;
 }else if(/^(cas|time|projek|project|management)|hodin|sekund|clock|prutok|throughput/.test(clues)){
   motif='clock';tone=/^(cas|time)|hodin|clock/.test(clues)?2:1;
 }else if(/^(data|it\b|algorit|computer|informat)|programov|algorit|robot|pocitac|software|neural|machine learning/.test(clues)){
   motif='chip';tone=/robot|algorit/.test(clues)?1:2;variant=1;
 }else if(/uceni|pamet|learning|histor|literatur|pramen|jazyk|language|text|knih|cteni|reading/.test(clues)){
   motif='book';tone=/histor|pramen/.test(topic)?1:/rozestup|za pul roku/.test(clues)?2:3;
 }else{
   motif=['orbit','book','clock','chart','land','chip'][hash%6];tone=(hash>>4)%4;
 }
 // Small bounded cache shared by the reader and library thumbnails. No feed data is retained.
 const cache=plate.cache||(plate.cache=new Map()), id=motif+tone+variant;
 if(cache.has(id))return cache.get(id);
 const [base,back,ink,glow]=[['#101c46','#19449e','#85ccff','#ff495d'],['#35154f','#853690','#ffd0af','#ff5970'],
   ['#0d2052','#2445ba','#9dd6ff','#ff995e'],['#241753','#4e36b3','#c1abff','#ff754a']][tone];
 const paper='#fffaff';
 const circle=(x,y,r,f)=>'<circle cx="'+x+'" cy="'+y+'" r="'+r+'" fill="'+f+'"/>';
 const fill=(d,f)=>'<path d="'+d+'" fill="'+f+'"/>';
 const line=(d,f,w=1,o=1)=>'<path d="'+d+'" stroke="'+f+'" stroke-width="'+w+'" opacity="'+o+'" fill="none"/>';
 const ring=(x,y,r,f,w=1,o=1)=>line('M'+(x-r)+' '+y+'a'+r+' '+r+' 0 1 0 '+2*r+' 0a'+r+' '+r+' 0 1 0 -'+2*r+' 0',f,w,o);
 const box=(x,y,w,h,r,f)=>'<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="'+r+'" fill="'+f+'"/>';
 const repeat=(n,draw)=>Array.from({length:n},(_,i)=>draw(i)).join('');
 let s='<svg class="art" preserveAspectRatio="xMidYMid slice" viewBox="0 0 420 184" aria-hidden="true" stroke-linecap="round" stroke-linejoin="round">'+box(0,0,420,184,0,base);
 // Pack each set of stars and grid lines into a single path.
 let seed=57826;
 const rand=()=>((seed=seed*16807%2147483647)/2147483647);
 const dots=['','','',''];
 for(let i=0;i<80;i++){
   const dot='M'+(rand()*420).toFixed(1)+' '+(rand()*184).toFixed(1)+'h.01';
   dots[(i%3?0:2)+(rand()>.5?1:0)]+=dot;
 }
 s+=dots.map((d,i)=>line(d,i<2?ink:glow,i%2?1.5:.65,.88)).join('');
 if(motif==='talk'){
   s+=ring(210,92,129,ink,1,.25)+ring(210,92,157,ink,1,.15);
   if(variant===2){
     s+=box(120,39,180,111,12,ink)+fill('M121 145L198 85Q210 76 222 85L299 145Z',back);
     s+=fill('M120 43L201 109Q210 116 219 109L300 43Q296 38 289 38H131Q124 38 120 43',paper);
   }else{
     s+=box(190,71,134,72,35,glow)+fill('M279 138l26 19-4-36',glow);
     s+=box(93,26,151,88,44,ink)+fill('M119 88l-9 44 47-27',ink);
     s+=repeat(3,i=>circle(258+18*i,111,4,paper));
   }
   if(variant===1)s+=repeat(3,i=>circle(141+28*i,70,7,base));
   else s+='<g transform="translate('+(variant===2?'210 91':'168 69')+')">'+
     fill('M0 26L-25 1C-44-22-12-36 0-17C12-36 44-22 25 1Z',glow)+'</g>';
 }else if(motif==='daily'){
   s+=circle(210,92,111,back)+circle(323,46,22,glow);
   s+=line('M47 148H367M66 158H183M201 158H313',ink,2,.48);
   if(variant===0){
     s+=box(158,18,104,128,9,paper)+line('M159 45H261M170 32H192',base,3);
     s+=circle(246,32,5,glow)+circle(210,94,40,ink)+circle(210,94,32,base);
     s+=fill('M179 95Q193 79 210 95T241 95A31 31 0 0 1 179 95',back);
     s+=circle(203,78,6,paper)+circle(220,88,3,paper)+circle(218,65,3,ink);
   }else if(variant===1){
     s+=box(118,129,184,10,5,ink)+box(137,74,146,55,7,glow)+box(137,98,146,9,1,ink);
     s+=fill('M137 83V67Q137 57 149 57H271Q283 57 283 67V84Q271 99 259 84Q247 73 235 84Q223 99 210 84Q197 73 185 84Q173 99 161 84Q149 73 137 83',paper);
     s+=repeat(5,i=>circle(154+i*28,49,9,glow));
   }else{
     s+=box(128,36,139,110,10,paper)+box(128,36,139,28,8,glow)+line('M158 25V47M236 25V47',ink,8);
     s+=repeat(12,i=>box(145+(i%4)*27,74+Math.floor(i/4)*22,14,12,2,ink));
     s+=circle(260,105,47,base)+circle(260,105,39,glow)+line('M260 79V105L278 116',paper,5);
   }
 }else if(motif==='lens'){
   s+=line(repeat(7,i=>'M0 '+(122+i*8)+'Q125 '+(32+i*8)+' 232 100T438 75'),ink,1,.29);
   if(variant===2){
     s+=circle(211,95,60,back)+fill('M214 35a60 60 0 0 1 0 120Q275 95 214 35',ink);
     s+='<g transform="rotate(-20 211 95)">'+line('M151 79C25 91 89 146 248 122S355 68 271 74',paper,5)+'</g>'+circle(299,33,16,glow);
   }else if(variant===1){
     s+=repeat(8,i=>line('M'+(176+i*10)+' 80q'+(i-3.5)*12+' 70 '+(i-3.5)*22+' 49t'+(i-3.5)*7+' -24',i%2?glow:ink,7));
     s+=circle(211,64,43,glow)+circle(194,74,10,paper)+circle(228,74,10,paper)+circle(196,74,5,base)+circle(230,74,5,base);
   }else{
     s+=box(103,23,214,129,4,ink)+box(113,33,194,109,1,back)+circle(162,68,22,glow);
     s+=fill('M114 126L216 48 260 97 282 81 306 105V141H114Z',base);
     s+=line('M271 111L311 151',glow,15)+circle(243,87,42,ink)+circle(243,87,35,base);
     s+=fill('M213 87Q243 55 273 87Q243 119 213 87',paper)+circle(243,87,13,glow)+circle(243,87,7,base);
   }
 }else if(motif==='dish'){
   // The original first card, including its sun and reflector angle.
   s+=line(repeat(16,i=>'M'+i*28+' 0v184')+repeat(7,i=>'M0 '+i*28+'h420'),back,1,.32);
   s+=line(repeat(9,i=>'M-28 '+(151+i*6)+'Q132 '+(72+i*3)+' 259 '+(159+i*3)+'T470 119'),ink,.8,.36);
   s+=circle(316,56,30,glow);
   s+=line(repeat(4,i=>'M'+(277-i*10)+' 56a'+(39+i*10)+' '+(39+i*10)+' 0 0 1 '+(78+i*20)+' 0'),glow,.75,.45);
   s+='<g transform="translate(152 110) rotate(-25.333)">';
   for(let i=1;i<6;i++)s+=line('M'+(20+i*20)+' -'+(6+i*10)+'q'+(12+i*4)+' '+(6+i*10)+' 0 '+(12+i*20),ink,1.4,.95-i*.105);
   s+=fill('M0 -63 Q-90 0 0 63Q-25 0 0-63',ink)+fill('M0 -63 Q-25 0 0 63Q26 0 0-63',back);
   s+=line(repeat(5,i=>'M-2 -60Q'+((i-2)*11)+' 0 -2 60'),ink,1,.65);
   s+=line('M-6 -44L34 0L-6 44M-18 0H35',paper,1.8)+circle(34,0,4,glow)+'</g>';
   s+=fill('M109 130L83 193H101L121 145L144 192H158L125 128Z',ink)+circle(117,131,8,base)+circle(117,131,4,glow);
 }else if(motif==='scope'){
   // A benchtop instrument. Peaks, reflected pulses, phase and beats use separate traces.
   s+=line(repeat(8,i=>'M-15 '+(100+6*i)+'Q52 '+(32+i*4)+' 118 92T258 94T438 '+(55+8*i)),ink,1,.35);
   s+=circle(294,62,54,glow)+ring(294,62,61,glow,1,.7);
   s+=box(99,34,222,127,16,back)+box(99,27,222,127,16,ink)+box(108,36,167,108,10,base);
   s+=line(repeat(7,i=>'M'+(126+i*22)+' 40v100')+repeat(5,i=>'M112 '+(50+i*20)+'h159'),ink,.8,.28);
   s+=line('M114 90H270M192 40V140',ink,1,.45);
   const traces=['M114 125l15 -2 7 -22 5 21 17 -2 10 -68 9 68h24l10 -68 9 68 16 2 6 -21 7 22 20 2',
     'M114 111H142L146 55L151 126L157 103L163 111H210L215 75L221 122L226 107L232 111H269',
     'M114 55L146 122V55L181 122V55L216 122V55L251 122V55L269 89',
     'M114 90q6 -82 13 0t13 0Q147 26 153 90t13 0q7 -24 13 0t13 0q6 -18 13 0t13 0q7 -63 13 0t13 0q6 -84 13 0t12 0',
     'M114 122l6 -4 5 5 7 -6 6 2 5 -11 4 5 6 -17 5 6 7 -40 6 -14 5 25 6 20 5 -5 5 13 6 -4 5 10 5 -6 4 7 6 -26 6 29 5 -4 6 8 4 -3 8 5 5 -5 5 4 6 -2 5 4'];
   if(variant===3)s+=line('M114 49Q149 44 192 90Q229 47 268 49M114 131Q149 136 192 90Q229 133 268 131',ink,1.6,.78);
   s+=line(traces[variant],glow,7,.13)+line(traces[variant],glow,2.7);
   s+=circle(298,60,14,base)+circle(298,60,9,back)+line('M298 60l5 -9',paper,2.5);
   s+=circle(298,99,10,base)+circle(298,99,5,glow)+line('M289 126h18M289 132h18',base,3);
   s+=line('M121 161v4h21v-4M276 161v4h21v-4',ink,3);
 }else if(motif==='chip'){
   // Printed tracks run out from a chip rotated on the board.
   s+='<g transform="translate(210 92) rotate(-16)">';
   const traces='M58 -36h22l22 -22h43l18 -18h100M58 -24h28l18 -18h58M58 -12h52l22 -22h90M58 0h83l19 -19h108M58 12h38l27 27h158M58 24h24l38 38h103M58 36h17l19 19';
   const pins=repeat(9,i=>'M51 '+(i*11-44)+'h14');
   const side=line(traces,ink,1.4,.58)+line(pins,glow,5)+circle(162,-42,4,glow)+circle(94,55,4,ink)+circle(141,0,4,ink);
   for(let i=0;i<4;i++)s+='<g transform="rotate('+(90*i)+')">'+side+'</g>';
   s+=box(-54,-54,108,108,11,ink)+box(-50,-50,100,100,9,back)+box(-38,-38,76,76,7,base)+circle(-43,-43,3,paper);
   if(variant===3){
     s+=line('M-32 0H32',ink,3)+fill('M-20 -24V24L25 0Z',glow);
     s+=line('M-13 1h5l4 -8 6 13 4 -5h4',base,2.5);
   }else if(variant===2){
     s+=line('M-30 0H30M0 -30V30',ink,1.3,.7);
     s+=line('M-21 -21H21V21H-21Z',ink,1.8);
     for(const x of [-21,21])for(const y of [-21,21])s+=circle(x,y,5,glow);
   }else if(variant){
     s+=line('M-24 23V-22H22V22H-9V-7H9M-24 23L22 -22',ink,2.5);
     for(const [x,y] of [[-24,23],[-24,-22],[22,-22],[22,22],[-9,-7]])s+=circle(x,y,5,glow);
   }else{
     s+=box(-29,-29,34,34,4,glow)+box(10,-29,19,34,4,ink)+box(-29,10,58,19,4,ink);
     s+=line('M-22 -21h19M-22 -14h19M-22 -7h11M-21 16v7M-13 16v7M-5 16v7M3 16v7M11 16v7M19 16v7',base,2);
   }
   s+='</g>';
 }else if(motif==='book'){
   s+=circle(212,79,53,glow)+ring(212,79,61,glow,1,.7)+ring(212,79,69,glow,1,.4);
   s+=line(repeat(7,i=>'M-20 '+(152+i*6)+'Q74 '+(63+7*i)+' 214 162Q319 '+(52+8*i)+' 442 '+(143+6*i)),ink,.8,.48);
   s+=fill('M98 68Q151 54 210 97Q275 55 322 68L331 156Q263 145 210 170Q151 146 89 156Z',back);
   s+=fill('M104 69Q152 63 210 103Q262 63 316 69L320 148Q259 139 210 162Q157 139 100 148Z',ink);
   s+=fill('M119 47Q167 43 210 85Q253 43 301 47L307 138Q255 130 210 159Q164 130 113 138Z',paper);
   s+=fill('M210 85Q253 43 301 47L307 138Q255 130 210 159Z',ink);
   s+=line(repeat(6,i=>'M132 '+(67+i*10)+'q34 2 63 24M225 '+(91+i*10)+'q27 -22 62 -24'),base,1.4,.45);
   s+=fill('M255 57q10 -4 20 -6l3 64 -11 -7 -10 12Z',glow);
   s+=line('M210 86v74M96 154q65 -9 114 14q47 -23 114 -14',base,2);
   s+=fill('M208 22l4 14 14 4 -14 4 -4 14 -4 -14 -14 -4 14 -4Z',paper);
 }else if(motif==='orbit'){
   s+=line(repeat(5,i=>'M-10 '+(113+13*i)+'Q158 '+(196-6*i)+' 429 '+(7+5*i)),ink,.9,.36);
   s+='<g transform="translate(210 92) rotate(-18)">';
   s+=ring(0,0,79,ink,1,.4)+circle(0,0,68,ink)+fill('M-24 -63A68 68 0 1 1 -24 63Q44 0 -24 -63',back);
   if(variant){
     s+=line('M-67 0h134M0 -67v134M-60 -31Q0 -18 60 -31M-60 31Q0 18 60 31M0 -67C-51 -67 -51 67 0 67C51 67 51 -67 0 -67',ink,1.7);
     s+=line('M-67 0h59M-60 -31Q-45 -27 -22 -25M-60 31Q-45 27 -22 25M-25 -53C-46 -28 -46 28 -25 53',back,1.7);
     s+=line('M-90 14Q-14 -73 68 -19',glow,3)+circle(-90,14,5,glow)+circle(68,-19,5,glow);
   }else{
     s+=line('M-44 -52Q0 -45 44 -52M-63 -24Q0 -15 63 -24M-59 35Q0 44 59 35',base,6,.45);
     s+=fill('M-67 -15C-200 -7 -137 27 0 27S201 -7 67 -15L68 -8C169 1 91 14 0 14S-169 1 -68 -8Z',glow);
     s+=line('M-69 -20C-223 -6 -139 34 0 34S222 -6 69 -20',paper,1.4);
   }
   s+='</g>'+circle(307,39,13,glow)+circle(105,138,6,ink)+ring(307,39,19,glow,1,.65);
 }else if(motif==='land'){
   s+=circle(272,66,45,glow)+ring(272,66,52,glow,1,.65);
   s+=fill('M0 128L86 84 127 101 192 31 228 75 250 69 296 102 344 73 420 121V184H0Z',back);
   s+=fill('M129 99L192 31 228 75 211 66 219 89 191 64 169 89 175 70Z',paper);
   s+=fill('M60 131L192 31 173 75 184 68 167 119 269 95 352 67 420 103V184H0V105Z',ink);
   if(variant){
     s+=fill('M0 106L58 85 115 106 151 94 225 128 290 112 352 109 420 83V184H0Z',base);
     s+=line(repeat(8,i=>'M-15 '+(110+i*8)+'Q93 '+(78+i*10)+' 206 '+(133+i*6)+'T433 '+(87+i*11)),ink,1.1,.65);
     s+=line('M241 144h61M248 150h32M255 156h13',glow,2);
   }else{
     s+=fill('M-5 41C91 21 130 141 201 127C270 116 255 33 331 46Q289 53 302 97Q352 75 425 105V185H-5Z',base);
     s+=fill('M-5 55C68 12 128 155 204 134C271 115 257 30 339 46L313 55 319 64 298 60 300 73 281 72C248 169 179 180 104 112Q33 49 -5 72Z',paper);
     s+=line(repeat(5,i=>'M-5 '+(82+i*13)+'C83 '+(50+i*19)+' 109 '+(176+i*11)+' 201 '+(154+i*8)+'S327 '+(68+i*11)+' 430 '+(110+i*11)),ink,1.6);
     s+=circle(283,42,4,paper)+circle(268,50,2,paper)+circle(300,31,3,paper);
   }
 }else if(motif==='chart'){
   s+=line(repeat(13,i=>'M'+(54+26*i)+' 35v119')+repeat(6,i=>'M50 '+(44+22*i)+'H371'),ink,1,.19);
   const heights=variant?[19,30,22,47,63,53,87,104]:[11,29,60,94,94,60,29,11];
   s+=heights.map((h,i)=>box(95+29*i,153-h,23,h,4,i===4?glow:i%2?ink:back)).join('');
   s+=line('M70 154H349',paper,2);
   if(variant){
     s+=line('M61 114L129 86 165 99 222 56 251 69 328 17M305 17H328V39',glow,3);
     s+=circle(129,86,5,glow)+circle(222,56,5,glow);
   }else{
     s+=line('M45 144C141 144 141 28 208 28S275 144 374 144',glow,3.5);
     s+=line('M208 29V154',paper,1.5)+circle(208,29,6,glow)+circle(208,29,2.5,base);
   }
 }else{
   s+=line(repeat(8,i=>'M-12 '+(87+i*11)+'Q77 '+(166+i*4)+' 213 93T435 '+(63+i*10)),ink,1,.52);
   s+=circle(210,92,76,back)+ring(210,92,69,ink,2)+circle(210,92,63,base);
   s+='<g transform="translate(210 92)">'+repeat(12,i=>'<path transform="rotate('+(30*i)+')" d="M0 -56v'+(i%3?6:11)+'" stroke="'+ink+'" stroke-width="'+(i%3?2:4)+'"/>');
   s+=line('M-25 -16L0 0L31 -32',paper,5)+line('M-14 -15L35 38',glow,2)+circle(0,0,7,glow)+circle(0,0,3,base)+'</g>';
   s+=circle(301,54,17,glow)+ring(301,54,22,glow,1,.8)+circle(109,120,7,ink);
 }
 s+='</svg>';cache.set(id,s);return s;
}
