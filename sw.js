// maet service worker: only here so phones (Android Chrome) can show notifications.
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
// Tapping an alert opens maet on that alert's detail page.
self.addEventListener('notificationclick', e => {
  e.notification.close();
  const id = e.notification.data?.alert || '';
  e.waitUntil(self.clients.matchAll({type: 'window', includeUncontrolled: true}).then(list => {
    for (const c of list) if ('focus' in c) { if (id) c.postMessage({alert: id}); return c.focus(); }
    return self.clients.openWindow(id ? `./?alert=${encodeURIComponent(id)}` : './');
  }));
});
