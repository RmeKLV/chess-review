"use strict";
// The app's page. Talks to Python through window.pywebview.api; Python sends events to window.onAppEvent.

const $ = id => document.getElementById(id);
let api = null, state = null, newGames = null, wizardStep = "welcome";
const STEPS = ["welcome", "user", "engine", "speed", "level"];

function esc(s) { return String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
function minutes(m) { return m < 1 ? "under a minute" : m < 90 ? `about ${Math.round(m)} minute${Math.round(m) === 1 ? "" : "s"}` : `about ${(m / 60).toFixed(1)} hours`; }
function timeLeft(s) { return s == null ? "" : s < 45 ? ", under a minute left" : `, about ${Math.round(s / 60)} min left`; }
function toast(msg) { const t = $("toast"); t.textContent = msg; t.hidden = false; clearTimeout(toast.t); toast.t = setTimeout(() => t.hidden = true, 3500); }
function show(id) { for (const s of ["wizard", "home"]) $(s).hidden = s !== id; }
function openDialog(id) { $(id).hidden = false; }
function closeDialogs() { document.querySelectorAll(".overlay").forEach(o => o.hidden = true); }

// ---------- theme (same setting as the review pages) ----------
function isDark() { const t = document.documentElement.dataset.theme; return t ? t === "dark" : matchMedia("(prefers-color-scheme: dark)").matches; }
function themeIcon() { $("themeBtn").textContent = isDark() ? "☀" : "☾"; }
$("themeBtn").onclick = () => {
  const t = isDark() ? "light" : "dark";
  document.documentElement.dataset.theme = t;
  try { localStorage.setItem("chess-review-theme", t); } catch (e) {}
  themeIcon();
};
themeIcon();

// ---------- progress bars ----------
function setBar(container, done, total, text) {
  container.hidden = false;
  container.querySelector(".bar > div").style.width = (total ? Math.min(100, done / total * 100) : 0) + "%";
  const label = container.querySelector(".progress-text");
  if (label) label.textContent = text;
}

// ---------- events from Python ----------
const handlers = { progress: [], game: [], finished: [] };
window.onAppEvent = (name, data) => (handlers[name] || []).forEach(h => h(data));
function on(name, fn) { handlers[name].push(fn); }

// ---------- wizard ----------
function goStep(step) {
  wizardStep = step;
  show("wizard");
  document.querySelectorAll("[data-step]").forEach(c => c.hidden = c.dataset.step !== step);
  document.querySelectorAll(".steps span").forEach((s, i) => s.classList.toggle("on", i <= STEPS.indexOf(step)));
  if (step === "user") setTimeout(() => $("username").focus(), 50);
  if (step === "level") renderLevels($("levelCards"), state.level || state.levels.find(l => l.suggested).name, false);
}
document.querySelectorAll("[data-next]").forEach(b => b.onclick = () => goStep(b.dataset.next));

async function submitUser(input, errorEl, button) {
  errorEl.textContent = ""; button.disabled = true; button.textContent = "Checking…";
  const r = await api.set_username(input.value);
  button.disabled = false; button.textContent = button.dataset.label;
  if (!r.ok) { errorEl.textContent = r.error; return false; }
  state = await api.state();
  return true;
}
$("userNext").dataset.label = "Continue";
$("userNext").onclick = async () => { if (await submitUser($("username"), $("userError"), $("userNext"))) nextSetupStep(); };
$("username").onkeydown = e => { if (e.key === "Enter") $("userNext").click(); };

$("engineBtn").onclick = async () => {
  $("engineError").textContent = ""; $("engineBtn").disabled = true;
  setBar($("engineProgress"), 0, 1, "Starting download…");
  const r = await api.download_engine();
  if (!r.ok) { $("engineError").textContent = r.error; $("engineBtn").disabled = false; }
};
$("speedBtn").onclick = async () => {
  $("speedError").textContent = ""; $("speedBtn").disabled = true;
  setBar($("speedProgress"), 0, 3, "Testing… keep this window in front.");
  const r = await api.speed_test();
  if (!r.ok) { $("speedError").textContent = r.error; $("speedBtn").disabled = false; }
};

function renderLevels(el, selected, saveNow) {
  el.dataset.selected = selected;
  el.innerHTML = state.levels.map(l => `
    <button class="level ${l.name === selected ? "on" : ""}" data-level="${l.name}">
      ${l.suggested ? `<span class="sugg">Suggested</span>` : ""}
      <b>${l.name[0].toUpperCase() + l.name.slice(1)}</b>
      <small>Depth ${esc(l.depth)}</small>
      <small>${minutes(l.minutes)} per game on this computer</small>
    </button>`).join("");
  el.querySelectorAll(".level").forEach(b => b.onclick = async () => {
    renderLevels(el, b.dataset.level, saveNow);
    if (saveNow) { await api.set_level(b.dataset.level); state = await api.state(); toast(`Precision: ${b.dataset.level}`); }
  });
}
$("levelNext").onclick = async () => {
  await api.set_level($("levelCards").dataset.selected);
  state = await api.state();
  enterHome();
};

function levelIntro() {
  const r = state.rating ? `Suggested for your rating (${state.rating}). ` : "";
  $("levelIntro").textContent = `Every computer gets the same precision; slower computers take longer. ${r}Times are for this computer (${(state.nps / 1e6).toFixed(1)} million positions per second).`;
}

function nextSetupStep() {
  if (!state.username) return goStep("user");
  if (!state.engine) return goStep("engine");
  if (!state.nps) return goStep("speed");
  if (!state.level) { levelIntro(); return goStep("level"); }
  enterHome();
}

// ---------- home ----------
async function enterHome() {
  show("home");
  $("who").hidden = false; $("who").textContent = state.username;
  $("settingsBtn").hidden = false;
  await refreshGames();
  refreshNewCount();
}

async function refreshGames() {
  let [rows, ov] = await Promise.all([api.games(), api.overview()]);
  if (!Array.isArray(rows)) rows = [];
  if (!ov || ov.games === undefined) ov = { games: 0, won: 0, drawn: 0, lost: 0, blunders_per_game: 0 };
  $("stGames").textContent = ov.games; $("stWon").textContent = ov.won; $("stDrawn").textContent = ov.drawn;
  $("stLost").textContent = ov.lost; $("stBlunders").textContent = ov.blunders_per_game;
  $("noGames").hidden = rows.length > 0;
  $("games").innerHTML = rows.map(r => `
    <tr data-url="${esc(r.url)}">
      <td>${esc(r.date)}</td><td><b>vs ${esc(r.opponent)}</b></td><td class="opt">${esc(r.color)}</td><td class="opt">${esc(r.type)}</td>
      <td class="${r.outcome.toLowerCase()}">${esc(r.outcome)}</td><td class="opt n">${r.moves}</td>
      <td class="n blunder">${r.blunders}</td><td class="n mistake">${r.mistakes}</td><td class="n inaccuracy">${r.inaccuracies}</td>
    </tr>`).join("");
  $("games").querySelectorAll("tr").forEach(tr => tr.onclick = () => location.href = tr.dataset.url);
}

async function refreshNewCount() {
  $("newCount").textContent = "…";
  newGames = await api.new_games();
  if (newGames.count === undefined) newGames = { count: 0, minutes: 0, minutes_each: 0 };
  $("newCount").textContent = newGames.count;
  if (newGames.offline) toast("Couldn't reach chess.com. Showing the games you already have.");
}

$("analyseBtn").onclick = async () => {
  if (!newGames) await refreshNewCount();
  if (newGames.count === 0) return toast("No new games to analyse.");
  if (newGames.count === 1) return startAnalysis(null);
  $("countText").textContent = `You have ${newGames.count} games not analysed yet (${minutes(newGames.minutes)} for all of them).`;
  $("countInput").value = Math.min(5, newGames.count);
  updateEstimate();
  openDialog("countDialog");
  $("countInput").select();
};
function updateEstimate() {
  const n = Math.max(0, Math.min(newGames.count, parseInt($("countInput").value) || 0));
  $("countEstimate").textContent = n ? `${n} game${n === 1 ? "" : "s"}: ${minutes(n * newGames.minutes_each)}.` : "";
  $("countGo").disabled = n === 0;
}
$("countInput").oninput = updateEstimate;
$("countInput").onkeydown = e => { if (e.key === "Enter" && !$("countGo").disabled) $("countGo").click(); };
$("countAll").onclick = () => { $("countInput").value = newGames.count; updateEstimate(); };
$("countGo").onclick = () => {
  const n = Math.min(newGames.count, parseInt($("countInput").value) || 0);
  closeDialogs();
  startAnalysis(n >= newGames.count ? null : n);
};

async function startAnalysis(count, onlyAdded = false) {
  const r = await api.analyse(count, onlyAdded);
  if (!r.ok) return toast(r.error);
  $("analyseBtn").disabled = true;
  $("jobTitle").textContent = "Getting your games…";
  setBar($("job"), 0, 1, "");
}
$("stopBtn").onclick = async () => { $("stopBtn").disabled = true; $("jobTitle").textContent = "Stopping…"; await api.stop(); };

on("game", d => { $("jobTitle").textContent = `Game ${d.i} of ${d.total}: vs ${d.opponent} (${d.type})`; });
on("progress", d => {
  const text = d.job === "engine" ? (d.done >= d.total ? "Unpacking and installing…" : `${(d.done / 1e6).toFixed(1)} of ${(d.total / 1e6).toFixed(1)} MB`)
             : `${d.done} of ${d.total} ${d.label}${d.done >= d.total ? ", done" : timeLeft(d.seconds_left)}`;
  if (d.job === "engine") setBar($("engineProgress"), d.done, d.total, text);
  if (d.job === "speed") setBar(wizardStep === "speed" && !$("wizard").hidden ? $("speedProgress") : $("job"), d.done, d.total, text);
  if (d.job === "analyse") setBar($("job"), d.done, d.total, text);
});
on("finished", async d => {
  if (d.job === "engine") {
    $("engineBtn").disabled = false;
    if (!d.ok) { $("engineError").textContent = d.error; $("engineBtn").textContent = "Retry download"; return; }
    state = await api.state(); nextSetupStep();
  }
  if (d.job === "speed") {
    $("speedBtn").disabled = false; $("redoSpeed").disabled = false;
    if (!d.ok) { (!$("wizard").hidden ? $("speedError") : $("setUserError")).textContent = d.error; return; }
    state = await api.state();
    if (!$("wizard").hidden) nextSetupStep();
    else { $("job").hidden = true; toast(`Speed: ${(d.nps / 1e6).toFixed(1)} million positions per second`); renderSettings(); }
  }
  if (d.job === "analyse") {
    $("job").hidden = true; $("analyseBtn").disabled = false; $("stopBtn").disabled = false;
    if (!d.ok) return toast(d.error);
    toast(d.stopped ? `Stopped. ${d.analysed} game${d.analysed === 1 ? "" : "s"} finished and saved.`
                    : `Done: ${d.analysed} game${d.analysed === 1 ? "" : "s"} analysed.`);
    await refreshGames(); refreshNewCount();
  }
});

// ---------- add game ----------
$("addBtn").onclick = () => { $("pgnText").value = ""; $("addError").textContent = ""; openDialog("addDialog"); setTimeout(() => $("pgnText").focus(), 50); };
async function addText(text) {
  $("addError").textContent = "";
  const r = await api.add_pasted(text);
  if (!r.ok) { $("addError").textContent = r.message; return; }
  closeDialogs(); toast(r.message);
  startAnalysis(null, true);
}
$("addGo").onclick = () => addText($("pgnText").value);
$("pickFile").onclick = e => { e.preventDefault(); $("fileInput").click(); };
async function readFiles(files) {
  const texts = await Promise.all([...files].map(f => f.text()));
  addText(texts.join("\n\n"));
}
$("fileInput").onchange = () => readFiles($("fileInput").files);
const drop = $("drop");
["dragenter", "dragover"].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.add("over"); }));
["dragleave", "drop"].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.remove("over"); }));
drop.addEventListener("drop", e => readFiles(e.dataTransfer.files));
// A file dropped anywhere on the home screen opens the same flow.
document.addEventListener("dragover", e => e.preventDefault());
document.addEventListener("drop", e => {
  e.preventDefault();
  if ($("home").hidden || !e.dataTransfer.files.length || e.target.closest("#drop")) return;
  openDialog("addDialog"); readFiles(e.dataTransfer.files);
});

