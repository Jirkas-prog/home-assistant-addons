// Run inside the Immich add-on, using its installed BullMQ implementation.
'use strict';
const Redis = require('ioredis');
const { reprocessJob } = require('bullmq/dist/cjs/scripts');
const { Queue, Worker } = require('bullmq');
const names = ["thumbnailGeneration","metadataExtraction","smartSearch","faceDetection","facialRecognition","ocr","videoConversion","duplicateDetection","sidecar"];
const productionPrefix = 'immich_bull';
const minutes = Number(process.env.RETRY_MINUTES || 5);
if (!Number.isInteger(minutes) || minutes < 1 || minutes > 120) throw new Error('Invalid cooldown');
const minimumAgeMs = minutes * 60 * 1000;
const connection = { host: '127.0.0.1', port: 6379, connectTimeout: 5000, maxRetriesPerRequest: 1 };
const client = new Redis(connection);
client.on('error', () => {});
const field = 'haImmichRetriedOnce';
if (reprocessJob.keys !== 8 || !reprocessJob.content.includes('ARGV[6]') || !reprocessJob.content.includes('return 1')) throw new Error('Unsupported BullMQ retry command');
const guard = `
local job = KEYS[1]
local failedAt = tonumber(redis.call('ZSCORE', KEYS[3], ARGV[1]))
if not failedAt or failedAt > tonumber(ARGV[7]) or redis.call('HEXISTS', job, '${field}') == 1 then return 0 end
local fields = redis.call('HMGET', job, 'atm', 'opts', 'name')
if not fields[2] or tonumber(fields[1] or '0') >= 2 then return 0 end
local opts = cjson.decode(fields[2])
if tonumber(opts.attempts or 0) > 1 then return 0 end
if fields[3] and string.match(fields[3], 'QueueAll$') then
  local data = cjson.decode(redis.call('HGET', job, 'data') or '{}')
  if data.force or data.reset then return 0 end
end
ARGV[2] = opts.lifo and 'RPUSH' or 'LPUSH'
local function reprocess()
${reprocessJob.content}
end
local status = reprocess()
if status == 1 then redis.call('HSET', job, '${field}', tostring(failedAt)) end
return status
`;
client.defineCommand('haRetryOnce', { numberOfKeys: 8, lua: guard });
async function sweep(prefix, queue, cutoff) {
  const base = prefix + ':' + queue + ':';
  const keys = ['events', 'failed', 'wait', 'meta', 'paused', 'active', 'marker'].map(k => base + k);
  let cursor = '0', moved = 0;
  do {
    const [next, entries] = await client.zscan(keys[1], cursor, 'COUNT', 100);
    cursor = next;
    const batch = client.pipeline();
    for (let i = 0; i < entries.length; i += 2) {
      const id = entries[i];
      if (Number(entries[i + 1]) <= cutoff) batch.haRetryOnce(base + id, ...keys, id, 'LPUSH', 'failedReason', 'failed', '0', '0', cutoff);
    }
    for (const [err, status] of await batch.exec()) {
      if (err) throw err;
      if (status === 1) moved++;
      else if (status !== 0 && status !== -1 && status !== -3) throw new Error('Unexpected BullMQ reply ' + status);
    }
  } while (cursor !== '0');
  return moved;
}
async function gallery() {
  const now = Date.now();
  let total = 0;
  for (const name of names) {
    const moved = await sweep(productionPrefix, name, now - minimumAgeMs);
    if (moved) console.log(new Date().toISOString(), name, 'requeued', moved);
    total += moved;
  }
  console.log('Requeued total:', total);
}
async function selftest() {
  const prefix = 'ha_immich_retry_check_' + require('node:crypto').randomUUID();
  const q = new Queue('test', {prefix, connection});
  const w = new Worker('test', async job => {
    if (job.name === 'permanent' || job.attemptsMade === 0) throw new Error('Synthetic test failure');
  }, {prefix, connection: {...connection, maxRetriesPerRequest: null}});
  const assert = require('node:assert/strict');
  async function waitFor(job, expected) {
    const until = Date.now() + 15000;
    do {
      if (await job.getState() === expected) return;
      await new Promise(resolve => setTimeout(resolve, 100));
    } while (Date.now() < until);
    throw new Error('Test timeout waiting for ' + expected);
  }
  try {
    const good = await q.add('transient', {}), bad = await q.add('permanent', {});
    await Promise.all([waitFor(good,'failed'), waitFor(bad,'failed')]);
    assert.equal(await sweep(prefix,'test',Date.now()-minimumAgeMs), 0);
    assert.equal(await sweep(prefix,'test',Date.now()), 2);
    await Promise.all([waitFor(good,'completed'), waitFor(bad,'failed')]);
    assert.equal(await sweep(prefix,'test',Date.now()), 0);
    for (const job of [good,bad]) {
      const fresh = await q.getJob(job.id);
      assert.equal(fresh.attemptsMade, 2);
      assert.equal(fresh.attemptsStarted, 2);
      assert.ok(await client.hexists(q.toKey(job.id),field));
      console.log('PASS', job.name, await fresh.getState(), 'starts', fresh.attemptsStarted);
    }
    console.log('PASS cooldown and repeat scan: no third attempt');
  } finally {
    await w.close();
    await q.obliterate({force: true});
    await q.close();
  }
}
const operation = process.argv[2] === '--self-test' ? selftest : gallery;
operation().catch(err => {console.error('retry-once:', err.message); process.exitCode = 1;}).finally(() => client.disconnect());
