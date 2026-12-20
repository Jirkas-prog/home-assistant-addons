"""Bundle the production frontend with a memory-only demo API outside the add-on."""
from pathlib import Path
import base64
import re

project = Path(__file__).resolve().parents[1]
src = project / "app"
web = src / "static"
manifest = (src.parent / "config.yaml").read_text(encoding="utf-8")
version = re.search(r'^version:\s*"([\d.]+)"', manifest, re.M)[1]
shell = (web / "index.html").read_text(encoding="utf-8")
css = (web / "styles.css").read_text(encoding="utf-8") + """
.demo{position:fixed;inset:auto 0 0;z-index:10;text-align:center;padding:6px 12px;font-size:12px;
      background:var(--tint);color:var(--acc);border-top:1px solid var(--line)}
html[lang=cs] .demo [lang=en],html[lang=en] .demo [lang=cs]{display:none}
.rail{bottom:42px}.workspace{padding-bottom:100px}
.demo button{display:inline-flex;margin-left:12px;padding:4px 12px}.demo button[hidden]{display:none}
"""
banner = """<aside class="demo"><span lang="cs">Náhled · Ukázková data · Žádné disky se nemění</span>
<span lang="en">Preview · Sample data · No drives are changed</span>
<button id="demo-remount" class="primary" hidden><span lang="cs">Simulovat připojení v HA</span>
<span lang="en">Simulate remount in HA</span></button></aside>"""
license_text = base64.b64encode((src.parent / "licenses/restic.txt").read_bytes()).decode()
js = ""
for script in re.findall(r'<script defer src="([\w.]+)"></script>',shell):
    js += (web / script).read_text(encoding="utf-8") + "\n"
js = js.replace('href="restic-license"', 'href="data:text/plain;base64,' + license_text + '" download="restic.txt"')
for name in ("dm-sans-latin.woff2", "dm-sans-latin-ext.woff2"):
    encoded = base64.b64encode((web / name).read_bytes()).decode("ascii")
    css = css.replace("./" + name, "data:font/woff2;base64," + encoded)
