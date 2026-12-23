"""Bundle the production frontend with a memory-only demo API outside the add-on."""
from pathlib import Path
import base64
import re

project = Path(__file__).resolve().parents[1]
src = project / "app" if (project / "app").is_dir() else project / "ha_restic" / "app"
web = src / "static"
manifest = (src.parent / "config.yaml").read_text(encoding="utf-8")
version = re.search(r'^version:\s*"([\d.]+)"', manifest, re.M)[1]
shell = (web / "index.html").read_text(encoding="utf-8")
links = r'<link rel="stylesheet" href="([\w.-]+)">'
css = "\n".join((web / name).read_text(encoding="utf-8") for name in re.findall(links, shell)) + """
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
js = ""
for script in re.findall(r'<script defer src="([\w.-]+)"></script>',shell):
    js += (web / script).read_text(encoding="utf-8") + "\n"
for name in ("dm-sans-latin.woff2", "dm-sans-latin-ext.woff2"):
    encoded = base64.b64encode((web / name).read_bytes()).decode("ascii")
    css = css.replace("./" + name, "data:font/woff2;base64," + encoded)
ofl = (src.parent / "licenses/dm-sans-LICENSE.txt").read_text(encoding="utf-8")
shell = shell.replace("</head>", "<!--\n" + ofl + "\n-->\n</head>")
shell = re.sub(r'<script defer src="[\w.-]+"></script>', '', shell)
shell = re.sub(links, '', shell).replace('</head>', '<style>' + css + '</style></head>')
mock = r"""
((setup,replacing,live,legacy,review,checks,rescue,manage,progress) => {
 const source='/media/Data_4TB', target='/share/Backup_6TB';
 const entries=[18,17,16,15,14,13,12,6].map((day,i)=>{
   const id='d4b8d1c26ac54013a915'+String(100+i).padStart(12,'0');
   return {id,source,target,sources:[source],format:'files',
     time:'2026-12-'+String(day).padStart(2,'0')+'T00:00:00Z',
     archive:'Home_Assistant/ha-202612'+String(day).padStart(2,'0')+'T000000Z-'+(456732423+i).toString(16)+'.tar',
     size:Math.round((1.62-i*.01)*1e9),folders:{[source]:'Data_4TB'},files:1453267-i*240,bytes:2.86e12-i*2.1e9};
 });
 let history=setup||legacy?[]:entries;
 const unassigned={entity:'',status:'unknown',reason:'not_configured',checked:null};
 const sampleSmart={status:'ok',reason:'',checked:'2026-12-18T02:15:00Z'};
 const smart={system:{...sampleSmart,entity:'binary_sensor.system_ssd_smart'},
    [source]:{...unassigned},[target]:{...sampleSmart,entity:'sensor.backup_smart'}};
 const model={
    format:'files',file_backup_ready:!legacy,
    local_folders:['/media','/share'].map(path=>({path,dev:20,total:1e12,free:6.4e11,writable:false,local_folder:true,filesystem:'ext4'})),
    maintenance:{config:{integrity:true,sample:true,smart:true,notify:true},disks:{},
      suggestions:['binary_sensor.system_ssd_smart','binary_sensor.data_smart','sensor.backup_smart'],
      last:history.length?{
        integrity:{time:'2026-12-06T07:13:00Z',status:'ok',files:1453027,bytes:2.86e12},
        sample:{time:'2026-12-01T02:02:00Z',status:'ok',files:3,bytes:12070000},
        smart:{time:sampleSmart.checked,status:'unknown'}
      }:{}},
    native:{status:setup?'offered':'connected',host:'drive-backup.example.invalid',preview:true},
    telemetry:{status:'disabled'},
    config:{source:setup?'':source,target:setup?'':target,enabled:!setup&&!legacy,schedule:'01:00',reserve_gb:50,accepted:!setup},
    mounts:[{path:source,total:4e12,free:1.14e12,writable:false,dev:1},
            {path:target,total:6e12,free:setup?5.99e12:legacy?3.11e12:2.76e12,writable:true,dev:2}],
    system:{total:1e12,free:820e9},setup:setup?'new':'ready',now:'2026-12-18T12:15:00+01:00',scheduled:'2026-12-18',
    warning:'',version:'VERSION_HERE',ready:!setup&&!legacy,history,
    job:setup||legacy?{action:'idle',status:'idle',running:false,logs:[]}:
       {action:'backup',running:false,status:'success',started:history[0].time,
        message:'Backup complete',progress:100,logs:['Preparing the Home Assistant archive','Copying data files','Backup complete']}
 };
 const archiveFolders={};
 if(manage){
   model.config.jobs=[source,'/media','/share'].map(path=>({source:path,target,enabled:true}));
   for(const row of entries){
     row.sources=[source,'/media','/share'];
     Object.assign(row.folders,{'/media':'HA_Media','/share':'HA_Share'});
   }
 }
 if(review)model.job={action:'backup',status:'error',running:false,logs:['Large changes require confirmation.'],
   target,message:'Large changes require confirmation.',review:{target,changeset:'a'.repeat(64),added:128,changed:342,deleted:2104}};
 if(rescue){
   const message='Incomplete backup. Could not read all source files.';
   model.job={action:'backup',status:'error',running:false,logs:[message],target,message,
     read_errors:[{target,dry_run:true,counts:{io:2},examples:[{path:'Data_4TB/Example/video.mp4',reason:'io',during:'scan'}]}]};
 }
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
   const action=path.slice(4).split('?')[0];
   if(action==='state'){
     const c=model.config;
     if(live){
       const elapsed=7650+Math.floor((Date.now()-start)/1000)%7200,rate=34500000,total=961000000000;
       model.now=new Date().toISOString();
       model.scheduled=model.now.slice(0,10);
       model.job={action:'backup',running:true,status:'running',target,elapsed_seconds:elapsed,
         started:new Date(Date.now()-elapsed*1000).toISOString(),logs:['Home Assistant archive verified','Copying data files'],
         phases:{
           archive:{status:'success',message:'Home Assistant archive verified',progress:100,
             metrics:{basis:'verify',elapsed_seconds:1682,bytes_done:21800000000,total_bytes:21800000000}},
           data:{status:'running',message:'Copying data files',sources:[source],progress:elapsed*rate/total*100,
             metrics:{basis:'copy',elapsed_seconds:elapsed,bytes_done:rate*elapsed,total_bytes:total,
             files_done:52400+Math.floor((elapsed-7650)*2),total_files:209500,
             bytes_per_second:rate,eta_seconds:Math.ceil(total/rate-elapsed)}}
         }};
     }
     model.jobs=c.jobs||(c.source?[{source:c.source,target:c.target,enabled:true}]:[]);
     const disks=new Set(['system',...model.jobs.flatMap(j=>[j.source,j.target]).filter(p=>p&&!['/media','/share'].includes(p))]);
     model.maintenance.disks=Object.fromEntries([...disks].map(path=>[path,smart[path]||unassigned]));
     model.targets=Object.fromEntries(model.jobs.filter(j=>j.target).map(j=>[j.target,[...model.mounts,...model.local_folders].some(m=>m.path===j.source)?'ready':'offline']));
     model.direct=Object.fromEntries(Object.keys(model.targets).map(p=>[p,{mode:'direct',transport:'usb',location:p.split('/').pop(),folders:archiveFolders[p]||[]}]));
     if(progress){
       const seconds=Math.floor((Date.now()-start)/1000),rate=43800000,total=2800000000000;
       const done=Math.min(total-1,1624000000000+seconds*rate),percent=Math.min(99,Math.floor(done*100/total));
       const copied=Math.min(374999,217500+seconds*4);
       const message='Rescuing readable files: '+copied+' files, '+done+' bytes, 22 skipped';
       model.job={running:true,action:'rescue',status:'running',target,sources:[source],elapsed_seconds:37211+seconds,
         message,logs:[message],progress:percent,phases:{archive:{status:'success',progress:100,message:'Home Assistant archive verified'},
           data:{sources:[source],status:'running',message,progress:percent,metrics:{basis:'copy',bytes_done:done,total_bytes:total,
             files_done:copied,total_files:375000,bytes_per_second:rate,eta_seconds:Math.ceil((total-done)/rate),eta_reason:null}}}};
     }
     return Response.json(model);
   }
   if(!options.body)return Response.json({error:'Demo'},{status:404});
   const payload=JSON.parse(options.body);
   if(action==='direct'&&payload.action==='folders'&&!payload.folders.includes('share')){
     archiveFolders[payload.target]=payload.folders;
     return Response.json({ok:true});
   }
   if(action==='file-mode'&&payload.accepted===true){
     model.file_backup_ready=true;model.ready=true;model.config.enabled=false;
     model.job={running:false,action:'idle',status:'idle',logs:[]};
     return Response.json({saved:true});
   }
   if(action==='backup'&&(!model.file_backup_ready||model.job.review&&
       (payload.target!==target||payload.changeset!==model.job.review.changeset)))return Response.json({error:'Large changes require confirmation.'},{status:409});
   if(action==='maintenance')model.maintenance.config=payload;
   else if(action==='smart'){
     smart[payload.path]={...unassigned,entity:payload.entity,reason:payload.entity?'pending':'not_configured'};
   }
   else if(action==='plan-restore'){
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
     model.history=history.filter(e=>c.jobs.some(j=>j.target===e.target));
     model.job={running:false,action,status:'success',logs:['Drive settings saved']};
   }
   else if(['setup','backup','check','quick-check','restore','test-restore','check-smart','rescue'].includes(action)){
     const plan=payload.token&&model.job.plan;
     if(plan){
       model.config.enabled=false;model.ready=false;
       model.replacement={...plan,status:'restoring',can_finish:false};
     }
     const script={
       setup:['Checking source and backup drives','Preparing file backup folders','Verifying the selected backup disk','Setup complete'],
       backup:['Preparing the Home Assistant archive','Backing up the data disk','Copying data files','Backup complete'],
       check:['Checking file backups','Checking Home Assistant archives','Verification complete'],
       'quick-check':['Checking backup structure and samples','Quick check complete'],
       'test-restore':['Testing sample restore','Restore test complete'],
       'check-smart':['Checking SMART sensors','SMART check complete'],
       rescue:['Saving readable files outside backup history','Rescuing readable files','Rescue copy is incomplete. See the report on the backup drive.'],
       restore:['Restoring data files','Restored and verified: '+(plan?plan.destination:payload.destination+'/restored/example')]
     }[action];
     let current=0;
     model.job={running:true,action,status:'running',message:script[0],logs:[script[0]],started:model.now,progress:5};
     const interval=setInterval(()=>{
       current++;model.job.progress=Math.round(100*current/(script.length-1));
       model.job.message=script[current];model.job.logs.push(script[current]);
       if(current===script.length-1){
         clearInterval(interval);
         if(action==='setup'){
           model.config=payload.config;model.setup='ready';model.ready=true;
           if(payload.local_sources)model.config.jobs=[model.config.source,...Object.keys(payload.local_sources)]
             .map(path=>({source:path,target:model.config.target,enabled:true}));
         }
         const last=model.maintenance.last;
         if(action==='check')last.integrity={time:model.now,status:'ok',mode:'full',files:1453267,bytes:2.86e12};
         if(action==='quick-check'){
           model.job.quick={status:'ok',sets:2,archives:2,samples:2,bytes:47620,unfinished:0,skipped:0,missing:0,limited:false};
           last.integrity={time:model.now,mode:'quick',...model.job.quick};
         }
         if(action==='test-restore')last.sample={time:model.now,status:'ok',files:3,bytes:14000000};
         if(action==='check-smart'){
           for(const [path,row] of Object.entries(model.maintenance.disks)){
             if(row.entity)smart[path]={...row,status:'ok',reason:'',checked:model.now};
           }
           const missing=Object.values(model.maintenance.disks).some(row=>!row.entity);
           last.smart={time:model.now,status:missing?'unknown':'ok'};
         }
          if(plan){
            model.replacement.status='verified';
            model.mounts.find(m=>m.path===plan.destination).free-=plan.bytes;
            remount.hidden=false;
          }
         if(action==='backup'){
           if(!model.history.length)model.mounts.find(m=>m.path===model.config.target).free-=entries[0].bytes+entries[0].size;
           history=[{...entries[0],source:model.config.source,time:model.now},...history.filter(r=>r.id!==entries[0].id)];
           model.history=history;
           if(model.mounts.length===2)model.mounts.push({...spare});
         }
         model.job.status='success';model.job.running=false;
         if(action==='rescue'){
           const folder=target+'/Zalohy/Obnova/Zachrana-2026-12-18_121500-abc12345';
           const result={folder,files:1453265,bytes:2.85e12,skipped:2,archive:folder+'/Home_Assistant/ha-example.tar'};
           Object.assign(model.job,{status:'error',rescue:result,target,finished:model.now});
           model.last_rescue={...result,target,time:model.now};
         }
       }
     },790);
   }else return Response.json({error:'Demo'},{status:400});
   return Response.json({ok:true});
 };
 if(replacing||manage)window.addEventListener('load',async()=>{await refresh(true);navigate('plan')});
 if(checks)window.addEventListener('load',async()=>{await refresh(true);navigate('maintenance')});
})(SETUP_HERE,REPLACING_HERE,LIVE_HERE,LEGACY_HERE,REVIEW_HERE,CHECKS_HERE,RESCUE_HERE,MANAGE_HERE,PROGRESS_HERE);
""".replace("VERSION_HERE", version)
for name in ('setup', 'demo', 'replacement', 'live', 'legacy', 'review', 'checks', 'rescue', 'manage', 'progress'):
    example = mock
    for mode in ('setup', 'replacement', 'live', 'legacy', 'review', 'checks', 'rescue', 'manage', 'progress'):
        marker = 'REPLACING_HERE' if mode == 'replacement' else mode.upper() + '_HERE'
        example = example.replace(marker, str(name == mode).lower())
    content = shell.replace('</body>', banner + '<script>\n' + example
                            + '\n' + js + '</script></body>')
    out = project / "artifacts" / f"Drive-Backup-{name}.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(content, encoding="utf-8")
    print(out)
