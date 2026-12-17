// Called through the web workbench's embedder command API. Render only passive
// elements; Markdown content never becomes executable HTML in the HA origin.
function zephyrLabDisplayReader(title, nodes, fragment, labels) {
  const panel = document.createElement('dialog');
  panel.className = 'zephyr-markdown-reader';
  panel.setAttribute('aria-label', labels.reader);
  const bar = document.createElement('header');
  const name = document.createElement('strong');
  name.textContent = title;
  const source = document.createElement('button');
  source.type = 'button';
  source.textContent = labels.source;
  source.title = labels.backToSource;
  bar.append(name, source);
  const article = document.createElement('article');
  article.tabIndex = 0;
  panel.append(bar, article);

  const allowed = new Set('h1 h2 h3 h4 h5 h6 p br hr em strong del s mark sub sup code pre kbd blockquote ul ol li table thead tbody tr th td a img details summary'.split(' '));
  const headings = new Map();
  function append(parent, items) {
    for (const item of items) {
      if (typeof item === 'string') { parent.append(item); continue; }
      const [tag, props, children] = item;
      if (!allowed.has(tag)) continue;
      if (tag === 'img' && !/^data:image\/(?:jpeg|png|gif|webp);base64,/.test(props.image || '')) {
        parent.append(props.alt ?? labels.image);
        continue;
      }
      const el = document.createElement(tag);
      if (tag === 'img') { el.src = props.image; el.alt = props.alt ?? labels.image; }
      if (/^h[1-6]$/.test(tag) && props.id) headings.set(props.id, el);
      if (tag === 'ol' && props.start) el.start = Number(props.start);
      if (tag === 'a' && props.link) {
        el.href = '#';
        el.title = props.link;
        el.addEventListener('click', event => {
          event.preventDefault();
          if (props.link.startsWith('#')) {
            try { headings.get(decodeURIComponent(props.link.slice(1)))?.scrollIntoView(); } catch { /* Invalid fragment. */ }
          } else {
            panel.close(props.link);
          }
        });
      }
      append(el, children);
      parent.append(el);
    }
  }
  append(article, nodes);
  source.addEventListener('click', () => panel.close());
  const style = document.createElement('style');
  style.textContent = ZEPHYR_READER_CSS;
  panel.append(style);
  const previous = document.activeElement;
  const result = new Promise(resolve => {
    panel.addEventListener('close', () => {
      panel.remove();
      previous?.focus();
      resolve(panel.returnValue);
    }, { once: true });
  });
  (document.querySelector('.monaco-workbench') || document.body).append(panel);
  panel.showModal();
  if (fragment) headings.get(fragment)?.scrollIntoView();
  return result;
}

const ZEPHYR_READER_CSS = `
.zephyr-markdown-reader { box-sizing:border-box; width:min(92ch,calc(100% - 16px)); max-width:100%; height:calc(100% - 16px); max-height:100%; margin:auto; padding:0; border:1px solid var(--vscode-panel-border); border-radius:8px; background:var(--vscode-editor-background); color:var(--vscode-editor-foreground); font:16px/1.6 system-ui,sans-serif; }
.zephyr-markdown-reader[open] { display:flex; flex-direction:column; }
.zephyr-markdown-reader::backdrop { background:rgb(0 0 0 / 45%); }
.zephyr-markdown-reader header { display:flex; align-items:center; justify-content:space-between; gap:1em; padding:5px 12px; border-bottom:1px solid var(--vscode-panel-border); }
.zephyr-markdown-reader header strong { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.zephyr-markdown-reader button { min-height:44px; flex-shrink:0; padding:0 16px; border:0; border-radius:4px; background:var(--vscode-button-background); color:var(--vscode-button-foreground); font:inherit; cursor:pointer; }
.zephyr-markdown-reader article { flex:1; overflow:auto; overflow-wrap:anywhere; padding:0 clamp(12px,4vw,36px) 2em; }
.zephyr-markdown-reader :is(h1,h2,h3,h4) { line-height:1.25; font-weight:600; margin:1.15em 0 .45em; }
.zephyr-markdown-reader h1 { font-size:1.8em; }
.zephyr-markdown-reader h2 { font-size:1.45em; }
.zephyr-markdown-reader pre { overflow:auto; white-space:pre; padding:12px; border-radius:4px; background:var(--vscode-textCodeBlock-background); }
.zephyr-markdown-reader code { font:0.92em/1.5 var(--monaco-monospace-font,monospace); }
.zephyr-markdown-reader table { display:block; overflow-x:auto; border-collapse:collapse; }
.zephyr-markdown-reader :is(th,td) { padding:5px 10px; text-align:start; border:1px solid var(--vscode-widget-border,GrayText); }
.zephyr-markdown-reader th { font-weight:650; }
.zephyr-markdown-reader a { color:var(--vscode-textLink-foreground); text-decoration:underline; }
.zephyr-markdown-reader img { max-width:100%; height:auto; }
.zephyr-markdown-reader blockquote { margin-left:0; padding-left:1em; border-left:3px solid var(--vscode-textBlockQuote-border); }
`;
