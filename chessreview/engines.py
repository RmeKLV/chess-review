"""Every Stockfish process the program starts, so they can all be shut down at once
(Stop button, or closing the app window). No engine is left running after the app closes.

Job engines (game analysis) live only as long as their job; Stop kills them. A KeptEngine (puzzle move
checks) stays open between checks so each one skips Stockfish's start-up; it quits after a few idle
minutes, and Stop leaves it alone so a check in progress is not cut off."""
from __future__ import annotations

import threading
from contextlib import contextmanager
from pathlib import Path

import chess.engine

_lock = threading.Lock()
_running: set[chess.engine.SimpleEngine] = set()
_kept: set["KeptEngine"] = set()


@contextmanager
def open_engine(path: Path, threads: int, hash_mb: int = 1024):
    engine = chess.engine.SimpleEngine.popen_uci(str(path))
    with _lock:
        _running.add(engine)
    try:
        engine.configure({"Threads": threads, "Hash": hash_mb})
        yield engine
    finally:
        with _lock:
            _running.discard(engine)
        try:
            engine.quit()
        except (chess.engine.EngineTerminatedError, chess.engine.EngineError, TimeoutError, OSError):
            engine.close()


def close_all(jobs_only: bool = False) -> None:
    """Kill running engines right away (searches in progress end with EngineTerminatedError).
    jobs_only (the Stop button): only job engines; kept engines go on."""
    with _lock:
        engines = list(_running)
        kept = [] if jobs_only else list(_kept)
    for e in engines:
        try:
            e.close()
        except Exception:
            pass
    for k in kept:
        k.close()


class KeptEngine:
    """One Stockfish kept open between calls. Thread-safe; reopens itself if the process died."""
    IDLE = 300  # seconds unused before it quits

    def __init__(self, threads: int, hash_mb: int = 64):
        self._threads, self._hash = threads, hash_mb
        self._engine: chess.engine.SimpleEngine | None = None
        self._path: Path | None = None
        self._lock = threading.Lock()
        self._timer: threading.Timer | None = None
        with _lock:
            _kept.add(self)

    def _ensure(self, path: Path) -> chess.engine.SimpleEngine:
        if self._engine is None or self._path != Path(path):
            self._quit()
            engine = chess.engine.SimpleEngine.popen_uci(str(path))
            try:
                engine.configure({"Threads": self._threads, "Hash": self._hash})
            except Exception:
                engine.close()
                raise
            self._engine, self._path = engine, Path(path)
        self._arm()
        return self._engine

    def _arm(self) -> None:
        if self._timer:
            self._timer.cancel()
        self._timer = threading.Timer(self.IDLE, self.close)
        self._timer.daemon = True
        self._timer.start()

    def _quit(self) -> None:
        engine, self._engine, self._path = self._engine, None, None
        if engine is not None:
            try:
                engine.quit()
            except Exception:
                try:
                    engine.close()
                except Exception:
                    pass

    def warm(self, path: Path) -> None:
        """Start the engine in the background, so the first check doesn't wait for it."""
        def run():
            try:
                with self._lock:
                    self._ensure(path)
            except Exception:
                pass  # the check itself will try again and report a real problem
        threading.Thread(target=run, daemon=True).start()

    def analyse(self, path: Path, board: chess.Board, limit: chess.engine.Limit) -> dict:
        with self._lock:
            try:
                return self._ensure(path).analyse(board, limit)
            except chess.engine.EngineTerminatedError:
                self._engine = None  # it died (or was killed): one fresh try
                return self._ensure(path).analyse(board, limit)

    def is_open(self) -> bool:
        return self._engine is not None

    def close(self) -> None:
        with self._lock:
            if self._timer:
                self._timer.cancel()
                self._timer = None
            self._quit()


def running() -> int:
    with _lock:
        return len(_running)
