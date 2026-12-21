"""What the app's buttons call (exposed to the page through pywebview's js_api).

Every method returns plain JSON-able data and never raises to the page: problems come back as
{"ok": False, "error": "..."}. Long jobs (engine download, speed test, analysis) run on one worker
thread and report through notify(name, data):
  progress  {job, done, total, label, seconds_left}
  game      {i, total, opponent, type}            (analysis only)
  finished  {job, ok, error?, ...}
"""
from __future__ import annotations

import functools
import json
import os
import sqlite3
import threading
import time
from pathlib import Path

from .. import DONATE_URL, __version__, core, engines, puzzledb
from ..analyse import analyse_game
from ..updates import RELEASES_PAGE, newer_version
from ..fetch import USER_AGENT, fetch_games, player_exists, puzzle_seed as _puzzle_seed, user_rating
from ..imports import add_files as _add_files, add_pasted as _add_pasted, game_ids
from ..puzzles import Trainer
from ..levels import DEPTH, LEVELS, ORDER, benchmark, estimate_minutes, suggest_level
from ..report import _pieces_json, _counts, _date, _opponent, outcome, write_game_page, write_index

DEFAULT_NPS = 2_000_000
PUZZLES_URL = "https://database.lichess.org/lichess_db_puzzle.csv.zst"
OFFLINE_PUZZLES = "Couldn't download the puzzles. Check your internet connection and try again."
DISK_PUZZLES = ("Couldn't save the puzzles on this computer ({}). Check that there are about 2 GB of free "
                "disk space and that no other program is using the data folder, then try again.")
NOTHING_ADDED = ("No game was added. Copy the whole PGN text (on chess.com: Share, then PGN, then Copy), "
                 "and check that your chess.com username is White or Black in it.")


def _safe(method):
    """Page-facing methods never raise: an unexpected problem comes back as an error message."""
    @functools.wraps(method)
    def wrapper(*args, **kwargs):
        try:
            return method(*args, **kwargs)
        except Exception as e:
            return {"ok": False, "error": f"Something went wrong: {e}"}
    return wrapper


class _SafeMethods(type):
    def __new__(mcs, name, bases, ns):
        for key, value in list(ns.items()):
            if callable(value) and not key.startswith("_") and key != "wait":
                ns[key] = _safe(value)
        return super().__new__(mcs, name, bases, ns)


