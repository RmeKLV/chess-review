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
from chessreview.report import write_game_page, write_index
from chessreview.timing import time_for
from install import engine_path

ROOT = Path(__file__).resolve().parent
ANALYSIS_VERSION = 2  # bump when the analysis output changes, so old games are re-analysed


def get_username(given: str | None, root: Path, ask=input) -> str:
    """The username from the command line, else the remembered one, else ask (and remember it)."""
    cfg_path = Path(root) / "config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}
    name = (given or cfg.get("username") or "").strip()
    while not name:
        name = ask("Your chess.com username: ").strip()
    if cfg.get("username") != name:
        cfg["username"] = name
        cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return name


def run(username: str, root: Path, time_per_move: float | None, fetch=fetch_games, analyse=analyse_game,
        engine: Path | None = None) -> list[Path]:
    """time_per_move=None picks the time from the players' ratings."""
    root = Path(root)
    games_dir, analysis_dir, reports_dir = root / "data" / "games", root / "data" / "analysis", root / "reports"
    analysis_dir.mkdir(parents=True, exist_ok=True)
    engine = engine or engine_path()

    recs = fetch(username, games_dir)
    todo = []
    analyses = []
    for rec in recs:
        p = analysis_dir / f"{rec.id}.json"
        if p.exists():
            a = json.loads(p.read_text(encoding="utf-8"))
            if a.get("version") == ANALYSIS_VERSION:
                analyses.append(a)
                continue
        todo.append(rec)
    print(f"{len(recs)} games, {len(todo)} new to analyse.")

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
    ap.add_argument("--no-open", action="store_true", help="don't open the report in the browser")
    args = ap.parse_args()
    if not engine_path().exists():
        sys.exit("Stockfish is not installed yet. Run: python install.py")
    username = get_username(args.username, ROOT)
    pages = run(username, ROOT, args.time)
    print(f"Report: {pages[-1]}")
    if not args.no_open:
        webbrowser.open(pages[-1].as_uri())


if __name__ == "__main__":
    main()