ofl = (src.parent / "licenses/dm-sans-LICENSE.txt").read_text(encoding="utf-8")
shell = shell.replace("</head>", "<!--\n" + ofl + "\n-->\n</head>")
shell = re.sub(r'<script defer src="[\w.]+"></script>', '', shell)
shell = shell.replace('<link rel="stylesheet" href="styles.css">', '<style>' + css + '</style>')
mock = r"""
((setup,replacing,live) => {
 const source='/media/Data_4TB', target='/share/Backup_6TB';
 const entries=[18,17,16,15,14,13,12,6].map((day,i)=>({
    id:String(100+i).padStart(32,'0'),
    time:'2026-12-'+String(day).padStart(2,'0')+'T00:00:00Z',
    archive:'HA/ha-202612'+String(day).padStart(2,'0')+'T000000Z-'+(456732423+i).toString(16)+'.tar',
    size:(1.62-i*.01)*1e9,added:[8.4,2.1,14.7,4.6,1.8,12.4,3.8,7.3][i]*1e9,
    snapshot:['ab184e72','4d39a1e2','6fa17c98','ecaf195f','b145c710','ae831e55','afe92312','d9dc28a0'][i].repeat(8),source,target,sources:[source]
 }));
 const model={
    native:{status:setup?'offered':'connected',host:'restic-backup.example.invalid',preview:true},
    telemetry:{status:'disabled'},
    config:{source:setup?'':source,target:setup?'':target,enabled:!setup,schedule:'01:00',reserve_gb:50,accepted:!setup},
    mounts:[{path:source,total:4e12,free:1.14e12,writable:false,dev:1},
            {path:target,total:6e12,free:setup?5.99e12:2.76e12,writable:true,dev:2}],
    system:{total:1e12,free:820e9},setup:setup?'new':'ready',now:'2026-12-18T12:15:00+01:00',scheduled:'2026-12-18',
    warning:'',version:'VERSION_HERE',restic:'restic 0.20.0',ready:!setup,history:setup?[]:entries,
    job:setup?{action:'idle',status:'idle',running:false,logs:[]}:
       {action:'backup',running:false,status:'success',started:entries[0].time,
        message:'Backup complete',progress:100,logs:['Preparing the Home Assistant archive','Backing up the data disk','Backup complete']}
 };
 const spare={path:'/share/Restore_4TB',total:3.992e12,free:3.916e12,filesystem:'ext4',writable:true,dev:3};
 const start=Date.now();
 if(live){
   const end=document.createElement('button');
   end.className='soft';
   end.innerHTML='<span lang="cs">Vyzkoušet pravidla</span><span lang="en">Try the rules</span>';
   end.onclick=()=>{
     live=false;end.remove();
     model.job={running:false,action:'idle',status:'idle',logs:[]};
     refresh(true).then(()=>navigate('plan'));
   };
   document.querySelector('.demo').append(end);
 }
 if(!setup)model.mounts.push({...spare});
 if(replacing){
   model.mounts=model.mounts.filter(m=>m.path!==source);
   model.mounts.push({...spare,path:'/share/Small_2TB',total:2e12,free:1.96e12,dev:4});
   model.setup='offline';model.ready=false;
 }
 const remount=document.getElementById('demo-remount');
 remount.addEventListener('click',()=>{
   const r=model.replacement;
   if(r?.status!=='verified')return;
   model.mounts=model.mounts.filter(m=>m.path!==r.source);
   const disk=model.mounts.find(m=>m.path===r.destination);
   disk.path=r.source;disk.writable=r.source.startsWith('/share/');
   r.can_finish=true;remount.hidden=true;model.setup='ready';refresh(true);
 });
 window.fetch=async(path,options={})=>{
   const action=path.slice(4);
   if(action==='state'){
     const c=model.config;
     if(live){
       const elapsed=7650+Math.floor((Date.now()-start)/1000)%7200,rate=34500000,total=961000000000;
       model.now=new Date().toISOString();
       model.scheduled=model.now.slice(0,10);
       model.job={action:'backup',running:true,status:'running',target,elapsed_seconds:elapsed,
         started:new Date(Date.now()-elapsed*1000).toISOString(),logs:['Home Assistant archive verified','Restic backup'],
         phases:{
           archive:{status:'success',message:'Home Assistant archive verified',progress:100,
             metrics:{basis:'verify',elapsed_seconds:1682,bytes_done:21800000000,total_bytes:21800000000}},
           data:{status:'running',message:'Restic backup',sources:[source],progress:elapsed*rate/total*100,
             metrics:{basis:'processed',elapsed_seconds:elapsed,bytes_done:rate*elapsed,total_bytes:total,
             bytes_per_second:rate,eta_seconds:Math.ceil(total/rate-elapsed)}}
         }};
     }
     model.jobs=c.jobs||(c.source?[{source:c.source,target:c.target,enabled:true}]:[]);
     model.targets=Object.fromEntries(model.jobs.filter(j=>j.target).map(j=>[j.target,model.mounts.some(m=>m.path===j.source)?'ready':'offline']));
     model.direct=Object.fromEntries(Object.keys(model.targets).map(p=>[p,{mode:'direct',transport:'usb',location:p.split('/').pop()}]));
     return Response.json(model);
   }
   if(!options.body)return Response.json({error:'Demo'},{status:404});
   const payload=JSON.parse(options.body);
   if(action==='plan-restore'){
     const chosen=model.history.find(r=>r.id===payload.id);
     const disk=model.mounts.find(m=>m.path===payload.destination);
     const bytes=2.86e12-model.history.indexOf(chosen)*2.1e9,required=bytes+2.55e9;
     const fits=disk.free>=required;
     const plan={...payload,token:'preview',time:chosen.time,bytes,required,items:1453267,free:disk.free,
       fits,reason:fits?'':'space'};
     model.job={running:false,action,status:'success',plan,logs:['Checking restore size','Restore plan ready']};
   }
   else if(action==='finish-replacement'||action==='cancel-replacement'){
     remount.hidden=true;model.replacement=null;
     model.ready=model.mounts.some(m=>m.path===model.config.source);
     model.job={running:false,action:'idle',status:'idle',logs:[]};
   }
   else if(action==='config')model.config=payload;
   else if(action==='manage'){
     const c=payload.config,first=c.jobs.find(j=>j.target)||c.jobs[0];
     model.config={policy:model.config.policy,...c,source:first?.source||'',target:first?.target||''};
     model.ready=c.jobs.some(j=>j.enabled);
     model.setup=c.accepted?'ready':c.jobs.length?'waiting':'new';
     model.history=entries.filter(e=>c.jobs.some(j=>j.target===e.target));
     model.job={running:false,action,status:'success',logs:['Drive settings saved']};
   }
   else if(['setup','backup','check','restore'].includes(action)){
     const plan=payload.token&&model.job.plan;
     if(plan){
       model.config.enabled=false;model.ready=false;
       model.replacement={...plan,status:'restoring',can_finish:false};
     }
     const script={
       setup:['Checking source and backup drives','Creating the backup folders and recovery key','Initializing the Restic repository','Checking Restic repository and backup history','Restic setup complete'],
       backup:['Preparing the Home Assistant archive','Backing up the data disk','Restic backup','Backup complete'],
       check:['Checking repository structure and all data blocks','Checking Home Assistant archives','Verification complete'],
       restore:['Restic restore','Restic restore','Restored and verified: '+(plan?plan.destination:payload.destination+'/restored/example')]
     }[action];
     let current=0;
     model.job={running:true,action,status:'running',message:script[0],logs:[script[0]],started:model.now,progress:5};
     const interval=setInterval(()=>{
       current++;model.job.progress=Math.round(100*current/(script.length-1));
       model.job.message=script[current];model.job.logs.push(script[current]);
       if(current===script.length-1){
         clearInterval(interval);
         if(action==='setup'){model.config=payload.config;model.setup='ready';model.ready=true}
          if(plan){
            model.replacement.status='verified';
            model.mounts.find(m=>m.path===plan.destination).free-=plan.bytes;
            remount.hidden=false;
          }
         if(action==='backup'){
           if(!model.history.length)model.mounts.find(m=>m.path===model.config.target).free=3.12e12;
           model.history=[{...entries[0],source:model.config.source,time:model.now},...model.history.slice(1)];
           if(model.mounts.length===2)model.mounts.push({...spare});
         }
         model.job.status='success';model.job.running=false;
       }
     },790);
   }else return Response.json({error:'Demo'},{status:400});
   return Response.json({ok:true});
 };
 if(replacing)window.addEventListener('load',async()=>{await refresh(true);navigate('drives')});
})(SETUP_HERE,REPLACING_HERE,LIVE_HERE);
""".replace("VERSION_HERE", version)
for name, setup in [('setup', 'true'), ('demo', 'false'), ('replacement', 'false'), ('live', 'false')]:
    example = mock.replace('SETUP_HERE', setup).replace('REPLACING_HERE', str(name == "replacement").lower())
    example = example.replace('LIVE_HERE', str(name == 'live').lower())
    content = shell.replace('</body>', banner + '<script>\n' + example
                            + '\n' + js + '</script></body>')
    out = project / "artifacts" / f"Restic-Backup-{name}.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(content, encoding="utf-8")
    print(out)
