"""Every Stockfish process the program starts, so they can all be shut down at once
(Stop button, or closing the app window). No engine is ever left running in the background."""
from __future__ import annotations

import threading
from contextlib import contextmanager
from pathlib import Path

import chess.engine

_lock = threading.Lock()
_running: set[chess.engine.SimpleEngine] = set()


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


def close_all() -> None:
    """Kill every running engine right away (searches in progress end with EngineTerminatedError)."""
    with _lock:
        engines = list(_running)
    for e in engines:
        try:
            e.close()
        except Exception:
            pass


def running() -> int:
    with _lock:
        return len(_running)
