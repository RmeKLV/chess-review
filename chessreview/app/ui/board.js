"use strict";
// A chess board you can move pieces on: click a piece then a square, or drag it.
// It knows no chess rules: Python sends the position (FEN) and the legal moves; the board sends back UCI moves.

function Board(el, pieces) {
  const files = "abcdefgh";
  let orientation = "white", legal = {}, selected = null, locked = true, pos = {}, drag = null, markSq = null;
  const board = this;
  board.onMove = () => {};

  el.classList.add("pboard");
  el.innerHTML = "";
  const grid = document.createElement("div");
  grid.className = "pgrid";
  el.appendChild(grid);
  const picker = document.createElement("div");
  picker.className = "ppromo";
  picker.hidden = true;
  el.appendChild(picker);

  function parse(fen) {
    const out = {};
    fen.split(" ")[0].split("/").forEach((row, r) => {
      let f = 0;
      for (const ch of row) {
        if (/\d/.test(ch)) f += +ch;
        else { out[files[f] + (8 - r)] = ch; f++; }
      }
    });
    return out;
  }
  const img = pc => pieces[(pc === pc.toUpperCase() ? "w" : "b") + pc.toUpperCase()];
  const sqAt = (r, f) => orientation === "white" ? files[f] + (8 - r) : files[7 - f] + (r + 1);

  function draw(last) {
    grid.innerHTML = "";
    for (let r = 0; r < 8; r++) for (let f = 0; f < 8; f++) {
      const sq = sqAt(r, f);
      const d = document.createElement("div");
      const fi = files.indexOf(sq[0]), ra = +sq[1];
      d.className = "sq " + ((fi + ra) % 2 ? "l" : "d");
      d.dataset.sq = sq;
      if (last && (sq === last.slice(0, 2) || sq === last.slice(2, 4))) d.classList.add("last");
      if (sq === selected) d.classList.add("sel");
      if (sq === markSq) d.classList.add("mark");
      if (selected && (legal[selected] || []).includes(sq)) d.classList.add(pos[sq] ? "cap" : "dot");
      if (f === 0) d.insertAdjacentHTML("beforeend", `<span class="coord rk">${sq[1]}</span>`);
      if (r === 7) d.insertAdjacentHTML("beforeend", `<span class="coord fl">${sq[0]}</span>`);
      if (pos[sq]) d.insertAdjacentHTML("beforeend", `<img class="pc" draggable="false" alt="${pos[sq]}" src="${img(pos[sq])}">`);
      grid.appendChild(d);
    }
  }
  let lastMove = null;
  function redraw() { draw(lastMove); }

  board.set = (fen, opts = {}) => {
    pos = parse(fen);
    if (opts.orientation) orientation = opts.orientation;
    lastMove = opts.last || null;
    legal = opts.legal || {};
    locked = !Object.keys(legal).length;
    selected = null; markSq = null; picker.hidden = true;
    redraw();
  };
  board.lock = () => { locked = true; selected = null; redraw(); };
  board.mark = sq => { markSq = sq; redraw(); };

  // Play a sequence of positions with a pause between them (opponent replies, solutions).
  board.play = (fens, ucis, ms = 450) => new Promise(resolve => {
    locked = true;
    let i = 0;
    const step = () => {
      if (i >= fens.length) return resolve();
      pos = parse(fens[i]); lastMove = ucis[i]; selected = null; redraw();
      i++;
      setTimeout(step, i < fens.length ? ms : 0);
    };
    step();
  });

  function isPromotion(from, to) {
    const p = pos[from];
    return p && p.toLowerCase() === "p" && (to[1] === "8" || to[1] === "1");
  }
  function choosePromotion(color) {
    return new Promise(resolve => {
      picker.innerHTML = "";
      for (const t of "qrbn") {
        const b = document.createElement("button");
        b.innerHTML = `<img alt="${t}" src="${img(color === "w" ? t.toUpperCase() : t)}">`;
        b.onclick = e => { e.stopPropagation(); picker.hidden = true; resolve(t); };
        picker.appendChild(b);
      }
      const cancel = document.createElement("button");
      cancel.className = "x"; cancel.textContent = "✕"; cancel.title = "Cancel";
      cancel.onclick = e => { e.stopPropagation(); picker.hidden = true; resolve(null); };
      picker.appendChild(cancel);
      picker.hidden = false;
    });
  }
  async function tryMove(from, to) {
    if (!(legal[from] || []).includes(to)) return false;
    let promo = "";
    if (isPromotion(from, to)) {
      promo = await choosePromotion(pos[from] === "P" ? "w" : "b");
      if (!promo) { selected = null; redraw(); return true; }
    }
    // Show the move at once; Python answers with what happens next.
    pos[to] = promo ? (pos[from] === "P" ? promo.toUpperCase() : promo) : pos[from];
    delete pos[from];
    lastMove = from + to; selected = null; locked = true; redraw();
    board.onMove(from + to + promo);
    return true;
  }

  const squareFrom = (x, y) => {
    const t = document.elementFromPoint(x, y);
    const s = t && t.closest(".pboard .sq");
    return s ? s.dataset.sq : null;
  };

  grid.addEventListener("pointerdown", e => {
    if (locked || e.button !== 0) return;
    const sq = squareFrom(e.clientX, e.clientY);
    if (!sq) return;
    if (selected && selected !== sq && (legal[selected] || []).includes(sq)) { tryMove(selected, sq); return; }
    if (legal[sq]) {
      selected = sq; redraw();
      const pc = grid.querySelector(`[data-sq="${sq}"] .pc`);
      if (pc) {
        const ghost = pc.cloneNode();
        ghost.className = "pghost";
        const size = pc.getBoundingClientRect().width;
        ghost.style.width = ghost.style.height = size + "px";
        document.body.appendChild(ghost);
        pc.style.opacity = ".35";
        drag = { from: sq, ghost, size, moved: false, x: e.clientX, y: e.clientY };
        moveGhost(e);
        grid.setPointerCapture(e.pointerId);
      }
    } else { selected = null; redraw(); }
  });
  function moveGhost(e) {
    drag.ghost.style.left = (e.clientX - drag.size / 2) + "px";
    drag.ghost.style.top = (e.clientY - drag.size / 2) + "px";
  }
  grid.addEventListener("pointermove", e => {
    if (!drag) return;
    if (Math.abs(e.clientX - drag.x) + Math.abs(e.clientY - drag.y) > 4) drag.moved = true;
    moveGhost(e);
  });
  function endDrag(e, cancelled) {
    if (!drag) return;
    const d = drag; drag = null;
    d.ghost.remove();
    const to = cancelled ? null : squareFrom(e.clientX, e.clientY);
    if (to && to !== d.from && d.moved) { tryMove(d.from, to).then(ok => { if (!ok) { selected = null; redraw(); } }); }
    else redraw(); // a click: the piece stays selected, its targets show
  }
  grid.addEventListener("pointerup", e => endDrag(e, false));
  grid.addEventListener("pointercancel", e => endDrag(e, true));
}
