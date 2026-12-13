export function rankedApps(apps, measurements, order) {
  const rows = apps.map(app => {
    const sample = measurements.get(app.slug);
    const used = app.state === 'running' && app.instance && sample?.instance === app.instance
      ? sample.usage : null;
    const limit = app.actual?.ram ? app.actual.ram * 1024**2 : null;
    const ratio = used != null && limit !== null ? used / limit : null;
    return { app, used, limit, ratio };
  });
  return rows.sort((a,b) => {
    if (order !== 'name') {
      const field = order === 'ratio' ? 'ratio' : 'used';
      const delta = (b[field] ?? -1) - (a[field] ?? -1);
      if (delta) return delta;
    }
    return a.app.name.localeCompare(b.app.name) || a.app.slug.localeCompare(b.app.slug);
  });
}
