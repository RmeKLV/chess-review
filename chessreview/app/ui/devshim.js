"use strict";
// Developer mode only (python app.py --dev, then open the printed address in a browser):
// stands in for pywebview so the app's page can run in a normal browser against the real backend.
// In the real app window this does nothing.
(function () {
  const q = new URLSearchParams(location.search);
  if (!q.has("dev") || window.pywebview) return;
  const key = q.get("key") || "";  // printed by app.py --dev; the server refuses calls without it
  const call = name => (...args) => fetch("/api/" + name, {
    method: "POST", headers: { "Content-Type": "application/json", "X-Dev-Key": key }, body: JSON.stringify(args),
  }).then(r => r.json());
  window.pywebview = { api: new Proxy({}, { get: (_, name) => call(name) }) };
  setInterval(async () => {
    try {
      const events = await (await fetch("/api/_events", { headers: { "X-Dev-Key": key } })).json();
      for (const [name, data] of events) window.onAppEvent && window.onAppEvent(name, data);
    } catch (e) { /* server stopped */ }
  }, 250);
})();
