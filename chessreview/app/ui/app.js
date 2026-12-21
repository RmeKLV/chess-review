"use strict";
// The app's page. Talks to Python through window.pywebview.api; Python sends events to window.onAppEvent.

const $ = id => document.getElementById(id);
let api = null, state = null, newGames = null, wizardStep = "welcome";
const STEPS = ["welcome", "user", "engine", "speed", "level"];

function esc(s) { return String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
function minutes(m) { return m < 1 ? "under a minute" : m < 90 ? `about ${Math.round(m)} minute${Math.round(m) === 1 ? "" : "s"}` : `about ${(m / 60).toFixed(1)} hours`; }
function timeLeft(s) { return s == null ? "" : s < 45 ? ", under a minute left" : `, about ${Math.round(s / 60)} min left`; }
function toast(msg) { const t = $("toast"); t.textContent = msg; t.hidden = false; clearTimeout(toast.t); toast.t = setTimeout(() => t.hidden = true, 3500); }
function show(id) {
  for (const s of ["wizard", "home", "puzzles"]) $(s).hidden = s !== id;
  document.querySelectorAll(".tab").forEach(t => t.classList.toggle("active", t.dataset.tab === id));
}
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
let favOnly = false;  // the Favourites tab: the same list, only the favourite games
const NO_GAMES = $("noGames").innerHTML;
async function enterHome(favs = false) {
  favOnly = favs;
  show("home");
  $("home").classList.toggle("fav-mode", favs);
  document.querySelectorAll(".tab").forEach(t => t.classList.toggle("active", t.dataset.tab === (favs ? "favs" : "home")));
  $("tabs").hidden = false;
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
  if (favOnly) rows = rows.filter(r => r.favourite);
  $("noGames").innerHTML = favOnly ? "No favourites yet. Press the &#x2606; in front of a game to add it here. Favourites are never deleted automatically." : NO_GAMES;
  $("noGames").hidden = rows.length > 0;
  $("games").innerHTML = rows.map(r => `
    <tr data-url="${esc(r.url)}">
      <td class="fav"><button class="fav-btn ${r.favourite ? "on" : ""}" data-id="${esc(r.id)}" title="${r.favourite ? "Remove from favourites" : "Add to favourites (never deleted automatically)"}" aria-label="${r.favourite ? "Remove from favourites" : "Add to favourites"}" aria-pressed="${r.favourite}">${r.favourite ? "&#x2605;" : "&#x2606;"}</button></td>
      <td>${esc(r.date)}</td><td><b>vs ${esc(r.opponent)}</b></td><td class="opt">${esc(r.color)}</td><td class="opt">${esc(r.type)}</td>
      <td class="${r.outcome.toLowerCase()}">${esc(r.outcome)}</td><td class="opt n">${r.moves}</td>
      <td class="n blunder">${r.blunders}</td><td class="n mistake">${r.mistakes}</td><td class="n inaccuracy">${r.inaccuracies}</td>
      <td class="del"><button class="del-btn" data-id="${esc(r.id)}" data-name="${esc(r.date)} vs ${esc(r.opponent)}" data-fav="${r.favourite}" title="Delete this review" aria-label="Delete this review">&#x1F5D1;</button></td>
    </tr>`).join("");
  $("games").querySelectorAll("tr").forEach(tr => tr.onclick = () => location.href = tr.dataset.url);
  $("games").querySelectorAll(".del-btn").forEach(b => b.onclick = async e => {
    e.stopPropagation();
    const fav = b.dataset.fav === "true" ? " It's one of your favourites." : "";
    if (!confirm(`Delete the review of ${b.dataset.name}?${fav} It won't be analysed again unless you add the game with Add game.`)) return;
    const r = await api.delete_review(b.dataset.id);
    toast(r.ok ? "Review deleted." : r.error);
    await refreshGames();
  });
  $("games").querySelectorAll(".fav-btn").forEach(b => b.onclick = async e => {
    e.stopPropagation();
    const on = !b.classList.contains("on");
    const r = await api.set_favourite(b.dataset.id, on);
    if (!r.ok) toast(r.error);
    else toast(on ? "Added to favourites." : "Removed from favourites.");
    await refreshGames();
  });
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

async function startAnalysis(count, onlyAdded = false, oldReviews = false) {
  const r = await api.analyse(count, onlyAdded, oldReviews);
  if (!r.ok) return toast(r.error);
  $("analyseBtn").disabled = true;
  $("jobTitle").textContent = "Getting your games…";
  setBar($("job"), 0, 1, "");
}
$("stopBtn").onclick = async () => { $("stopBtn").disabled = true; $("jobTitle").textContent = "Stopping…"; await api.stop(); };

on("game", d => { $("jobTitle").textContent = `Game ${d.i} of ${d.total}: vs ${d.opponent} (${d.type})`; });
on("progress", d => {
  const text = d.job === "engine" ? (d.done >= d.total ? "Unpacking and installing…" : `${(d.done / 1e6).toFixed(1)} of ${(d.total / 1e6).toFixed(1)} MB`)
             : `${d.label === "%" ? `${d.done}%` : `${d.done} of ${d.total} ${d.label}`}${d.done >= d.total ? ", done" : timeLeft(d.seconds_left)}`;
  if (d.job === "engine") setBar($("engineProgress"), d.done, d.total, text);
  if (d.job === "speed") setBar(wizardStep === "speed" && !$("wizard").hidden ? $("speedProgress") : $("job"), d.done, d.total, text);
  if (d.job === "analyse") setBar($("job"), d.done, d.total, text);
  if (d.job === "puzzles") setBar($("pzProgress"), d.phase === "sorting" ? 1 : d.done, d.phase === "sorting" ? 1 : d.total,
    d.phase === "sorting" ? "Sorting the puzzles by rating. This takes a few minutes; Stop still works." : d.total ? `Downloading: ${d.done} of ${d.total} MB${timeLeft(d.seconds_left)}` : `Downloading: ${d.done} MB`);
});
on("finished", async d => {
  if (d.job === "engine") {
    $("engineBtn").disabled = false;
    if (!d.ok) { $("engineError").textContent = d.error; $("engineBtn").textContent = "Retry download"; return; }
    state = await api.state(); nextSetupStep();
  }
  if (d.job === "speed") {
    $("speedBtn").disabled = false; $("redoSpeed").disabled = false;
    $("stopBtn").disabled = false;
    if (d.stopped || !d.ok) {
      const msg = d.stopped ? (state.nps ? "Speed test stopped. Your earlier result is kept." : "Speed test stopped. Press Start to run it again.")
                            : `The speed test didn't finish: ${d.error}`;
      if (!$("wizard").hidden) $("speedError").textContent = msg; else { $("job").hidden = true; toast(msg); }
      return;
    }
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
  renderPuzzleSettings();
  renderOldReviews();
  renderStorage();
  $("about").innerHTML = `Chess Review ${esc(state.version)} &middot; analysis by Stockfish &middot; puzzles: Lichess puzzle database (CC0) &middot; pieces: Cardinal by sadsnake1 (CC BY-NC-SA 4.0) &middot; not affiliated with chess.com`;
}
async function renderOldReviews() {
  const r = await api.old_reviews();
  $("oldReviews").hidden = !r.count;
  if (!r.count) return;
  $("oldText").textContent = `${r.count} game${r.count === 1 ? " was" : "s were"} reviewed by an older version, with shorter ` +
    `best lines. Re-analysing gives the longer lines (${minutes(r.minutes)}).`;
}
function sizeText(bytes) { return bytes < 1e6 ? `${Math.max(1, Math.round(bytes / 1e3))} KB` : `${(bytes / 1e6).toFixed(1)} MB`; }
function keepText(d) { return d % 365 === 0 ? `after ${d / 365} year${d === 365 ? "" : "s"}` : `after ${Math.round(d / 30)} month${d === 30 ? "" : "s"}`; }
async function renderStorage() {
  const s = await api.storage();
  $("setStorage").textContent = s.bytes ? `(using ${sizeText(s.bytes)})` : "";
  $("keepDays").innerHTML = `<option value="">Never</option>` +
    s.choices.map(d => `<option value="${d}" ${d === s.keep_days ? "selected" : ""}>${keepText(d)}</option>`).join("");
}
$("keepDays").onchange = async () => {
  const v = $("keepDays").value ? Number($("keepDays").value) : null;
  const old = await api.expired_count(v);
  if (!old.ok) { toast(old.error); return renderStorage(); }
  if (old.count && !confirm(`Delete ${old.count} review${old.count === 1 ? "" : "s"} now, and later ones ${keepText(v)}? This can't be undone. Favourites are kept.`))
    return renderStorage();  // back to the saved choice
  const r = await api.set_keep_days(v);
  if (!r.ok) return toast(r.error);
  toast(r.deleted ? `Deleted ${r.deleted} older review${r.deleted === 1 ? "" : "s"}.` : v ? `Reviews will be deleted ${keepText(v)}.` : "Reviews are kept.");
  renderStorage(); await refreshGames();
};
$("oldGo").onclick = () => { closeDialogs(); startAnalysis(null, false, true); };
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

// ---------- puzzles ----------
let board = null, pz = null, pzBusy = false;
document.querySelectorAll(".tab").forEach(t => t.onclick = () => t.dataset.tab === "puzzles" ? openPuzzles() : enterHome(t.dataset.tab === "favs"));

async function openPuzzles() {
  show("puzzles");
  if (!board) {
    board = new Board($("pzBoard"), await api.pieces());
    board.onMove = sendMove;
  }
  if (pz && !pz.finished) return;
  if (!pz && !pzBusy) {  // the page was loaded again (e.g. after looking at a review): go on with the open puzzle
    pzBusy = true;
    const r = await api.puzzle_current();
    pzBusy = false;
    if (r.ok && r.puzzle) return showPuzzle(r);
  }
  nextPuzzle();
}
function setRating(r, change) {
  $("pzRating").textContent = r;
  const c = $("pzChange");
  c.textContent = change ? `(${change > 0 ? "+" : ""}${change})` : "";
  c.className = change > 0 ? "won" : change < 0 ? "lost" : "";
}
function setTally(s) { $("pzTally").textContent = s ? `This session: ${s.solved} solved, ${s.missed} missed` : ""; }
function setButtons() {
  const open = pz && !pz.finished;
  $("pzHint").disabled = !open; $("pzSolution").disabled = !open;
  $("pzNext").classList.toggle("primary", !open);
}
async function nextPuzzle() {
  if (pzBusy) return;
  pzBusy = true;
  const r = await api.puzzle_next();
  pzBusy = false;
  $("pzResult").textContent = ""; $("pzResult").className = "pz-result"; $("pzTheme").textContent = "";
  if (!r.ok) { pz = null; $("pzPrompt").textContent = r.error; board.set("8/8/8/8/8/8/8/8 w - - 0 1"); setButtons(); return; }
  await showPuzzle(r);
}
async function showPuzzle(r) {
  pz = r.puzzle;
  setRating(r.rating, 0); setTally(r.session);
  $("pzPrompt").textContent = pz.prompt;
  $("pzGame").hidden = !pz.game;
  if (pz.game) $("pzGameLink").dataset.url = pz.game.url;
  setButtons();
  if (pz.current) {  // partly solved already
    board.set(pz.current, { orientation: pz.color, last: pz.last, legal: pz.legal });
  } else if (pz.first_move) {
    // Show the position, then the opponent's move that sets up the puzzle.
    board.set(pz.fen, { orientation: pz.color });
    await new Promise(res => setTimeout(res, 500));
    board.set(pz.start_fen, { orientation: pz.color, last: pz.first_move, legal: pz.legal });
  } else {
    board.set(pz.fen, { orientation: pz.color, legal: pz.legal });
  }
}
function finish(r) {
  pz.finished = true;
  if (r.rating !== undefined) setRating(r.rating, r.change);
  if (r.session) setTally(r.session);
  if (r.themes && r.themes.length) $("pzTheme").textContent = "Theme: " + r.themes.join(", ");
  board.lock();
  setButtons();
}
async function sendMove(uci) {
  if (pz.source === "game") { $("pzResult").textContent = "Checking your move…"; $("pzResult").className = "pz-result"; }
  for (const b of ["pzHint", "pzSolution", "pzNext"]) $(b).disabled = true;  // one answer at a time
  const r = await api.puzzle_move(uci);
  $("pzNext").disabled = false; setButtons();
  if (!r.ok) { toast(r.error); board.set(pz.current || pz.start_fen, { orientation: pz.color, legal: pz.legalNow || pz.legal }); return; }
  const res = $("pzResult");
  if (r.result === "continue") {
    await board.play(r.fens, [uci, r.reply]);
    pz.current = r.fens[r.fens.length - 1]; pz.legalNow = r.legal;
    board.set(pz.current, { orientation: pz.color, last: r.reply, legal: r.legal });
    res.textContent = "✓ Good move. Keep going."; res.className = "pz-result good";
    return;
  }
  if (r.result === "solved") {
    res.textContent = r.note ? "✓ " + r.note : "✓ Correct!"; res.className = "pz-result good";
  } else {
    res.textContent = `✗ Not quite. The best move was ${r.best_san}.`; res.className = "pz-result bad";
    pz.best = r.best;
  }
  finish(r);
  if (r.result === "wrong") { $("pzSolution").disabled = false; }
}
$("pzNext").onclick = nextPuzzle;
$("pzHint").onclick = async () => {
  const r = await api.puzzle_hint();
  if (!r.ok) return toast(r.error);
  board.mark(r.square);
  $("pzResult").textContent = "Hint: move the highlighted piece. (A hint counts as a miss.)"; $("pzResult").className = "pz-result";
};
$("pzSolution").onclick = async () => {
  const r = await api.puzzle_solution();
  if (!r.ok) return toast(r.error);
  const base = pz.current || pz.start_fen;
  board.set(base, { orientation: pz.color });
  await board.play(r.fens, r.ucis, 700);
  $("pzResult").textContent = "Solution shown."; $("pzResult").className = "pz-result";
  finish(r);
  $("pzSolution").disabled = true;
};
$("pzGameLink").onclick = async e => {
  e.preventDefault();
  const url = e.target.dataset.url;
  if (pz && !pz.finished) await api.puzzle_hint();  // the review shows the answer, so it counts like a hint
  location.href = url;
};
document.addEventListener("keydown", e => {
  if ($("puzzles").hidden || document.querySelector(".overlay:not([hidden])")) return;
  if ((e.key === "Enter" || e.key === "ArrowRight") && pz && pz.finished) nextPuzzle();
});

async function renderPuzzleSettings() {
  const s = await api.puzzle_stats();
  if (!s.ok) { $("setPuzzles").textContent = ""; return; }
  $("setPuzzles").textContent = s.puzzles
    ? `(${s.puzzles.toLocaleString()} puzzles, ${s.full ? "full Lichess set" : "built-in set"}, your rating ${s.rating})`
    : "";
  $("pzDownload").hidden = s.full; $("pzRemove").hidden = !s.full;
}
$("pzDownload").onclick = async () => {
  $("pzError").textContent = "";
  const r = await api.puzzles_download_full();
  if (!r.ok) { $("pzError").textContent = r.error; return; }
  $("pzDownload").disabled = true;
  setBar($("pzProgress"), 0, 0, "Starting the download…");
};
$("pzStop").onclick = () => api.stop();
$("pzRemove").onclick = async () => {
  const r = await api.puzzles_remove_full();
  if (!r.ok) { $("pzError").textContent = r.error; return; }
  renderPuzzleSettings();
};
$("pzReset").onclick = async () => {
  if (!confirm("Reset your puzzle rating and history? Puzzles start again from your chess.com rating.")) return;
  await api.puzzles_reset();
  pz = null;
  toast("Puzzle rating reset.");
  renderPuzzleSettings();
  if (!$("puzzles").hidden) nextPuzzle();
};
on("finished", d => {
  if (d.job !== "puzzles") return;
  $("pzDownload").disabled = false; $("pzProgress").hidden = true;
  if (!d.ok) $("pzError").textContent = d.error;
  else if (d.stopped) $("pzError").textContent = "Download stopped. The built-in puzzles are still in use.";
  else toast(`All ${d.puzzles.toLocaleString()} Lichess puzzles are ready.`);
  renderPuzzleSettings();
});

// ---------- update notice ----------
async function checkUpdate() {
  const r = await api.check_update();
  if (!r || !r.version) return;
  $("updateVer").textContent = r.version;
  $("updateBar").hidden = false;
  $("updateGet").onclick = () => api.open_release();
  $("updateClose").onclick = () => { $("updateBar").hidden = true; api.dismiss_update(r.version); };
}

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
  checkUpdate();  // in the background; offline just means no notice
  // The page was loaded again while a job runs: show that job where its own events update and end it.
  if (state.job === "analyse") { $("analyseBtn").disabled = true; $("jobTitle").textContent = "Working…"; setBar($("job"), 0, 1, ""); }
  if (state.job === "speed") { $("redoSpeed").disabled = true; $("jobTitle").textContent = "Speed test: keep this window in front…"; setBar($("job"), 0, 3, ""); }
  if (state.job === "puzzles") { $("pzDownload").disabled = true; setBar($("pzProgress"), 0, 0, "Downloading…"); }
}
if (window.pywebview && window.pywebview.api) init();
else window.addEventListener("pywebviewready", init);
