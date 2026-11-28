"""Download your chess.com games, analyse them with Stockfish and open the review pages.

Usage: python main.py [username] [--time SECONDS_PER_MOVE] [--no-open]
The first time, it asks for your chess.com username and remembers it.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import webbrowser
from pathlib import Path

from chessreview.analyse import analyse_game
from chessreview.fetch import fetch_games
from chessreview.imports import import_games
from chessreview.report import write_game_page, write_index
from chessreview.timing import time_for
from install import engine_path

ROOT = Path(__file__).resolve().parent
ANALYSIS_VERSION = 2  # bump when the analysis output changes, so old games are re-analysed
ASK_ABOVE = 1  # more new games than this: ask how many of the latest to analyse
DEFAULT_COUNT = 5  # what Enter means, and what runs without a person to ask
POSITIONS_PER_GAME = 70  # rough average, for time estimates


def _load_cfg(root: Path) -> dict:
    p = Path(root) / "config.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _save_cfg(root: Path, cfg: dict) -> None:
    (Path(root) / "config.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")


def describe_minutes(minutes: float) -> str:
    if minutes < 90:
        return f"about {max(1, round(minutes))} minutes"
    return f"about {minutes / 60:.0f} hours"


def ask_count(n: int, minutes: float, ask=input) -> int:
    """Ask how many of the latest n new games to analyse. Enter = 5, 'all' = every one."""
    default = min(DEFAULT_COUNT, n)
    while True:
        a = ask(f"You have {n} games not analysed yet ({describe_minutes(minutes)} for all of them, "
                f"{describe_minutes(minutes / n)} each).\n"
                f"How many of the latest should I analyse? [Enter = {default}, or a number, or 'all']: ").strip().lower()
        if not a:
            return default
        if a == "all":
            return n
        if a.isdigit() and int(a) > 0:
            return min(int(a), n)


def get_username(given: str | None, root: Path, ask=input) -> str:
    """The username from the command line, else the remembered one, else ask (and remember it)."""
    cfg = _load_cfg(root)
    name = (given or cfg.get("username") or "").strip()
    while not name:
        name = ask("Your chess.com username: ").strip()
    if cfg.get("username") != name:
        cfg["username"] = name
        cfg.pop("since", None)  # a different player: start fresh
        _save_cfg(root, cfg)
    return name


def run(username: str, root: Path, time_per_move: float | None, fetch=fetch_games, analyse=analyse_game,
        engine: Path | None = None, last: int | None = None, choose=None) -> list[Path]:
    """Analyse new games and write the pages.

    time_per_move=None picks the time from the players' ratings.
    last=N analyses the latest N games (going further back than before if needed).
    choose(n_new, minutes) -> how many of the latest to analyse; asked when there are many new games.
    Games skipped that way are remembered and not offered again.
    """
    root = Path(root)
    games_dir, analysis_dir, reports_dir = root / "data" / "games", root / "data" / "analysis", root / "reports"
    analysis_dir.mkdir(parents=True, exist_ok=True)
    engine = engine or engine_path()

    import_dir = root / "import"
    import_dir.mkdir(exist_ok=True)
    online = fetch(username, games_dir)
    known = {r.id for r in online}
    imported = [r for r in import_games(import_dir, username) if r.id not in known]
    imported_ids = {r.id for r in imported}
    if imported:
        print(f"Found {len(imported)} game(s) in the import folder.")
    recs = sorted(online + imported, key=lambda r: r.end_time)
    pending = []
    analyses = []
    for rec in recs:
        p = analysis_dir / f"{rec.id}.json"
        if p.exists():
            a = json.loads(p.read_text(encoding="utf-8"))
            if a.get("version") == ANALYSIS_VERSION:
                analyses.append(a)
                continue
        pending.append(rec)

    cfg = _load_cfg(root)
    since = cfg.get("since")
    if last is not None:
        latest = recs[-last:] if last > 0 else []
        todo = [r for r in pending if r in latest]
        if latest:
            since = latest[0].end_time if since is None else min(since, latest[0].end_time)
    else:
        if since is not None:  # games you import yourself are always analysed
            pending = [r for r in pending if r.end_time >= since or r.id in imported_ids]
        todo = pending
        if choose and len(pending) > ASK_ABOVE:
            minutes = sum((time_per_move or time_for(r)) * POSITIONS_PER_GAME for r in pending) / 60
            k = choose(len(pending), minutes)
            todo = pending[-k:] if k > 0 else []
            if todo and len(todo) < len(pending):
                since = todo[0].end_time
    if since != cfg.get("since") and since is not None:
        cfg["since"] = since
        _save_cfg(root, cfg)
    print(f"{len(recs)} games, {len(todo)} to analyse now.")

    for i, rec in enumerate(todo, 1):
        opp = rec.black if rec.user_color == "white" else rec.white
        secs = time_per_move or time_for(rec)
        print(f"Analysing {i}/{len(todo)}: vs {opp} ({rec.time_class}, {secs:g}s per move)...", flush=True)
        t = time.time()
        a = analyse(rec, engine, secs)
        a["version"] = ANALYSIS_VERSION
        (analysis_dir / f"{rec.id}.json").write_text(json.dumps(a), encoding="utf-8")
        analyses.append(a)
        print(f"  done in {time.time() - t:.0f}s", flush=True)

    pages = [write_game_page(a, reports_dir) for a in analyses]
    pages.append(write_index(analyses, reports_dir))
    return pages


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("username", nargs="?", help="chess.com username (remembered after the first time)")
    ap.add_argument("--time", type=float, help="Stockfish seconds per move (default: chosen from the players' ratings)")
    ap.add_argument("--last", type=int, metavar="N", help="analyse your latest N games (can go further back than before)")
    ap.add_argument("--no-open", action="store_true", help="don't open the report in the browser")
    args = ap.parse_args()
    if not engine_path().exists():
        sys.exit("Stockfish is not installed yet. Run: python install.py")
    username = get_username(args.username, ROOT)
    choose = ask_count if sys.stdin.isatty() else (lambda n, minutes: min(DEFAULT_COUNT, n))
    pages = run(username, ROOT, args.time, last=args.last, choose=choose)
    print(f"Report: {pages[-1]}")
    if not args.no_open:
        webbrowser.open(pages[-1].as_uri())


if __name__ == "__main__":
    main()
