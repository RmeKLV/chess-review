"""Write the static HTML review pages."""
from __future__ import annotations

import base64
import copy
import html
import json
from datetime import datetime
from pathlib import Path

from .fetch import DRAWS
from .lines import enrich, forced_mates

TEMPLATES = Path(__file__).parent / "templates"


def outcome(result: str) -> str:
    if result == "win":
        return "Won"
    if result == "unfinished":
        return "Unfinished"
    return "Draw" if result in DRAWS else "Lost"


PIECE_SET = Path(__file__).parent / "pieces" / "cardinal"


def _pieces_json() -> str:
    """The 12 piece images as data URIs, so the pages work offline as single files."""
    return json.dumps({
        f"{c}{p}": "data:image/svg+xml;base64," + base64.b64encode((PIECE_SET / f"{c}{p}.svg").read_bytes()).decode()
        for c in "wb" for p in "KQRBNP"
    })


def _safe_json(data) -> str:
    return json.dumps(data).replace("</", "<\\/")


def _counts(a: dict) -> dict:
    c = {"blunder": 0, "mistake": 0, "inaccuracy": 0}
    for m in a["moves"]:
        if m["is_user"] and m["grade"]:
            c[m["grade"]] += 1
    return c


def _opponent(a: dict) -> str:
    return a["black"] if a["user_color"] == "white" else a["white"]


def _date(a: dict) -> str:
    if a["end_time"] < 86400 * 2:  # no known date (0, plus the game's number in its file)
        return ""
    return datetime.fromtimestamp(a["end_time"]).strftime("%Y-%m-%d %H:%M")


def write_game_page(analysis: dict, out_dir: Path) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    analysis = enrich(copy.deepcopy(analysis))
    analysis["mates"] = forced_mates(analysis)
    page = (TEMPLATES / "game.html").read_text(encoding="utf-8")
    details = ", ".join(x for x in (analysis["time_class"], _date(analysis)) if x)
    title = f"vs {_opponent(analysis)}" + (f" ({details})" if details else "")
    page = (page.replace("__TITLE__", html.escape(title))
                .replace("__OUTCOME__", outcome(analysis["result"]))
                .replace("__ORIENTATION__", analysis["user_color"])
                .replace("__PIECES_JSON__", _pieces_json())
                .replace("__GAME_JSON__", _safe_json(analysis)))
    path = out_dir / f"game_{analysis['id']}.html"
    path.write_text(page, encoding="utf-8")
    return path


def write_index(analyses: list[dict], out_dir: Path) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for a in sorted(analyses, key=lambda a: a["end_time"], reverse=True):
        c = _counts(a)
        res = outcome(a["result"])
        rows.append(
            f'<tr data-blunders="{c["blunder"]}" onclick="location.href=\'game_{a["id"]}.html\'">'
            f'<td>{html.escape(_date(a))}</td>'
            f'<td><a href="game_{a["id"]}.html">vs {html.escape(_opponent(a))}</a></td>'
            f'<td class="opt">{html.escape(a["user_color"])}</td>'
            f'<td class="opt">{html.escape(a["time_class"])}</td>'
            f'<td class="res {res.lower()}">{res} <span class="muted">({html.escape(a["result"])})</span></td>'
            f'<td class="opt">{len(a["moves"]) // 2 + len(a["moves"]) % 2}</td>'
            f'<td class="n blunder">{c["blunder"]}</td><td class="n mistake">{c["mistake"]}</td>'
            f'<td class="n inaccuracy">{c["inaccuracy"]}</td></tr>'
        )
    results = [outcome(a["result"]) for a in analyses]
    totals = {"blunder": 0, "mistake": 0, "inaccuracy": 0}
    for a in analyses:
        for k, v in _counts(a).items():
            totals[k] += v
    per_game = f'{totals["blunder"] / len(analyses):.1f}' if analyses else "0"
    stats = (
        f'<div class="stat"><b>{len(analyses)}</b><span>games</span></div>'
        f'<div class="stat"><b><span class="won">{results.count("Won")}</span> / {results.count("Draw")} / '
        f'<span class="lost">{results.count("Lost")}</span></b><span>won / drawn / lost</span></div>'
        f'<div class="stat"><b class="blunder">{per_game}</b><span>blunders per game</span></div>'
    )
    page = (TEMPLATES / "index.html").read_text(encoding="utf-8")
    page = page.replace("__STATS__", stats)
    page = page.replace("__ROWS__", "\n".join(rows) or '<tr><td colspan="9">No games yet.</td></tr>')
    path = out_dir / "index.html"
    path.write_text(page, encoding="utf-8")
    return path
