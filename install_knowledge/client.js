'use strict';
// Authentication stays in the Ingress dashboard. The iframe has no stored
// tokens, feed or outbox; destroying it also terminates all reading timers.
window.knowledgeReader = (() => {
  const view = $('readerView'), host = $('readerHost'), status = $('saveState');
  const main = document.querySelector('main'), mast = document.querySelector('.mast');
  let active;
  const uuid = () => {
    // HA can be served over local HTTP, where randomUUID may be unavailable.
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    bytes[6] = (bytes[6] & 15) | 64;
    bytes[8] = (bytes[8] & 63) | 128;
    return Array.from(bytes, (n,i) => ([4,6,8,10].includes(i)?'-':'') + n.toString(16).padStart(2,'0')).join('');
  };
  function preference(key, choices) {
    try {
      const value = localStorage.getItem('install-knowledge.reader.' + key);
      if (choices.includes(value)) return value;
    } catch { /* Optional display preferences. */ }
    return choices[0];
  }
  function message(key, retry, discard = false) {
    $('readerNotice').hidden = !key;
    $('readerMessage').textContent = key ? t(key) : '';
    $('readerRetry').onclick = retry;
    $('readerDiscard').hidden = !discard;
  }
  function denied(s, err) {
    if (active !== s) return true;
    if (![401,403].includes(err.code)) return false;
    s.revoked = true;
    closeReport(err.code === 403 ? 'denied' : session ? 'expired' : 'changed');
    return true;
  }
  async function send(s, endpoint, extra = {}) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 15000);
    try {
      return await call(endpoint, {...s.auth, ...extra}, controller.signal);
    } finally { clearTimeout(timeout); }
  }
  function schedule(s, delay) {
    if (s.timer || s.flight || s.revoked) return;
    s.timer = setTimeout(() => {
      s.timer = null;
      flush(s).catch(() => {});
    }, delay);
  }
  async function flush(s) {
    clearTimeout(s.timer);
    s.timer = null;
    // Keep requests small enough for fetch keepalive. Retries reuse each event
    // UUID, so a lost acknowledgement cannot duplicate an answer or reaction.
    while (s.queue.length && !s.revoked) {
      if (!s.flight) {
        const batch = s.queue.slice(0, 32);
        s.flight = send(s, 'events', {events:batch}).then(result => {
          if (!result.ok) throw new Error('Unconfirmed write');
          s.queue.splice(0, batch.length);
        }).finally(() => { s.flight = null; });
      }
      try {
        await s.flight;
      } catch (err) {
        if (!denied(s,err)) {
          status.textContent = t('unsaved');
          message('saveFailed', () => flush(s).catch(() => {}), true);
          schedule(s, 5000);
        }
        throw err;
      }
    }
    if (active === s && s.ready) {
      status.textContent = t('savedWeb');
      if (!$('readerDiscard').hidden) message();
    }
  }
  function record(s, event) {
    if (s !== active || s.revoked) return;
    const {id,kind,tag,position,visible=0,active:duration=0,held=0,depth=0} = event;
    s.queue.push({uid:uuid(), ts:Date.now(), session:s.visit, scope:'account', article:id, kind, tag,
      position, visible:Math.min(86400000,visible), active:Math.min(86400000,duration),
      held:Math.min(86400000,held), depth});
    status.textContent = t('saving');
    schedule(s, 220);
  }
  function dispose() {
    const s = active;
    if (!s) return false;
    if (s.ready && !s.revoked) s.frame.contentWindow.lifecycle(false);
    clearTimeout(s.loading);
    clearTimeout(s.timer);
    active = null;
    if (!s.revoked && s.queue.length) flush(s).catch(() => {});
    host.replaceChildren();
    view.hidden = true;
    main.inert = mast.inert = false;
    document.documentElement.classList.remove('reading');
    $('readerName').textContent = status.textContent = '';
    message();
    return true;
  }
  async function close(discard = false) {
    const s = active;
    if (!s || s.closing) return;
    s.closing = true;
    if (s.ready) s.frame.contentWindow.lifecycle(false);
    if (!discard) {
      try { await flush(s); }
      catch {
        if (s === active) {
          s.closing = false;
          if (s.ready) s.frame.contentWindow.lifecycle(true);
        }
        return;
      }
    }
    if (s !== active) return;
    s.revoked = true;
    dispose();
    $('openReader').focus({preventScroll:true});
    await load(session ? 'session' : report.mode);
  }
  async function begin(s) {
    if (s !== active || s.busy) return;
    s.busy = true;
    message();
    status.textContent = t('loading');
    try {
      const feed = await send(s, 'reader');
      if (active !== s) return;
      if (feed.account !== s.auth.account || !feed.articles?.length) throw {code:401};
      s.feed = feed;
      const frame = document.createElement('iframe');
      frame.id = 'readerFrame';
      frame.title = t('reading');
      frame.src = './reader/index.html';
      s.frame = frame;
      host.replaceChildren(frame);
      s.loading = setTimeout(() => {
        if (s === active && !s.ready) {
          host.replaceChildren();
          message('loadFailed', () => begin(s));
          status.textContent = '';
        }
      }, 20000);
    } catch (err) {
      if (!denied(s,err)) {
        status.textContent = '';
        message(err.code === 429 ? 'busy' : 'loadFailed', () => begin(s));
      }
    } finally { s.busy = false; }
  }
  function open() {
    if (active || !report || report.mode === 'demo' || document.hidden) return;
    const auth = session ? {mode:'session',session} : {mode:'linked'};
    auth.account = report.account;
    active = {auth, visit:uuid(), queue:[], summary:{}, ready:false};
    main.inert = mast.inert = true;
    view.hidden = false;
    document.documentElement.classList.add('reading');
    $('readerName').textContent = report.account;
    $('closeReader').focus({preventScroll:true});
    begin(active);
  }
  function attach(win) {
    const s = active;
    if (!s || s.frame?.contentWindow !== win || s.ready) throw new Error('Open the reader through Home Assistant');
    const config = {type:'ha', account:s.auth.account, custom:true, saved:true, paired:true, metrics:true,
      last:s.feed.last, foreground:true, updated:Date.now(), auto:false, lang:lang?'en':'cs',
      systemNight:matchMedia('(prefers-color-scheme: dark)').matches,
      theme:document.documentElement.dataset.skin,
      size:preference('size',['normal','large','extra']), readingMode:preference('readingMode',['scroll','cards'])};
    async function refresh(stats) {
      let error = '';
      try {
        await flush(s);
        if (active !== s) return;
        const data = await send(s, stats ? 'summary' : 'reader');
        if (active !== s) return;
        if (stats) s.summary = data;
        else {
          if (data.account !== s.auth.account || !data.articles?.length) throw {code:401};
          s.feed = data;
          config.updated = Date.now();
        }
      } catch (err) {
        if (denied(s,err)) return;
        error = 'WEB';
      }
      if (active === s) stats ? win.onStats(error) : win.synced(error);
    }
    return {
      status:() => JSON.stringify(config),
      feed:() => JSON.stringify({version:1,account:s.auth.account,articles:s.feed.articles}),
      marks:() => JSON.stringify(s.feed.marks),
      summary:() => JSON.stringify(s.summary),
      mark(id, raw) { if (Object.hasOwn(s.feed.marks,id)) s.feed.marks[id] = JSON.parse(raw); },
      log(raw) { record(s,JSON.parse(raw)); },
      pref(key, value) {
        if (s !== active || !['theme','lang','size','readingMode','last'].includes(key)) return;
        config[key] = value;
        if (key === 'theme') setSkin(value === 'system' ? (config.systemNight?'studio':'desk') : value,true);
        if (key === 'lang') { lang = Number(value === 'en'); translate(); }
        if (key === 'size' || key === 'readingMode') {
          try { localStorage.setItem('install-knowledge.reader.' + key,value); } catch { /* Optional. */ }
        }
      },
      ready() {
        clearTimeout(s.loading);
        s.ready = true;
        s.frame.focus({preventScroll:true});
      },
      sync:() => refresh(false),
      pullStats:() => refresh(true),
      open(url) {
        if (s === active && /^https:\/\//i.test(url) && s.feed.articles.some(a=>a.sources.some(link=>link.url===url)))
          win.open(url,'_blank','noopener,noreferrer');
      },
      close:() => close()
    };
  }
  $('closeReader').onclick = () => close();
  $('readerDiscard').onclick = () => close(true);
  window.addEventListener('keydown', e => {
    if (active && e.key === 'Escape') close();
  });
  return {open,dispose,attach};
})();
