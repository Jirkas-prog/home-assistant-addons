export function readRoute(hash) {
  const path = hash.replace(/^#/, '').split('/');
  if (path[0] === 'help') return {section:'help',view:'help'};
  if (path[0] === 'apps' && path.length <= 3) {
    const list = path[1] === 'rules' ? 'rules' : 'all';
    const slug = /^[a-z0-9_-]+$/.test(path[2] ?? '') ? path[2] : null;
    return {section:'apps', view:slug ? 'detail' : 'apps', list, slug};
  }
  if (path[0] === 'settings') {
    return {section:'settings', view:path[1] === 'swap' ? 'host' : 'general'};
  }
  return {section:'dashboard', view:'dashboard'};
}