// ---------- settings ----------
function renderSettings() {
  $("setUser").value = state.username || "";
  $("setUserError").textContent = "";
  renderLevels($("setLevels"), state.level, true);
  $("setSpeed").textContent = state.nps ? `(${(state.nps / 1e6).toFixed(1)} million positions per second)` : "";
  $("about").innerHTML = `Chess Review ${esc(state.version)} &middot; analysis by Stockfish &middot; pieces: Cardinal by sadsnake1 (CC BY-NC-SA 4.0) &middot; not affiliated with chess.com`;
}
$("settingsBtn").onclick = async () => { state = await api.state(); renderSettings(); openDialog("settingsDialog"); };
$("setUserGo").dataset.label = "Save";
$("setUserGo").onclick = async () => {
  if (await submitUser($("setUser"), $("setUserError"), $("setUserGo"))) {
    $("who").textContent = state.username; toast("Username saved."); await refreshGames(); refreshNewCount();
  }
};
$("redoSpeed").onclick = async () => {
  const r = await api.speed_test();
  if (!r.ok) return toast(r.error);
  $("redoSpeed").disabled = true; closeDialogs();
  $("jobTitle").textContent = "Speed test: keep this window in front…";
  setBar($("job"), 0, 3, "");
};
$("openData").onclick = () => api.open_data_folder();
document.querySelectorAll("[data-donate]").forEach(el => el.onclick = e => { e.preventDefault(); api.open_donate(); });
document.querySelectorAll("[data-close]").forEach(b => b.onclick = closeDialogs);
document.querySelectorAll(".overlay").forEach(o => o.addEventListener("mousedown", e => { if (e.target === o) closeDialogs(); }));
document.addEventListener("keydown", e => { if (e.key === "Escape") closeDialogs(); });

// ---------- start ----------
async function init() {
  // Any call that fails outright still answers, so no button is ever left waiting.
  const raw = window.pywebview.api;
  api = new Proxy({}, { get: (_, name) => (...args) => Promise.resolve().then(() => raw[name](...args))
    .catch(e => ({ ok: false, error: "Something went wrong: " + (e && e.message || e), message: "Something went wrong." })) });
  state = await api.state();
  if (state.username && state.engine && state.nps && state.level) enterHome();
  else if (!state.username) goStep("welcome");
  else nextSetupStep();
  if (state.busy) { $("analyseBtn").disabled = true; $("job").hidden = false; $("jobTitle").textContent = "Working…"; }
}
if (window.pywebview && window.pywebview.api) init();
else window.addEventListener("pywebviewready", init);
