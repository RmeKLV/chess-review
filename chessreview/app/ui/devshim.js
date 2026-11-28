"use strict";
// Developer mode only (python app.py --dev, then open the printed address in a browser):
// stands in for pywebview so the app's page can run in a normal browser against the real backend.
// In the real app window this does nothing.
(function () {
  if (!new URLSearchParams(location.search).has("dev") || window.pywebview) return;
  const call = name => (...args) => fetch("/api/" + name, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(args),
  }).then(r => r.json());
  window.pywebview = { api: new Proxy({}, { get: (_, name) => call(name) }) };
  setInterval(async () => {
    try {
      const events = await (await fetch("/api/_events")).json();
      for (const [name, data] of events) window.onAppEvent && window.onAppEvent(name, data);
    } catch (e) { /* server stopped */ }
  }, 250);
})();
