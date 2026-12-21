"""Download your chess.com games, analyse them with Stockfish and open the review pages.

Usage: python main.py [username] [--level standard|deep|maximum] [--last N] [--benchmark] [--no-open]
The first time, it asks for your chess.com username, tests your computer's speed and asks how precise
the analysis should be. All three are remembered.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import webbrowser
from pathlib import Path

from chessreview import core
from chessreview.analyse import analyse_game
from chessreview.paths import app_root
from chessreview.fetch import fetch_games, user_rating
from chessreview.imports import add_files, add_pasted, import_games, migrate_import_folder, read_pasted_pgn
from chessreview.report import write_game_page, write_index
from chessreview.levels import LEVELS, ask_level, benchmark, suggest_level
from install import engine_path

ROOT = app_root()
ANALYSIS_VERSION = core.ANALYSIS_VERSION
ASK_ABOVE = 1  # more new games than this: ask how many of the latest to analyse
DEFAULT_COUNT = 5  # what Enter means, and what runs without a person to ask
POSITIONS_PER_GAME = 70  # rough average, for time estimates
DEFAULT_NPS = 2_000_000  # a modest laptop, if no speed test was saved


def answer(prompt: str) -> str:
    """input(), but "" (= take the default) when no one can answer, e.g. run from a script."""
    try:
        return input(prompt)
    except EOFError:
        print()
        return ""


SPEED_TEST_WARNING = """
Next: a one-time speed test of your computer (about 12 seconds).
It works your processor at full power to measure how fast it analyses.
For a correct result, keep this window in front and don't use other programs until it's done;
Windows slows down programs that run in the background.
"""


def progress_line(done: int, total: int, elapsed: float, unit: str = "positions") -> str:
    """A text progress bar, e.g. '  [######------]  35/70 positions, about 1 min left'."""
    width = 24
    filled = round(width * done / total) if total else width
    count = f"{done:>3}%" if unit == "%" else f"{done:>3}/{total} {unit}"
    line = f"  [{'#' * filled}{'-' * (width - filled)}] {count}"
    if total and done >= total:
        return line + ", done"
    if done:
        left = elapsed / done * (total - done) / 60
        line += ", under a minute left" if left < 0.75 else f", about {round(left)} min left"
    return line


def _printer(unit: str):
    """A progress callback that redraws one line in place."""
    start = time.time()

    def show(done: int, total: int) -> None:
        end = "\n" if done >= total else ""
        print("\r" + progress_line(done, total, time.time() - start, unit).ljust(70), end=end, flush=True)
    return show


def speed_test(engine, ask=answer, bench=benchmark) -> int:
    """Warn, wait for Enter, then measure positions per second."""
    print(SPEED_TEST_WARNING)
    ask("Press Enter to start the speed test...")
    print("Testing speed...", flush=True)
    nps = round(bench(engine, progress=_printer("tests")))
    print(f"  Done: {nps / 1e6:.1f} million positions per second.")
    print("  (If something was running in the background, redo it any time: analyse.bat --benchmark)\n")
    return nps


_load_cfg = core.load_cfg
_save_cfg = core.save_cfg


def describe_minutes(minutes: float) -> str:
    if minutes < 90:
        return f"about {max(1, round(minutes))} minutes"
    return f"about {minutes / 60:.0f} hours"


def ask_count(n: int, minutes: float, ask=answer) -> int:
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


def get_username(given: str | None, root: Path, ask=answer) -> str:
    """The username from the command line, else the remembered one, else ask (and remember it)."""
    cfg = _load_cfg(root)
    name = (given or cfg.get("username") or "").strip()
    if not name:
        name = ask("Your chess.com username: ").strip()
    if not name:
        sys.exit("No username given. Run it again and type your chess.com username, "
                 "or put it after the command: analyse.bat yourname")
    if cfg.get("username") != name:
        cfg["username"] = name
        cfg.pop("since", None)  # a different player: start fresh
        _save_cfg(root, cfg)
    return name


PASTE_HELP = """
Add a game that chess.com doesn't share automatically (for example against a bot).
On chess.com: open the game, click Share, choose PGN, click Copy.
Paste it here (right-click or Ctrl+V) and press Enter:
"""
NOTHING_ADDED = ("No game was added. Copy the whole PGN text (on chess.com: Share, then PGN, then Copy), "
                 "and check that your chess.com username is White or Black in it.")


def add_games(files: list[str], root: Path, username: str, ask=input) -> int:
    """add-game.bat: save games from dragged files, or from pasted PGN text. Returns games added."""
    dest = Path(root) / "data" / "imported"
    if files:
        n = add_files(files, dest, username)
    else:
        print(PASTE_HELP)
        n = add_pasted(read_pasted_pgn(ask=ask), dest, username)
    print(f"Added {n} game{'s' if n != 1 else ''}." if n else NOTHING_ADDED)
    return n


def run(username: str, root: Path, nodes: int, fetch=fetch_games, analyse=analyse_game,
        engine: Path | None = None, last: int | None = None, choose=None, nps: float = DEFAULT_NPS) -> list[Path]:
    """Analyse new games and write the pages (command-line version; the app uses chessreview.core directly).

    nodes: engine work per move (the precision level). Games analysed with less work are redone.
    nps: this computer's speed, for time estimates.
    last=N analyses the latest N games (going further back than before if needed).
    choose(n_new, minutes) -> how many of the latest to analyse; asked when there are many new games.
    Games skipped that way are remembered and not offered again.
    """
    root = Path(root)
    col = core.collect(root, username, nodes, fetch=fetch)
    if col.imported_ids:
        print(f"{len(col.imported_ids)} game(s) you added yourself (bots, other sites).")
    elif not any(core.import_dir(root).glob("*")):
        print("Tip: to review games against chess.com bots, use add-game.bat (paste the game, or drag its file onto it).")
    if last is not None:
        todo = core.select(col, root, last=last)
    else:
        count = None
        if choose and len(col.pending) > ASK_ABOVE:
            count = choose(len(col.pending), core.estimate_minutes(len(col.pending), nodes, nps))
        todo = core.select(col, root, count=count)
    print(f"{len(col.recs)} games, {len(todo)} to analyse now.")

    bar = {}

    def on_game(i, n, rec):
        opp = rec.black if rec.user_color == "white" else rec.white
        print(f"Analysing {i}/{n}: vs {opp} ({rec.time_class})...", flush=True)
        bar["show"] = _printer("%")

    new = core.analyse_games(
        todo, root, nodes, engine or engine_path(), analyse=analyse,
        on_game=on_game, on_progress=lambda d, t: bar["show"](d, t),
        on_done=lambda i, n, rec, secs: print(f"  done in {secs:.0f}s", flush=True))
    redone = {a["id"] for a in new}
    analyses = col.analyses + [a for a in col.lower if a["id"] not in redone] + new
    pages = [root / "reports" / f"game_{a['id']}.html" for a in analyses]
    pages.append(core.write_pages(root, analyses))
    return pages


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("username", nargs="?", help="chess.com username (remembered after the first time)")
    ap.add_argument("--level", choices=list(LEVELS), help="how precise the analysis is (remembered)")
    ap.add_argument("--benchmark", action="store_true", help="test this computer's speed again")
    ap.add_argument("--last", type=int, metavar="N", help="analyse your latest N games (can go further back than before)")
    ap.add_argument("--add", nargs="*", metavar="FILE",
                    help="add games yourself: paste PGN text, or give .pgn files (add-game.bat does this)")
    ap.add_argument("--no-open", action="store_true", help="don't open the report in the browser")
    args = ap.parse_args()
    if not engine_path().exists():
        sys.exit("Stockfish is not installed yet. Run: python install.py")
    username = get_username(args.username, ROOT)
    if args.add is not None and not add_games(args.add, ROOT, username):
        sys.exit(1)
    interactive = sys.stdin.isatty()
    cfg = _load_cfg(ROOT)
    if args.benchmark or not cfg.get("nps"):
        cfg["nps"] = speed_test(engine_path())
    level = args.level or cfg.get("level")
    if not level or args.benchmark:
        rating = user_rating(username)
        suggested = suggest_level(rating)
        level = ask_level(cfg["nps"], suggested, rating, ask=answer) if interactive else suggested
    if level != cfg.get("level"):
        print(f"Precision level: {level} (change it with --level).")
    cfg["level"] = level
    _save_cfg(ROOT, cfg)
    choose = ask_count if interactive else (lambda n, minutes: min(DEFAULT_COUNT, n))
    pages = run(username, ROOT, LEVELS[level], last=args.last, choose=choose, nps=cfg["nps"])
    print(f"Report: {pages[-1]}")
    if not args.no_open:
        webbrowser.open(pages[-1].as_uri())


if __name__ == "__main__":
    main()
