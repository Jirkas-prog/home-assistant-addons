import http from 'node:http';
import { readFile } from 'node:fs/promises';

export const MiB = 1024 ** 2;
export const problem = (code, status = 400) => Object.assign(new Error(code), { code, status });

function jsonRequest(options, body) {
  return new Promise((resolve, reject) => {
    const data = body === undefined ? undefined : JSON.stringify(body);
    const headers = { ...options.headers };
    if (data !== undefined) {
      headers['Content-Type'] = 'application/json';
      headers['Content-Length'] = Buffer.byteLength(data);
    }
    const req = http.request({ ...options, headers, timeout: 8000 }, res => {
      const chunks = [];
      res.on('error', reject);
      res.on('data', chunk => chunks.push(chunk));
      res.on('end', () => {
        if (res.statusCode >= 300) return reject(problem('upstream', 502));
        try { resolve(JSON.parse(Buffer.concat(chunks).toString() || '{}')); }
        catch { reject(problem('upstream', 502)); }
      });
    });
    req.on('timeout', () => req.destroy(new Error('timeout')));
    req.on('error', () => reject(problem('unavailable', 503)));
    req.end(data);
  });
}

const docker = (path, method = 'GET', body) => jsonRequest({
  socketPath: '/var/run/docker.sock', path, method
}, body);

export async function apps() {
  const filters = encodeURIComponent(JSON.stringify({ label: ['io.hass.type'] }));
  const items = await docker('/containers/json?all=1&filters=' + filters);
  return items.flatMap(item => {
    const name = item.Names.find(n => /^\/(?:addon|app)_[a-z0-9_-]+$/.test(n));
    if (!name || !['addon','app'].includes(item.Labels['io.hass.type'])) return [];
    const slug = name.replace(/^\/(?:addon|app)_/, '');
    if (slug.endsWith('_resource_limits') || !/^[a-f0-9]{64}$/.test(item.Id)) return [];
    return [{ slug, id: item.Id, name: item.Labels['io.hass.name'] || slug, state: item.State }];
  }).sort((a,b) => a.name.localeCompare(b.name));
}

export function limits(info) {
  const ram = info.HostConfig.Memory || 0;
  const combined = info.HostConfig.MemorySwap;
  const swap = combined > 0 ? Math.max(0, combined - ram) / MiB : null;
  return { ram: ram ? ram / MiB : null, swap };
}
export const inspect = id => docker('/containers/' + id + '/json');
export const stats = id => docker('/containers/' + id + '/stats?stream=false&one-shot=true');
export const update = (id, ram, swap) => docker('/containers/' + id + '/update', 'POST',
  { Memory: ram * MiB, MemorySwap: (ram + swap) * MiB });

export async function hostSwap(size) {
  const response = await jsonRequest({
    hostname: 'supervisor', path: '/os/config/swap', method: size === undefined ? 'GET' : 'POST',
    headers: { Authorization: 'Bearer ' + process.env.SUPERVISOR_TOKEN }
  }, size === undefined ? undefined : { swap_size: size + 'M' });
  if (response.result !== 'ok') throw problem('upstream', 502);
  return response.data;
}

export function parseHostMemory(text) {
  const bytes = key => {
    const value = text.match(new RegExp('^' + key + ':[ \\t]+(\\d+)', 'm'))?.[1];
    return value === undefined ? null : Number(value) * 1024;
  };
  const swap = bytes('SwapTotal'), free = bytes('SwapFree');
  return { ram: bytes('MemTotal'), available: bytes('MemAvailable'),
    swap, swapUsed: swap !== null && free !== null && free <= swap ? swap - free : null };
}

export async function hostMemory() {
  return parseHostMemory(await readFile('/proc/meminfo','utf8'));
}
