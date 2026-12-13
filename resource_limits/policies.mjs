import { readFile, rename, open } from 'node:fs/promises';
import { dirname } from 'node:path';
import * as engine from './engine.mjs';

export function validate(rule) {
  if (!rule || !Number.isSafeInteger(rule.ram) || rule.ram < 6 ||
      !Number.isSafeInteger(rule.swap) || rule.swap < 0 ||
      !Number.isSafeInteger((rule.ram + rule.swap) * engine.MiB)) throw engine.problem('invalid');
  return { ram: rule.ram, swap: rule.swap };
}
const same = (a,b) => a?.ram === b?.ram && a?.swap === b?.swap;

export class Policies {
  constructor(file, api = engine) {
    this.file = file;
    this.api = api;
    this.rules = new Map();
    this.errors = new Map();
    this.queue = Promise.resolve();
  }
  serial(fn) {
    const next = this.queue.then(fn);
    this.queue = next.catch(() => {});
    return next;
  }
  async load() {
    let source;
    try { source = await readFile(this.file, 'utf8'); }
    catch (e) { if (e.code === 'ENOENT') return; throw e; }
    const saved = JSON.parse(source);
    if (saved.version !== 1 || !Array.isArray(saved.rules)) throw Error('Invalid policy file');
    for (const [slug,rule] of saved.rules) {
      if (!/^[a-z0-9_-]+$/.test(slug)) throw Error('Invalid app identifier');
      this.rules.set(slug, validate(rule));
    }
  }
  async persist(next) {
    const tmp = this.file + '.tmp';
    const file = await open(tmp, 'w', 0o600);
    try {
      await file.writeFile(JSON.stringify({ version: 1, rules: [...next] }));
      await file.sync();
    } finally { await file.close(); }
    await rename(tmp, this.file);
    this.rules = next;
    if (process.platform !== 'win32') {
      const dir = await open(dirname(this.file),'r');
      try { await dir.sync(); } finally { await dir.close(); }
    }
  }
  async needsUpdate(app, rule) {
    const info = await this.api.inspect(app.id);
    const actual = engine.limits(info);
    if (same(actual, rule)) return false;
    if (info.State.Running && (actual.ram === null || rule.ram < actual.ram)) {
      const snapshot = await this.api.stats(app.id);
      if (!snapshot.memory_stats?.usage) throw engine.problem('no_usage', 409);
      if (snapshot.memory_stats.usage >= rule.ram * engine.MiB) throw engine.problem('in_use', 409);
    }
    return true;
  }
  async apply(app, rule) {
    if (!await this.needsUpdate(app, rule)) return;
    await this.api.update(app.id, rule.ram, rule.swap);
    if (!same(engine.limits(await this.api.inspect(app.id)), rule)) throw engine.problem('unverified', 409);
  }
  async save(slug, input) {
    return this.serial(async () => {
      const rule = validate(input);
      const app = (await this.api.apps()).find(a => a.slug === slug);
      if (!app) throw engine.problem('missing', 404);
      await this.needsUpdate(app, rule);
      // Commit the desired state first so a crash between disk and Docker is recoverable.
      await this.persist(new Map(this.rules).set(slug, rule));
      try { await this.apply(app, rule); }
      catch (e) {
        this.errors.set(slug,e.status ? e.code : 'upstream');
        throw engine.problem('saved_pending',409);
      }
      this.errors.delete(slug);
    });
  }
  async forget(slug) {
    return this.serial(async () => {
      const next = new Map(this.rules);
      next.delete(slug);
      await this.persist(next);
      this.errors.delete(slug);
    });
  }
  async reconcile() {
    return this.serial(async () => {
      if (!this.rules.size) return;
      const installed = new Map((await this.api.apps()).map(a => [a.slug,a]));
      for (const [slug,rule] of this.rules) {
        try {
          const app = installed.get(slug);
          if (!app) throw engine.problem('missing', 404);
          await this.apply(app,rule);
          this.errors.delete(slug);
        } catch (e) { this.errors.set(slug,e.status ? e.code : 'upstream'); }
      }
    });
  }
}
