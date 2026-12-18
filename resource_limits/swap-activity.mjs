import { readFile } from 'node:fs/promises';
import { setTimeout as wait } from 'node:timers/promises';
import { hostMemory } from './engine.mjs';

const intervalMs = 15_000;
const retentionMs = 360 * 60_000;
const maxSamples = retentionMs / intervalMs + 1;

function percentage(used, total) {
  if (!Number.isFinite(used) || !Number.isFinite(total) || total <= 0 || used < 0 || used > total) return null;
  return Math.round(used / total * 10_000) / 100;
}

// Both supported architectures (amd64, aarch64) use 64-bit little-endian auxv.
export function kernelPageSize(auxv) {
  for (let offset = 0; offset + 16 <= auxv.length; offset += 16) {
    const tag = auxv.readBigUInt64LE(offset);
    if (tag === 0n) break;
    if (tag === 6n) {
      const size = Number(auxv.readBigUInt64LE(offset + 8));
      if (Number.isSafeInteger(size) && size > 0) return size;
    }
  }
  throw new Error('Kernel page size unavailable');
}

export function counters(text) {
  const read = /^pswpin\s+(\d+)$/m.exec(text);
  const write = /^pswpout\s+(\d+)$/m.exec(text);
  if (!read || !write) throw new Error('Swap counters unavailable');
  return { read: Number(read[1]), write: Number(write[1]) };
}

export class SwapHistory {
  previous = null;
  points = [];
  status = 'sampling';

  record(counter, now, pageSize, host) {
    // Both charts use one bounded, process-local buffer, even with no open panel.
    const point = {
      at: now, read: null, write: null,
      ram: host?.available == null ? null : percentage(host.ram - host.available, host.ram),
      swap: percentage(host?.swapUsed, host?.swap)
    };
    this.points.push(point);
    while (this.points.length > maxSamples || now - this.points[0].at > retentionMs) this.points.shift();

    const prior = this.previous;
    this.previous = counter && { ...counter, at: now };
    if (!counter) { this.status = 'unavailable'; return; }
    this.status = 'sampling';
    if (!prior || counter.read < prior.read || counter.write < prior.write) return;
    const elapsed = now - prior.at;
    if (elapsed <= 0 || elapsed > 2 * intervalMs) return;
    const bytesPerSecond = pages => Math.round(pages * pageSize * 1000 / elapsed * 100) / 100;
    point.read = bytesPerSecond(counter.read - prior.read);
    point.write = bytesPerSecond(counter.write - prior.write);
    this.status = 'ready';
  }

  snapshot(now) {
    return this.charts('10', now).activity;
  }

  charts(window, now = performance.now()) {
    const windowMs = (window === '360' ? 360 : window === '60' ? 60 : 10) * 60_000;
    const activity = { status:this.status, windowMs, intervalMs, points:[] };
    const utilization = { windowMs, intervalMs, points:[] };
    for (const point of this.points) {
      const age = now - point.at;
      if (age < 0 || age > windowMs) continue;
      const ageMs = Math.round(age);
      if (point.read !== null) activity.points.push({ageMs, read:point.read, write:point.write});
      utilization.points.push({ageMs, ram:point.ram, swap:point.swap});
    }
    return { activity, utilization };
  }
}

export async function collectSwap(history) {
  let pageSize;
  const sampleCounters = async () => {
    pageSize ??= kernelPageSize(await readFile('/proc/self/auxv'));
    return counters(await readFile('/proc/vmstat','utf8'));
  };
  while (true) {
    const [counter, host] = await Promise.all([
      sampleCounters().catch(() => null),
      hostMemory().catch(() => null)
    ]);
    history.record(counter, performance.now(), pageSize, host);
    await wait(intervalMs, undefined, { ref: false });
  }
}