class Api(metaclass=_SafeMethods):
    def __init__(self, root: Path, notify, fetch=fetch_games, analyse=analyse_game, bench=benchmark,
                 download=None, exists=player_exists, rating=user_rating, puzzle_seed=_puzzle_seed,
                 download_puzzles=None, latest=newer_version):
        from install import download_engine  # the installer module also works without the app
        self._root = Path(root)
        self._notify = notify
        self._fetch, self._analyse, self._bench = fetch, analyse, bench
        self._download = download or download_engine
        self._exists, self._rating = exists, rating
        self._puzzle_seed = puzzle_seed
        self._download_puzzles = download_puzzles or _open_puzzles_download
        self._latest = latest
        self._trainer: Trainer | None = None
        self._analyses_cache: tuple | None = None
        self._thread: threading.Thread | None = None
        self._job: str | None = None  # the name of the latest job
        self._stop = threading.Event()
        self._lock = threading.Lock()

    # ---------- helpers ----------
    def _cfg(self) -> dict:
        return core.load_cfg(self._root)

    def _save(self, **changes) -> None:
        cfg = self._cfg()
        cfg.update(changes)
        core.save_cfg(self._root, cfg)

    def _engine(self) -> Path:
        from install import engine_path
        return engine_path(self._root)

    def _nodes(self) -> int:
        return LEVELS.get(self._cfg().get("level"), LEVELS["deep"])

    def _progress(self, job: str, label: str):
        start = time.time()

        def report(done, total):
            elapsed = time.time() - start
            left = elapsed / done * (total - done) if done else None
            self._notify("progress", {"job": job, "done": done, "total": total, "label": label,
                                      "seconds_left": None if left is None else round(left)})
        return report

    def _start(self, job: str, work) -> dict:
        with self._lock:
            if self._thread and self._thread.is_alive():
                return {"ok": False, "error": "Busy with another task. Wait for it to finish, or press Stop."}
            self._stop.clear()
            self._job = job

            def target():
                try:
                    result = work() or {}
                    self._notify("finished", {"job": job, "ok": True, **result})
                except Exception as e:  # shown to the user, never crashes the app
                    self._notify("finished", {"job": job, "ok": False, "error": str(e)})

            self._thread = threading.Thread(target=target, name=f"job-{job}", daemon=True)
            self._thread.start()
        return {"ok": True}

    def wait(self, timeout: float | None = None) -> None:
        t = self._thread
        if t:
            t.join(timeout)

    # ---------- state ----------
    def state(self) -> dict:
        cfg = self._cfg()
        nps = cfg.get("nps") or DEFAULT_NPS
        suggested = suggest_level(cfg.get("rating"))
        busy = bool(self._thread and self._thread.is_alive())
        return {
            "version": __version__,
            "donate_url": DONATE_URL,
            "username": cfg.get("username"),
            "rating": cfg.get("rating"),
            "engine": self._engine().exists(),
            "nps": cfg.get("nps"),
            "level": cfg.get("level") if cfg.get("level") in LEVELS else None,
            "levels": [{"name": n, "depth": DEPTH[n], "minutes": round(estimate_minutes(n, nps), 1),
                        "suggested": n == suggested} for n in ORDER],
            "busy": busy,
            "job": self._job if busy else None,
            "data_folder": str(self._root / "data"),
        }

    def set_username(self, name: str) -> dict:
        name = (name or "").strip()
        if not name:
            return {"ok": False, "error": "Type your chess.com username."}
        found = self._exists(name)
        if found is None:
            return {"ok": False, "error": "Couldn't reach chess.com. Check your internet connection and try again."}
        if not found:
            return {"ok": False, "error": f"\"{name}\" was not found on chess.com. Check the spelling."}
        cfg = self._cfg()
        if (cfg.get("username") or "").lower() != name.lower():
            cfg.pop("since", None)  # a different player: start fresh
        cfg["username"] = name
        cfg["rating"] = self._rating(name)
        core.save_cfg(self._root, cfg)
        return {"ok": True, "rating": cfg["rating"]}

    def set_level(self, name: str) -> dict:
        if name not in LEVELS:
            return {"ok": False, "error": "Unknown level."}
        self._save(level=name)
        return {"ok": True}

    # ---------- jobs ----------
    def download_engine(self) -> dict:
        def work():
            self._download(self._root, progress=self._progress("engine", "MB"))
            return {}
        return self._start("engine", work)

    def speed_test(self) -> dict:
        def work():
            try:
                nps = round(self._bench(self._engine(), progress=self._progress("speed", "tests")))
            except Exception:
                if self._stop.is_set():  # Stop shuts the engine down mid-test: not an error
                    return {"stopped": True}
                raise
            self._save(nps=nps)
            return {"nps": nps}
        return self._start("speed", work)

    def new_games(self) -> dict:
        cfg = self._cfg()
        if not cfg.get("username"):
            return {"count": 0, "minutes": 0, "offline": False}
        col = core.collect(self._root, cfg["username"], self._nodes(), fetch=self._fetch)
        n = len(col.pending)
        from .. import fetch as fetch_module
        return {"count": n, "offline": fetch_module.LAST_ERROR is not None, "minutes": round(core.estimate_minutes(n, self._nodes(), cfg.get("nps") or DEFAULT_NPS), 1),
                "minutes_each": round(core.estimate_minutes(1, self._nodes(), cfg.get("nps") or DEFAULT_NPS), 1)}

    def old_reviews(self) -> dict:
        """Games reviewed by an older version with shorter lines, and how long re-analysing them takes."""
        n = sum(1 for a in self._my_analyses() if core.has_short_lines(a))
        cfg = self._cfg()
        return {"count": n, "minutes": round(core.estimate_minutes(n, self._nodes(), cfg.get("nps") or DEFAULT_NPS), 1)}

    def analyse(self, count: int | None = None, only_added: bool = False, old_reviews: bool = False) -> dict:
        """count: the latest N new games (None = all). only_added: just games added with Add game.
        old_reviews: re-analyse the games an older version reviewed with shorter lines."""
        def work():
            cfg = self._cfg()
            nodes = self._nodes()
            col = core.collect(self._root, cfg["username"], nodes, fetch=self._fetch)
            if old_reviews:
                old = {a["id"] for a in self._my_analyses() if core.has_short_lines(a)}
                todo = [r for r in col.recs if r.id in old]
            elif only_added:
                todo = [r for r in col.unanalysed if r.id in col.imported_ids]
            else:
                todo = core.select(col, self._root, count=count)
            report = {}

            def on_game(i, n, rec):
                report["fn"] = self._progress("analyse", "%")
                self._notify("game", {"i": i, "total": n, "opponent": _opponent_of(rec), "type": rec.time_class})

            done = []
            stopped = False
            try:
                core.analyse_games(todo, self._root, nodes, self._engine(), analyse=self._analyse,
                                   on_game=on_game, on_progress=lambda d, t: report["fn"](d, t),
                                   on_done=lambda i, n, rec, s: done.append(rec.id), stop=self._stop.is_set)
            except core.Stopped:
                stopped = True
            self._write_pages(self._all_analyses())
            return {"analysed": len(done), "stopped": stopped}
        return self._start("analyse", work)

    def stop(self) -> dict:
        """Stop the running job now: finished games stay saved, the current one is dropped."""
        self._stop.set()
        engines.close_all(jobs_only=True)  # a puzzle move check in progress goes on
        return {"ok": True}

    def _all_analyses(self) -> list[dict]:
        d = self._root / "data" / "analysis"
        out = []
        for p in d.glob("*.json") if d.is_dir() else []:
            a = core.read_json(p)
            if isinstance(a, dict) and a.get("version") == core.ANALYSIS_VERSION:
                out.append(a)
        return out

    def _mine(self, analyses: list[dict]) -> list[dict]:
        """Only the current player's reviews. Those of an earlier username stay saved, and show again when
        that name is set again."""
        user = (self._cfg().get("username") or "").lower()
        return [a for a in analyses if not user or a[a["user_color"]].lower() == user]

    def _my_analyses(self) -> list[dict]:
        return self._mine(self._all_analyses())

    def _write_pages(self, analyses: list[dict]) -> None:
        core.write_pages(self._root, analyses, listed=self._mine(analyses))

    # ---------- the game list ----------
    def games(self) -> list[dict]:
        self._auto_delete()
        rows = []
        reports = self._root / "reports"
        analyses = self._all_analyses()
        if analyses and not core.pages_current(self._root):
            self._write_pages(analyses)  # written by an older version: refresh them once
        analyses = self._mine(analyses)
        favs = core.favourite_ids(self._root)
        for a in sorted(analyses, key=lambda a: a["end_time"], reverse=True):
            page = reports / f"game_{a['id']}.html"
            if not page.exists():
                write_game_page(a, reports)
            c = _counts(a)
            rows.append({"id": a["id"], "date": _date(a), "opponent": _opponent(a), "color": a["user_color"],
                         "type": a["time_class"], "outcome": outcome(a["result"]), "result": a["result"],
                         "moves": len(a["moves"]) // 2 + len(a["moves"]) % 2, "blunders": c["blunder"],
                         "mistakes": c["mistake"], "inaccuracies": c["inaccuracy"],
                         "url": f"/reports/game_{a['id']}.html", "favourite": a["id"] in favs})
        return rows

    # ---------- deleting reviews ----------
    def _deleted(self, ids) -> int:
        n = core.delete_reviews(self._root, ids)
        if n:
            write_index(self._my_analyses(), self._root / "reports")
        return n

    def _auto_delete(self) -> None:
        old = core.expired_reviews(self._root, self._cfg().get("keep_days"))
        if old:
            self._deleted(old)

    def delete_review(self, game_id: str) -> dict:
        """Delete one game's review. The game isn't offered for analysis again (unless added by hand)."""
        if not self._deleted([game_id]):
            return {"ok": False, "error": "That review was already deleted."}
        return {"ok": True}

    def set_favourite(self, game_id: str, on: bool) -> dict:
        """Favourite games show in the Favourites tab and are never deleted automatically."""
        game_id = str(game_id)
        if "/" in game_id or "\\" in game_id or not (self._root / "data" / "analysis" / f"{game_id}.json").exists():
            return {"ok": False, "error": "That review was deleted."}
        core.set_favourite(self._root, game_id, bool(on))
        return {"ok": True}

    def storage(self) -> dict:
        """How much space the reviews use, and the setting for deleting them automatically."""
        return {"bytes": core.reviews_size(self._root), "keep_days": self._cfg().get("keep_days"),
                "choices": list(core.KEEP_DAYS)}

    def expired_count(self, days: int | None) -> dict:
        """How many reviews set_keep_days(days) would delete right away (the page asks before it does)."""
        return {"ok": True, "count": len(core.expired_reviews(self._root, days))}

    def set_keep_days(self, days: int | None) -> dict:
        """Delete reviews automatically this many days after they were made (None: keep them)."""
        if days is not None and days not in core.KEEP_DAYS:
            return {"ok": False, "error": "Unknown choice."}
        self._save(keep_days=days)
        before = len(core.expired_reviews(self._root, days))
        self._auto_delete()
        return {"ok": True, "deleted": before}

    def overview(self) -> dict:
        rows = self.games()
        n = len(rows)
        outcomes = [r["outcome"] for r in rows]
        return {"games": n, "won": outcomes.count("Won"), "drawn": outcomes.count("Draw"),
                "lost": outcomes.count("Lost"),
                "blunders_per_game": round(sum(r["blunders"] for r in rows) / n, 1) if n else 0}

    # ---------- adding games ----------
    def add_pasted(self, text: str) -> dict:
        user = self._cfg().get("username") or ""
        core.restore_games(self._root, game_ids(text or "", user))
        n = _add_pasted(text or "", core.import_dir(self._root), user)
        return {"ok": n > 0, "added": n, "message": f"Added {n} game{'s' if n != 1 else ''}." if n else NOTHING_ADDED}

    def add_files(self, paths: list[str]) -> dict:
        user = self._cfg().get("username") or ""
        for path in paths or []:
            try:
                core.restore_games(self._root, game_ids(Path(path).read_text(encoding="utf-8", errors="replace"), user))
            except OSError:
                pass  # add_files reports files it can't read
        n = _add_files(paths or [], core.import_dir(self._root), user)
        return {"ok": n > 0, "added": n, "message": f"Added {n} game{'s' if n != 1 else ''}." if n else NOTHING_ADDED}

    # ---------- puzzles ----------
    def _analyses_for_puzzles(self) -> list[dict]:
        """The player's reviewed games, re-read only when the analysis folder or the username changes."""
        d = self._root / "data" / "analysis"
        files = tuple(sorted((p.name, p.stat().st_mtime_ns) for p in d.glob("*.json"))) if d.is_dir() else ()
        key = (self._cfg().get("username"), files)
        if not self._analyses_cache or self._analyses_cache[0] != key:
            self._analyses_cache = (key, self._my_analyses())
        return self._analyses_cache[1]

    def _seed(self) -> int | None:
        cfg = self._cfg()
        seed = self._puzzle_seed(cfg["username"]) if cfg.get("username") else None
        return seed or cfg.get("rating")

    def _puzzles(self) -> Trainer:
        if self._trainer is None:
            self._trainer = Trainer(self._root, seed_rating=self._seed,
                                    engine_path=lambda: self._engine() if self._engine().exists() else None,
                                    analyses=self._analyses_for_puzzles)
        return self._trainer

    def pieces(self) -> dict:
        return json.loads(_pieces_json())

    def puzzle_next(self) -> dict:
        return self._puzzles().next()

    def puzzle_current(self) -> dict:
        return self._puzzles().current()

    def puzzle_move(self, uci: str) -> dict:
        return self._puzzles().move(uci)

    def puzzle_hint(self) -> dict:
        return self._puzzles().hint()

    def puzzle_solution(self) -> dict:
        return self._puzzles().solution()

    def puzzle_stats(self) -> dict:
        return self._puzzles().stats()

    def puzzles_reset(self) -> dict:
        self._puzzles().reset()
        return {"ok": True}

    def puzzles_remove_full(self) -> dict:
        if self._thread and self._thread.is_alive():
            return {"ok": False, "error": "Busy with another task. Wait for it to finish, or press Stop."}
        for p in (self._root / "data").glob("puzzles_full.db*"):
            p.unlink()
        return {"ok": True}

    def puzzles_download_full(self) -> dict:
        """Download all Lichess puzzles (~310 MB) and build data/puzzles_full.db from them."""
        def work():
            try:
                return _download_and_build()
            except _NetworkError as e:  # no internet, connection dropped, server error
                raise RuntimeError(OFFLINE_PUZZLES) from e
            except (OSError, sqlite3.Error) as e:  # disk full, file in use, no permission
                raise RuntimeError(DISK_PUZZLES.format(e)) from e

        def _download_and_build():
            out = self._puzzles().full_db()
            try:
                raw, total = self._download_puzzles()
            except Exception as e:
                raise _NetworkError(str(e)) from e
            report = self._progress("puzzles", "MB")
            stream = _Counting(raw, lambda n: report(round(n / 1e6), round(total / 1e6) if total else 0),
                               self._stop.is_set, total)
            try:
                count = puzzledb.build(puzzledb.stream_rows(stream), out, per_bucket=None, filters=False,
                                       stop=self._stop.is_set,
                                       on_sorting=lambda: self._notify("progress", {"job": "puzzles", "phase": "sorting"}))
            except core.Stopped:
                return {"stopped": True}
            finally:
                raw.close()
            return {"puzzles": count}
        return self._start("puzzles", work)

    # ---------- updates ----------
    def check_update(self) -> dict:
        """{"version": "x.y.z"} when a newer release is out and not dismissed, else {"version": None}."""
        v = self._latest(__version__)
        if v and v == self._cfg().get("dismissed_update"):
            v = None
        return {"version": v}

    def dismiss_update(self, version: str) -> dict:
        """Hide the notice for this version; a later one shows it again."""
        self._save(dismissed_update=str(version))
        return {"ok": True}

    def open_release(self) -> dict:
        """Open the latest release page in the normal web browser (only this one fixed address)."""
        import webbrowser
        webbrowser.open(RELEASES_PAGE)
        return {"ok": True}

    def open_donate(self) -> dict:
        """Open the Ko-fi page in the normal web browser (only this one fixed address)."""
        import webbrowser
        webbrowser.open(DONATE_URL)
        return {"ok": True}

    def open_data_folder(self) -> dict:
        folder = self._root / "data"
        folder.mkdir(parents=True, exist_ok=True)
        os.startfile(folder)  # Windows only, like the app
        return {"ok": True}


def _opponent_of(rec) -> str:
    return rec.black if rec.user_color == "white" else rec.white


def _open_puzzles_download():
    from urllib.request import Request, urlopen
    resp = urlopen(Request(PUZZLES_URL, headers={"User-Agent": USER_AGENT}), timeout=60)
    return resp, int(resp.headers.get("Content-Length") or 0)


class _NetworkError(OSError):
    """A problem with the download itself (not with saving it)."""


class _Counting:
    """Wraps a download stream: reports bytes read, and stops the download when Stop is pressed."""

    def __init__(self, raw, report, stopped, total=0):
        self._raw, self._report, self._stopped, self._total = raw, report, stopped, total
        self._n = self._last = 0

    def read(self, size=-1):
        if self._stopped():
            raise core.Stopped()
        try:
            data = self._raw.read(size)
        except Exception as e:
            raise _NetworkError(str(e)) from e
        if not data and self._total and self._n < self._total:
            raise _NetworkError("the download ended early")  # a cut connection can look like a normal end
        self._n += len(data)
        if self._n - self._last >= 1_000_000 or not data:
            self._last = self._n
            self._report(self._n)
        return data

    def readable(self):
        return True
