import { readFile } from 'node:fs/promises';
import { setTimeout as wait } from 'node:timers/promises';

const intervalMs = 15_000;
const windowMs = 10 * 60_000;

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

  record(counter, now, pageSize) {
    const prior = this.previous;
    this.previous = counter && { ...counter, at: now };
    this.points = this.points.filter(point => now - point.at <= windowMs);
    if (!counter) { this.status = 'unavailable'; return; }
    this.status = 'sampling';
    if (!prior || counter.read < prior.read || counter.write < prior.write) return;
    const elapsed = now - prior.at;
    if (elapsed <= 0 || elapsed > 2 * intervalMs) return;
    const bytesPerSecond = pages => pages * pageSize * 1000 / elapsed;
    this.points.push({ at: now, read: bytesPerSecond(counter.read - prior.read),
      write: bytesPerSecond(counter.write - prior.write) });
    this.status = 'ready';
  }

  snapshot(now = performance.now()) {
    return { status: this.status, windowMs, intervalMs,
      points: this.points.filter(p => now - p.at <= windowMs)
        .map(p => ({ ageMs: Math.max(0, now - p.at), read: p.read, write: p.write })) };
  }
}

export async function collectSwap(history) {
  let pageSize;
  while (true) {
    try {
      pageSize ??= kernelPageSize(await readFile('/proc/self/auxv'));
      const counter = counters(await readFile('/proc/vmstat','utf8'));
      history.record(counter, performance.now(), pageSize);
    } catch { history.record(null, performance.now(), pageSize); }
    await wait(intervalMs, undefined, { ref: false });
  }
}
