"""The analysis flow, in steps the command line and the app share.

collect -> select -> analyse_games -> write_pages. Progress is reported through callbacks,
and a stop() callback can end the work between positions (the unfinished game isn't saved).
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import __version__
from .analyse import PV_LEN, WORK_PER_POSITION, Stopped, analyse_game
from .fetch import GameRecord, fetch_games
from .imports import import_games, migrate_import_folder
from .report import write_game_page, write_index

__all__ = ["Stopped", "Collected", "collect", "select", "analyse_games", "write_pages",
           "load_cfg", "save_cfg", "estimate_minutes", "ANALYSIS_VERSION",
           "delete_reviews", "restore_games", "favourite_ids", "set_favourite", "expired_reviews", "removed_ids", "reviews_size"]

ANALYSIS_VERSION = 3  # bump when the analysis output changes, so old games are re-analysed
POSITIONS_PER_GAME = 70  # rough average, for time estimates


def read_json(path: Path):
    """The file's JSON, or None if it's missing or damaged (a damaged file is renamed to .bad and skipped)."""
    path = Path(path)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError):
        os.replace(path, path.with_name(path.name + ".bad"))
        return None


def write_json(path: Path, data) -> None:
    """Write via a temporary file, so a crash mid-save never leaves a half-written file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2 if path.name == "config.json" else None), encoding="utf-8")
    os.replace(tmp, path)


def load_cfg(root: Path) -> dict:
    cfg = read_json(Path(root) / "config.json")
    return cfg if isinstance(cfg, dict) else {}


def save_cfg(root: Path, cfg: dict) -> None:
    write_json(Path(root) / "config.json", cfg)


def import_dir(root: Path) -> Path:
    return Path(root) / "data" / "imported"


@dataclass
class Collected:
    recs: list[GameRecord]                 # every game, oldest first
    unanalysed: list[GameRecord]           # not analysed (at this level) yet
    pending: list[GameRecord]              # unanalysed and not skipped earlier
    analyses: list[dict]                   # finished analyses
    imported_ids: set[str] = field(default_factory=set)  # added by hand (also if downloaded as well)
    lower: list[dict] = field(default_factory=list)      # finished analyses at a lower level than asked for


def collect(root: Path, username: str, nodes: int, fetch=fetch_games) -> Collected:
    root = Path(root)
    migrate_import_folder(root / "import", import_dir(root))
    online = fetch(username, root / "data" / "games")
    known = {r.id for r in online}
    added = {r.id: r for r in import_games(import_dir(root), username)}  # a game added twice counts once
    imported_ids = set(added)
    imported = [r for r in added.values() if r.id not in known]
    removed = removed_ids(root)
    recs = sorted((r for r in online + imported if r.id not in removed), key=lambda r: r.end_time)
    analysis_dir = root / "data" / "analysis"
    unanalysed, analyses, lower = [], [], []
    for rec in recs:
        a = read_json(analysis_dir / f"{rec.id}.json")
        if isinstance(a, dict) and a.get("version") == ANALYSIS_VERSION and a.get("user_color") == rec.user_color:
            if a.get("nodes", 0) >= nodes:
                analyses.append(a)
                continue
            lower.append(a)
        unanalysed.append(rec)
    since = load_cfg(root).get("since")
    pending = [r for r in unanalysed if since is None or r.end_time >= since or r.id in imported_ids]
    return Collected(recs, unanalysed, pending, analyses, imported_ids, lower)


def select(col: Collected, root: Path, count: int | None = None, last: int | None = None) -> list[GameRecord]:
    """Which games to analyse now. count: the latest N pending (None = all). last: the latest N games
    overall, going further back than before. Games skipped are remembered and not offered again."""
    cfg = load_cfg(root)
    since = cfg.get("since")
    if last is not None:
        latest = col.recs[-last:] if last > 0 else []
        todo = [r for r in col.unanalysed if r in latest or r.id in col.imported_ids]
        if latest:
            since = latest[0].end_time if since is None else min(since, latest[0].end_time)
    else:
        todo = col.pending if count is None else (col.pending[-count:] if count > 0 else [])
        if todo and len(todo) < len(col.pending):
            since = todo[0].end_time
    if since is not None and since != cfg.get("since"):
        cfg["since"] = since
        save_cfg(root, cfg)
    return todo


def has_short_lines(analysis: dict) -> bool:
    """Analysed by a version that kept shorter engine lines (before 1.1.1: 6 half-moves)."""
    return analysis.get("pv_len", 6) < PV_LEN


def estimate_minutes(games: int, nodes: int, nps: float) -> float:
    return games * nodes * POSITIONS_PER_GAME * WORK_PER_POSITION / nps / 60


