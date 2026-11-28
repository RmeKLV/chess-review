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

from chessreview.analyse import analyse_game
from chessreview.fetch import fetch_games, user_rating
from chessreview.imports import add_files, add_pasted, import_games, migrate_import_folder, read_pasted_pgn
from chessreview.report import write_game_page, write_index
from chessreview.levels import LEVELS, ask_level, benchmark, suggest_level
from install import engine_path

ROOT = Path(__file__).resolve().parent
ANALYSIS_VERSION = 3  # bump when the analysis output changes, so old games are re-analysed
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
    line = f"  [{'#' * filled}{'-' * (width - filled)}] {done:>3}/{total} {unit}"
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


def _load_cfg(root: Path) -> dict:
    p = Path(root) / "config.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _save_cfg(root: Path, cfg: dict) -> None:
    (Path(root) / "config.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")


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
    """Analyse new games and write the pages.

    nodes: engine work per move (the precision level). Games analysed with less work are redone.
    nps: this computer's speed, for time estimates.
    last=N analyses the latest N games (going further back than before if needed).
    choose(n_new, minutes) -> how many of the latest to analyse; asked when there are many new games.
    Games skipped that way are remembered and not offered again.
    """
    root = Path(root)
    games_dir, analysis_dir, reports_dir = root / "data" / "games", root / "data" / "analysis", root / "reports"
    analysis_dir.mkdir(parents=True, exist_ok=True)
    engine = engine or engine_path()

    import_dir = root / "data" / "imported"
    migrate_import_folder(root / "import", import_dir)
    online = fetch(username, games_dir)
    known = {r.id for r in online}
    imported = [r for r in import_games(import_dir, username) if r.id not in known]
    imported_ids = {r.id for r in imported}
    if imported:
        print(f"{len(imported)} game(s) you added yourself (bots, other sites).")
    elif not any(import_dir.glob("*")):
        print("Tip: to review games against chess.com bots, use add-game.bat (paste the game, or drag its file onto it).")
    recs = sorted(online + imported, key=lambda r: r.end_time)
    pending = []
    analyses = []
    for rec in recs:
        p = analysis_dir / f"{rec.id}.json"
        if p.exists():
            a = json.loads(p.read_text(encoding="utf-8"))
            if a.get("version") == ANALYSIS_VERSION and a.get("nodes", 0) >= nodes:
                analyses.append(a)
                continue
        pending.append(rec)

    cfg = _load_cfg(root)
    since = cfg.get("since")
    if last is not None:
        latest = recs[-last:] if last > 0 else []
        todo = [r for r in pending if r in latest or r.id in imported_ids]
        if latest:
            since = latest[0].end_time if since is None else min(since, latest[0].end_time)
    else:
        if since is not None:  # games you import yourself are always analysed
            pending = [r for r in pending if r.end_time >= since or r.id in imported_ids]
        todo = pending
        if choose and len(pending) > ASK_ABOVE:
            minutes = len(pending) * nodes * POSITIONS_PER_GAME / nps / 60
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
        print(f"Analysing {i}/{len(todo)}: vs {opp} ({rec.time_class})...", flush=True)
        t = time.time()
        a = analyse(rec, engine, nodes, progress=_printer("positions"))
        a["version"] = ANALYSIS_VERSION
        a["nodes"] = nodes
        (analysis_dir / f"{rec.id}.json").write_text(json.dumps(a), encoding="utf-8")
        analyses.append(a)
        print(f"  done in {time.time() - t:.0f}s", flush=True)

    pages = [write_game_page(a, reports_dir) for a in analyses]
    pages.append(write_index(analyses, reports_dir))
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
