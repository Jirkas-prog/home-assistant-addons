import http from 'node:http';
import { readFile, statfs } from 'node:fs/promises';
import { basename } from 'node:path';
import * as engine from './engine.mjs';
import { Policies } from './policies.mjs';
import { SwapHistory, collectSwap } from './swap-activity.mjs';
import { AppMemory, memoryReading } from './app-memory.mjs';

const policies = new Policies('/data/memory-policies.json');
const swapHistory = new SwapHistory();
const appMemory = new AppMemory();
const assets = new Map([
  ['/', ['index.html','text/html']], ['/app.js',['app.js','text/javascript']],
  ['/style.css',['style.css','text/css']], ['/strings.js',['strings.js','text/javascript']],
  ['/activity.js',['activity.js','text/javascript']], ['/ranking.js',['ranking.js','text/javascript']],
  ['/dm-sans-latin.woff2',['dm-sans-latin.woff2','font/woff2']],
  ['/dm-sans-latin-ext.woff2',['dm-sans-latin-ext.woff2','font/woff2']],
  ['/navigation.js',['navigation.js','text/javascript']]
]);

async function editors() {
  const options = JSON.parse(await readFile('/data/options.json','utf8'));
  return Array.isArray(options.editor_user_ids) ? options.editor_user_ids : [];
}
async function readJson(req) {
  if (req.headers['x-manager-request'] !== '1' || req.headers['content-type'] !== 'application/json')
    throw engine.problem('denied',403);
  let length = 0;
  const chunks = [];
  for await (const chunk of req) {
    length += chunk.length;
    if (length > 4096) throw engine.problem('invalid',413);
    chunks.push(chunk);
  }
  try { return JSON.parse(Buffer.concat(chunks).toString()); }
  catch { throw engine.problem('invalid'); }
}
function send(res, status, value, type = 'application/json') {
  res.writeHead(status, { 'Content-Type': type === 'font/woff2' ? type : type + '; charset=utf-8', 'Cache-Control':'no-store',
    'X-Content-Type-Options':'nosniff', 'Referrer-Policy':'no-referrer',
    'Content-Security-Policy': "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'self'; form-action 'self'" });
  res.end(type === 'application/json' ? JSON.stringify(value) : value);
}
async function list() {
  const installed = await engine.apps();
  const result = [];
  // Bound requests to the Docker daemon on smaller boards.
  for (let i=0; i<installed.length; i+=4) {
    const rows = await Promise.all(installed.slice(i,i+4).map(async app => {
      const row = { slug:app.slug, instance:app.id, name:app.name, state:app.state, rule:policies.rules.get(app.slug),
        error:policies.errors.get(app.slug) };
      try {
        const info = await engine.inspect(app.id);
        return { ...row, actual:engine.limits(info), oom:info.State.OOMKilled };
      } catch { return { ...row, error:'unavailable' }; }
    }));
    result.push(...rows);
  }
  for (const [slug,rule] of policies.rules)
    if (!installed.some(a => a.slug === slug)) result.push({slug,name:slug,state:'absent',rule,error:'missing'});
  return result;
}

async function handler(req,res) {
  if (req.socket.remoteAddress !== '172.30.32.2') throw engine.problem('denied',403);
  const { pathname:path, searchParams } = new URL(req.url,'http://localhost');
  if (req.method === 'GET' && assets.has(path)) {
    const [file,type] = assets.get(path);
    return send(res,200,await readFile(new URL('./web/' + file,import.meta.url)),type);
  }
  const user = req.headers['x-remote-user-id'] || '';
  const writable = Boolean(user) && (await editors()).includes(user);
  if (req.method === 'GET' && path === '/api/state') {
    const [host, config] = await Promise.all([
      engine.hostMemory().catch(() => engine.parseHostMemory('')),
      engine.hostSwap().catch(() => null)
    ]);
    let apps = [], dockerError = false;
    try { apps = await list(); } catch { dockerError = true; }
    return send(res,200,{host, ...swapHistory.charts(searchParams.get('window')),
      configured:config?.swap_size ?? null, apps,dockerError,writable,user});
  }
  if (req.method === 'GET' && path === '/api/memory') {
    return send(res,200,await appMemory.snapshot());
  }
  if (req.method === 'GET' && path.startsWith('/api/usage/')) {
    const app = (await engine.apps()).find(a => a.slug === basename(path));
    if (!app || app.state !== 'running') throw engine.problem('missing',404);
    return send(res,200,memoryReading(await engine.stats(app.id)));
  }
  if (req.method !== 'POST') throw engine.problem('missing',404);
  if (!writable) throw engine.problem('denied',403);
  const input = await readJson(req);
  if (path === '/api/host') {
    const size = input?.size;
    if (!Number.isSafeInteger(size) || size < 0 || !Number.isSafeInteger(size * engine.MiB))
      throw engine.problem('invalid');
    const [fs,host] = await Promise.all([statfs('/data'),engine.hostMemory()]);
    if (size * engine.MiB > fs.bavail * fs.bsize + host.swap) throw engine.problem('disk_space',409);
    await engine.hostSwap(size);
    return send(res,200,{ok:true});
  }
  const match = /^\/api\/(rule|forget)\/([a-z0-9_-]+)$/.exec(path);
  if (!match) throw engine.problem('missing',404);
  if (match[1] === 'forget') await policies.forget(match[2]);
  else await policies.save(match[2],input);
  return send(res,200,{ok:true});
}

await policies.load();
void collectSwap(swapHistory);
async function maintain() {
  try { await policies.reconcile(); }
  catch { console.warn('Docker is unavailable. Saved rules will be retried.'); }
  setTimeout(maintain,10000).unref();
}
void maintain();
http.createServer((req,res) => handler(req,res).catch(e => {
  send(res,e.status || 500,{error:e.status ? e.code : 'internal'});
})).listen(8099,'0.0.0.0',() => console.log('App Memory Manager is ready.'));
