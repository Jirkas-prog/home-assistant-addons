'use strict';
// Authentication stays in the Ingress dashboard. The iframe has no stored
// tokens, feed or outbox; destroying it also terminates all reading timers.
window.knowledgeReader = (() => {
  const view = $('readerView'), host = $('readerHost'), status = $('saveState');
  const main = document.querySelector('main');
  let active, draftState;
  function clearDraft(){draftState=null}
  // Keep the draft in this authenticated dashboard only. Recreating the iframe
  // on a tab switch must not move it to the next reader on a shared device.
  function drafts(auth){
    const same=draftState && draftState.user===info.haUserId &&
      draftState.account===auth.account && draftState.session===auth.session;
    if(!same)draftState={user:info.haUserId,account:auth.account,session:auth.session,owner:uuid(),draft:null};
    return draftState;
  }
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
    reportFailure(err);
    return true;
  }
  async function send(s, endpoint, extra = {}) {
    if (s !== active || s.revoked || (s.invisible && !['reader','summary'].includes(endpoint))) throw {code:403};
    const controller = new AbortController();
    s.controllers.add(controller);
    const timeout = setTimeout(() => controller.abort(), 15000);
    try {
      return await call(endpoint, {...s.auth, ...extra}, controller.signal);
    } finally { clearTimeout(timeout); s.controllers.delete(controller); }
  }
  function schedule(s, delay) {
    if (s.timer || s.flight || s.revoked) return;
    s.timer = setTimeout(() => {
      s.timer = null;
      flush(s).catch(() => {});
    }, delay);
  }
  async function flush(s) {
    if (s !== active || s.revoked || s.invisible) return;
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
    if (s !== active || s.revoked || s.invisible) return;
    const {id,kind,tag,position,visible=0,active:duration=0,held=0,depth=0} = event;
    s.queue.push({uid:uuid(), ts:Date.now(), session:s.visit, scope:'account', article:id, kind, tag,
      position, visible:Math.min(86400000,visible), active:Math.min(86400000,duration),
      held:Math.min(86400000,held), depth});
    status.textContent = t('saving');
    schedule(s, 220);
  }
  function dispose() {
    const s = active;
    if (!s) return;
    active = null;
    s.revoked = true;
    clearTimeout(s.loading);
    clearTimeout(s.timer);
    for (const controller of s.controllers) controller.abort();
    s.queue.length = 0;
    s.controllers.clear();
    host.replaceChildren();
    s.frame = s.feed = s.notes = s.config = s.auth = null;
    s.summary = {};
    view.hidden = true;
    main.inert = false;
    document.documentElement.classList.remove('reading');
    $('readerName').textContent = status.textContent = '';
    message();
    toolbar();
  }
  async function close(discard = false, next = closedReader) {
    const s = active;
    if (!s || s.closing) return;
    s.closing = true;
    if (s.ready) {
      s.frame.inert = true;
      s.frame.contentWindow.lifecycle(false);
    }
    if (!discard && !s.invisible) {
      try { await flush(s); }
      catch {
        if (s === active) {
          s.closing = false;
          if (s.ready) {
            s.frame.inert = false;
            s.frame.contentWindow.lifecycle(true);
          }
        }
        return;
      }
    }
    if (active !== s) return;
    dispose();
    next();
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
  function stateLabel(s) {
    $('readerName').textContent = s.name + ' · ' + t(s.invisible ? 'privateState':'liveState');
  }
  function language() {
    const s = active;
    if (!s) return;
    stateLabel(s);
    if (s.ready) {
      s.config.lang = lang ? 'en':'cs';
      s.frame.contentWindow.readerLanguage(s.config.lang);
    }
  }
  function open() {
    if (active || !report || scope === 'demo' || document.hidden) return;
    const auth = session ? {mode:'session',session} : {mode:'linked'};
    auth.account = report.account;
    active = {auth, invisible, name:nameOf(), notes:invisible?null:drafts(auth),
      visit:uuid(), queue:[], summary:{}, controllers:new Set(), ready:false};
    main.inert = true;
    view.hidden = false;
    document.documentElement.classList.add('reading');
    toolbar();
    stateLabel(active);
    $('closeReader').focus({preventScroll:true});
    begin(active);
  }
  function attach(win) {
    const s = active;
    if (!s || s.frame?.contentWindow !== win || s.ready) throw new Error('Open the reader through Home Assistant');
    const config = s.config = {feedbackClient:'web',type:'ha', account:s.name, displayName:s.name,
      invisible:s.invisible, custom:true, saved:true, paired:true, metrics:!s.invisible,
      last:s.feed.last, foreground:true, updated:Date.now(), auto:false, lang:lang?'en':'cs',
      systemNight:matchMedia('(prefers-color-scheme: dark)').matches,
      theme:document.documentElement.dataset.skin,
      size:preference('size',['normal','large','extra']), readingMode:preference('readingMode',['scroll','cards'])};
    async function savePlan(raw) {
      if (s !== active || s.revoked || s.invisible || !s.auth?.session || s.savingPlan) return;
      s.savingPlan = true;
      let error = '';
      try {
        const settings = JSON.parse(raw);
        await flush(s);
        if (active !== s) return;
        // The wire format nests mix on writes. A response carries mix and
        // answers alongside settings, so keep the complete personalization.
        const saved = await send(s,'preferences',{settings});
        if (active !== s) return;
        if (settings.mix && saved?.mix?.active !== settings.mix.active) throw {code:409};
        const data = await send(s,'reader');
        if (active !== s) return;
        if (data.account !== s.auth.account || !data.articles?.length || !data.personalization) throw {code:401};
        if (settings.mix && data.personalization.mix?.active !== settings.mix.active) throw {code:409};
        s.feed = data;
        config.last = data.last;
        config.updated = Date.now();
      } catch (err) {
        if (denied(s,err)) return;
        error = [400,409,413].includes(err.code) ? 'CONFIG' : err.code >= 500 ? 'SERVER' : 'NETWORK';
      } finally {
        s.savingPlan = false;
      }
      if (active === s) win.onPlanSaved(error);
    }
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
      status:() => JSON.stringify(s===active?config:{}),
      feedbackDraft:()=>JSON.stringify(s===active && s.notes ? {owner:s.notes.owner,draft:s.notes.draft}:{owner:'',draft:null}),
      saveFeedback(owner,raw){
        if(s!==active||s.revoked||s.invisible||s.notes!==draftState||s.notes.owner!==owner)return false;
        s.notes.draft=raw?JSON.parse(raw):null;
        return true;
      },
      sendFeedback(owner,raw){
        if(s!==active||s.revoked||s.invisible||s.notes!==draftState||s.notes.owner!==owner)return false;
        const feedback=JSON.parse(raw);
        if(!feedback.id||feedback.id!==s.notes.draft?.id)return false;
        send(s,'reader/feedback',{feedback}).then(result=>{
          if(result.ok!==true||result.id!==feedback.id)throw new Error('Unconfirmed feedback');
          if(active===s&&s.notes.draft?.id===feedback.id)s.notes.draft=null;
          if(active===s&&!s.revoked)win.onFeedback(feedback.id,'');
        }).catch(err=>{
          if(active!==s||s.revoked)return;
          if(err.code===401){denied(s,err);return}
          const code=({400:'CONFIG',403:'AUTH',409:'CONFLICT',413:'LIMIT',429:'RATE'})[err.code]||'NETWORK';
          win.onFeedback(feedback.id,code);
        });
        return true;
      },
      savePlan(raw) {
        if (active !== s || s.revoked || s.invisible || !s.auth?.session || s.savingPlan) return false;
        savePlan(raw);
        return true;
      },
      feed:() => JSON.stringify({version:1,articles:s.feed?.articles || [],personalization:s.feed?.personalization}),
      marks:() => JSON.stringify(s.feed?.marks || {}),
      summary:() => JSON.stringify(s.summary),
      mark(id, raw) { if (s === active && Object.hasOwn(s.feed.marks,id)) s.feed.marks[id] = JSON.parse(raw); },
      log(raw) { if (s === active && !s.invisible) record(s,JSON.parse(raw)); },
      pref(key, value) {
        if (s !== active || !['theme','lang','size','readingMode','last'].includes(key)) return;
        config[key] = value;
        if (key === 'theme') setSkin(value === 'system' ? (config.systemNight?'studio':'desk') : value,true);
        if (key === 'lang') { lang = Number(value === 'en'); translate(); stateLabel(s); }
        if (key === 'size' || key === 'readingMode') {
          try { localStorage.setItem('install-knowledge.reader.' + key,value); } catch { /* Optional. */ }
        }
      },
      ready() {
        if (s !== active) return;
        clearTimeout(s.loading);
        status.textContent = '';
        s.ready = true;
        s.frame.focus({preventScroll:true});
      },
      sync:() => refresh(false),
      pullStats:() => refresh(true),
      open(url) {
        if (s === active && /^https:\/\//i.test(url) && s.feed.articles.some(a=>a.sources.some(link=>link.url===url)))
          win.open(url,'_blank','noopener,noreferrer');
      },
      close:() => { if (s === active) close(); }
    };
  }
  $('readerDiscard').onclick = () => close(true);
  window.addEventListener('keydown', e => {
    if (active && e.key === 'Escape') close();
  });
  return {open,close,dispose,attach,clearDraft,language};
})();
