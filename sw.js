// maet service worker: shows alerts, including Web Push alerts that arrive while maet is closed.
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));

// A push from the push-send function carries {k: kind, pm, f: fire, t, test}. The personal wording comes from
// push-texts.json, which the page makes from the profile on this phone (health info never goes to the server).
const LV_MAX = [15, 25, 37.5, 75];
const lvIdx = v => { const r = Math.round(v * 10) / 10, i = LV_MAX.findIndex(m => r <= m); return i < 0 ? 4 : i; };
async function textFor(d) {
  let tx = null;
  try { const r = await caches.match(new URL('push-texts.json', self.registration.scope).href); if (r) tx = await r.json(); } catch {}
  const pm = typeof d.pm === 'number' ? d.pm : null;
  let tpl = null;
  if (tx && d.k === 'near') tpl = tx.kinds.near && tx.kinds.near[0];
  else if (tx && d.k === 'fire') tpl = tx.kinds.fire[d.f && d.f.lvl === 2 ? 1 : 0];
  else if (tx && tx.kinds[d.k] && pm != null) tpl = tx.kinds[d.k][lvIdx(pm)];
  if (!tpl) return {title: d.k === 'near' ? '🔥 maet' : `maet · PM2.5 ${pm == null ? '–' : Math.round(pm)}`, body: 'แตะเพื่อดูรายละเอียด / Tap for details'};
  const f = d.f || {}, dir = f.dir != null && tx.dirs ? tx.dirs[Math.round(f.dir / 45) % 8] : '';
  const time = f.t ? new Date(f.t).toLocaleTimeString('en-GB', {hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Bangkok'}) : '';
  const fill = s => s.replace(/\{v\}/g, pm == null ? '–' : Math.round(pm)).replace(/\{n\}/g, f.n ?? '').replace(/\{km\}/g, f.near ?? '').replace(/\{dir\}/g, dir).replace(/\{time\}/g, time);
  return {title: (d.test ? tx.test : '') + fill(tpl.title), body: fill(tpl.body)};
}
const showPush = d => textFor(d).then(({title, body}) => self.registration.showNotification(title, {
  body, tag: 'maet-' + (d.k || 'alert'), renotify: true, icon: 'apple-touch-icon.png', data: {push: d},
}));
self.addEventListener('push', e => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch {}
  e.waitUntil(showPush(d));
});
// ?demo page: show a made-up alert through exactly the same path as a real push (it is marked "ทดสอบ · ").
self.addEventListener('message', e => { if (e.data && e.data.demoPush) e.waitUntil(showPush({...e.data.demoPush, test: true})); });

// Tapping an alert opens maet on that alert's detail page.
self.addEventListener('notificationclick', e => {
  e.notification.close();
  const data = e.notification.data || {}, id = data.alert || '', pushed = data.push || null;
  const url = pushed ? `./?push=${encodeURIComponent(JSON.stringify(pushed))}` : id ? `./?alert=${encodeURIComponent(id)}` : './';
  e.waitUntil(self.clients.matchAll({type: 'window', includeUncontrolled: true}).then(list => {
    for (const c of list) if ('focus' in c) {
      if (pushed) c.postMessage({push: pushed}); else if (id) c.postMessage({alert: id});
      return c.focus();
    }
    return self.clients.openWindow(url);
  }));
});
