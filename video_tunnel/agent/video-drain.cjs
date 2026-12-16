// Invoked in Immich by the Terminal agent. Use the installed BullMQ pause script,
// never change a job, its lock or the queue's concurrency. The keepalive is a
// separate process from the worker we recover, so a lost agent releases intake.
'use strict';
const Redis = require('ioredis');
const { pause } = require('bullmq/dist/cjs/scripts');
const { randomUUID } = require('node:crypto');
const { createInterface } = require('node:readline');
const [action, token] = process.argv.slice(1);
if (!['hold','cleanup','test'].includes(action) || !/^[a-f0-9]{32}$/.test(token)) throw Error('Invalid operation');
if (pause.keys !== 7 || !pause.content.includes('KEYS[7]') || !pause.content.includes('XADD')
    || !pause.content.includes('RENAME') || pause.content.includes('ARGV[2]')) throw Error('Unsupported BullMQ pause');
const db = new Redis({host:'127.0.0.1', port:6379, maxRetriesPerRequest:1, connectTimeout:3000, commandTimeout:5000});
db.on('error',()=>{});
const prefix = action==='test' ? 'expander_test_'+randomUUID()+':' : 'immich_bull:videoConversion:';
const lua = [
  'local function native()',
  pause.content,
  'end',
  `
local call=redis.call
local owner=KEYS[8]
local paused=call("HEXISTS",KEYS[3],"paused")==1
local token=ARGV[2]
if ARGV[3]=='hold' then
  if paused or call('EXISTS',owner)==1 or call('EXISTS',KEYS[2])==1 then return 'manual' end
  native()
  local ev=call('XREVRANGE',KEYS[5],'+','-','COUNT',1)[1]
  call('SET',owner,token..':'..ev[1])
  return 'held'
end
local v=call('GET',owner)
if not v or string.sub(v,1,#token+1)~=token..':' then return 'lost' end
local since=string.sub(v,#token+2)
if not paused then call('DEL',owner) return 'lost' end
-- Advance our cursor on each heartbeat. Large imports can legitimately
-- append many events while running conversions finish.
for page=1,64 do
  local events=call('XRANGE',KEYS[5],since,'+','COUNT',257)
  if #events==0 or events[1][1]~=since then return 'conflict' end
  for i=2,#events do
    local fields=events[i][2]
    for j=1,#fields,2 do
      if fields[j]=='event' and (fields[j+1]=='resumed' or fields[j+1]=='paused') then
        call('DEL',owner)
        return 'lost'
      end
    end
  end
  since=events[#events][1]
  call('SET',owner,token..':'..since)
  if #events<257 then break end
  if page==64 then return 'conflict' end
end
if ARGV[3]=='check' then return 'held' end
if call('EXISTS',KEYS[2])==1 then return 'conflict' end
native()
call('DEL',owner)
return 'released'
`
].join('\n');

async function control(op, key=token) {
  const hold=op==='hold';
  const names=[...(hold?['wait','paused']:['paused','wait']),'meta','prioritized','events','delayed','marker','expanderDrain'];
  return db.eval(lua,names.length,...names.map(k=>prefix+k),hold?'paused':'resumed',key,op);
}
async function selftest(){
  const assert = require('node:assert/strict');
  const keys=['wait','paused','meta','prioritized','events','delayed','marker','expanderDrain'].map(k=>prefix+k);
  try{
    await db.rpush(keys[0],'a','b');
    assert.equal(await control('hold'),'held');
    assert.equal(await control('check'),'held');
    assert.equal(await control('release','wrong-owner'),'lost');
    assert.deepEqual(await db.lrange(keys[1],0,-1),['a','b']);
    const batch=db.pipeline();
    for(let i=0;i<1100;i++)batch.xadd(keys[4],'*','event','waiting');
    await batch.exec();
    assert.equal(await control('check'),'held');
    await db.rpush(keys[1],'c');
    assert.equal(await control('release'),'released');
    assert.deepEqual(await db.lrange(keys[0],0,-1),['a','b','c']);
    assert.equal(await control('hold'),'held');
    await db.xadd(keys[4],'*','event','paused');
    assert.equal(await control('release'),'lost');
    assert.equal(await control('hold'),'manual');
    assert.equal(await db.hexists(keys[2],'paused'),1);
    console.log('PASS isolated pause, ordering, ownership and manual override');
  } finally {await db.del(...keys)}
}
async function main(){
  if(action==='test')return selftest();
  if(action==='cleanup'){console.log(await control('release'));return}
  const input=createInterface({input:process.stdin,terminal:false});
  let timer;
  function refresh(){clearTimeout(timer);timer=setTimeout(()=>input.close(),75000)}
  for(const signal of ['SIGTERM','SIGINT','SIGHUP'])process.on(signal,()=>input.close());
  try{
    const reply=await control('hold');
    console.log(reply);
    if(reply!=='held')return;
    refresh();
    for await(const line of input){
      if(line!=='check')break;
      const status=await control('check');
      if(status!=='held')break;
      refresh();
      console.log(status);
    }
  } finally {
    clearTimeout(timer);
    input.close();
    process.stdin.pause();
    console.log(await control('release'));
  }
}
main().catch(()=>{console.error('Video drain error');process.exitCode=1}).finally(()=>db.disconnect());
