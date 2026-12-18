import * as engine from './engine.mjs';

function bytes(value) {
  return Number.isSafeInteger(value) && value >= 0 ? value : null;
}

export function memoryReading(stats) {
  const memory = stats?.memory_stats;
  const usage = bytes(memory?.usage);
  const cache = bytes(memory?.stats?.total_inactive_file ?? memory?.stats?.inactive_file);
  return {
    usage,
    inactiveFile: usage !== null && cache !== null && cache <= usage ? cache : null,
    swap: bytes(memory?.stats?.total_swap ?? memory?.stats?.swap),
  };
}

// Readers share a batch, including while it is in flight. No polling timer runs here.
export class AppMemory {
  constructor(api = engine, clock = () => performance.now()) {
    this.api = api;
    this.clock = clock;
    this.completedAt = -Infinity;
    this.last = null;
    this.pending = null;
  }

  snapshot() {
    if (this.last && this.clock() - this.completedAt < 12_000) return Promise.resolve(this.last);
    if (!this.pending) {
      this.pending = this.collect().then(result => {
        this.last = result;
        this.completedAt = this.clock();
        return result;
      }).finally(() => { this.pending = null; });
    }
    return this.pending;
  }

  async collect() {
    const start = this.clock();
    const cpu = process.cpuUsage();
    const running = (await this.api.apps()).filter(app => app.state === 'running');
    const apps = [];
    // Keep at most two one-shot Docker stats requests in flight on smaller boards.
    const queue = running.values();
    const readApps = async () => {
      for (const app of queue) {
        let usage = null, swap = null;
        try { ({usage,swap} = memoryReading(await this.api.stats(app.id))); }
        catch { /* An app may stop between inventory and sampling. */ }
        apps.push({ slug: app.slug, instance: app.id, usage, swap });
      }
    };
    await Promise.all([readApps(),readApps()]);
    const used = process.cpuUsage(cpu);
    return { apps, sampledAt: Date.now(), durationMs: Math.round(this.clock()-start),
      managerCpuMs: Math.round((used.user+used.system)/1000) };
  }
}