def analyse_games(todo: list[GameRecord], root: Path, nodes: int, engine, analyse=analyse_game,
                  on_game=None, on_progress=None, on_done=None, stop=None) -> list[dict]:
    """Analyse and save each game. Raises Stopped if stop() becomes true; finished games stay saved."""
    analysis_dir = Path(root) / "data" / "analysis"
    analysis_dir.mkdir(parents=True, exist_ok=True)
    out = []
    for i, rec in enumerate(todo, 1):
        if stop and stop():
            raise Stopped()
        if on_game:
            on_game(i, len(todo), rec)
        t = time.time()
        a = analyse(rec, engine, nodes, progress=on_progress, stop=stop)
        a["version"] = ANALYSIS_VERSION
        a["nodes"] = nodes
        a["pv_len"] = PV_LEN
        write_json(analysis_dir / f"{rec.id}.json", a)
        out.append(a)
        if on_done:
            on_done(i, len(todo), rec, time.time() - t)
    return out


PAGES_STAMP = ".made_by"  # in reports/: the version that wrote the pages


def pages_current(root: Path) -> bool:
    """Were the review pages written by this version? (An update may change how they look.)"""
    p = Path(root) / "reports" / PAGES_STAMP
    try:
        return p.read_text(encoding="utf-8").strip() == __version__
    except OSError:
        return False


def write_pages(root: Path, analyses: list[dict], listed: list[dict] | None = None) -> Path:
    """Write the page of every analysis, and the index page. listed: the games in the index (None = all)."""
    reports = Path(root) / "reports"
    for a in analyses:
        write_game_page(a, reports)
    index = write_index(analyses if listed is None else listed, reports)
    (reports / PAGES_STAMP).write_text(__version__, encoding="utf-8")
    return index


# ---------- deleting reviews ----------
REMOVED_FILE = "removed.json"  # in data/: ids of deleted reviews, so their games aren't offered again
FAVOURITES_FILE = "favourites.json"  # in data/: ids of favourite games, never deleted automatically
KEEP_DAYS = (30, 90, 180, 365)  # the choices for deleting reviews automatically


def removed_ids(root: Path) -> set[str]:
    ids = read_json(Path(root) / "data" / REMOVED_FILE)
    return set(ids) if isinstance(ids, list) else set()


def _save_removed(root: Path, ids: set[str]) -> None:
    write_json(Path(root) / "data" / REMOVED_FILE, sorted(ids))


def favourite_ids(root: Path) -> set[str]:
    ids = read_json(Path(root) / "data" / FAVOURITES_FILE)
    return set(ids) if isinstance(ids, list) else set()


def set_favourite(root: Path, game_id: str, on: bool) -> None:
    favs = favourite_ids(root)
    favs = favs | {game_id} if on else favs - {game_id}
    write_json(Path(root) / "data" / FAVOURITES_FILE, sorted(favs))


def delete_reviews(root: Path, ids) -> int:
    """Delete the reviews (analysis and page) of these games and remember them, so the games aren't
    offered for analysis again. Returns how many reviews were deleted."""
    root = Path(root)
    ids = {str(i) for i in ids}
    n = 0
    for gid in ids:
        if "/" in gid or "\\" in gid or gid.startswith("."):
            continue  # ids are file names; never let one point elsewhere
        analysis = root / "data" / "analysis" / f"{gid}.json"
        if analysis.exists():
            analysis.unlink()
            n += 1
        page = root / "reports" / f"game_{gid}.html"
        if page.exists():
            page.unlink()
    if ids:
        _save_removed(root, removed_ids(root) | ids)
        favs = favourite_ids(root)
        if favs & ids:
            write_json(root / "data" / FAVOURITES_FILE, sorted(favs - ids))
    return n


def restore_games(root: Path, ids) -> None:
    """Games added again by hand: offer them for analysis again."""
    removed = removed_ids(root)
    if removed & set(ids):
        _save_removed(root, removed - set(ids))


def expired_reviews(root: Path, keep_days: int | None, now: float | None = None) -> list[str]:
    """Reviews made more than keep_days ago (by the date the game was analysed). Favourites are kept."""
    if not keep_days:
        return []
    cutoff = (now or time.time()) - keep_days * 86400
    d = Path(root) / "data" / "analysis"
    favs = favourite_ids(root)
    return [p.stem for p in d.glob("*.json") if p.stat().st_mtime < cutoff and p.stem not in favs] if d.is_dir() else []


def reviews_size(root: Path) -> int:
    """Bytes used by the reviews: analyses and pages."""
    root = Path(root)
    files = list((root / "data" / "analysis").glob("*.json")) + list((root / "reports").glob("game_*.html"))
    return sum(p.stat().st_size for p in files)
