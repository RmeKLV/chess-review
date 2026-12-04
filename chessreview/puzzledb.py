"""Puzzle storage: Lichess puzzles in a small SQLite file, sorted by rating so picks near a rating are fast.

The source is the Lichess puzzle database (CC0): https://database.lichess.org/#puzzles
"""
from __future__ import annotations

import csv
import io
import itertools
import os
import random
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator

from .analyse import Stopped

BUNDLED = Path(__file__).parent / "puzzledata" / "puzzles.db"
BUCKET = 100  # rating points per bucket when sampling the bundled slice
SLICE_MIN, SLICE_MAX = 400, 3000

# CSV columns
ID, FEN, MOVES, RATING, RD, POPULARITY, PLAYS, THEMES = range(8)


@dataclass
class Puzzle:
    id: str
    fen: str
    moves: list[str]
    rating: int
    themes: list[str]


def read_rows(path: Path) -> Iterator[list[str]]:
    """The rows of a Lichess puzzle CSV (.csv or .csv.zst), without the header."""
    path = Path(path)
    with open(path, "rb") as raw:
        yield from stream_rows(raw, compressed=path.suffix == ".zst")


def stream_rows(raw, compressed: bool = True) -> Iterator[list[str]]:
    """The rows of a Lichess puzzle CSV read from a binary stream (zstd-compressed or plain)."""
    if compressed:
        import zstandard
        raw = zstandard.ZstdDecompressor().stream_reader(raw)
    reader = csv.reader(io.TextIOWrapper(raw, encoding="utf-8", newline=""))
    for i, r in enumerate(reader):
        if i == 0 and r and r[0] == "PuzzleId":
            continue
        if len(r) >= 8:
            yield r


def _good(r: list[str]) -> bool:
    try:
        return int(r[RD]) <= 80 and int(r[POPULARITY]) >= 80 and int(r[PLAYS]) >= 500
    except ValueError:
        return False


def build(rows: Iterable[list[str]], out: Path, per_bucket: int | None, filters: bool,
          progress=None, stop=None, rng: random.Random | None = None, on_sorting=None) -> int:
    """Write the puzzle database to `out` and return how many puzzles it holds.

    per_bucket: keep at most this many puzzles per 100-point rating bucket (random sample), None = all.
    filters: keep only well-tested puzzles (rating deviation, popularity, number of plays).
    The file is written next to `out` and only renamed into place when complete.
    on_sorting: called once all rows are read, before the (slow) sorting and indexing.
    stop: checked while reading and, through SQLite, during sorting too.
    """
    out = Path(out)
    tmp = out.with_name(out.name + ".tmp")
    rng = rng or random.Random()
    out.parent.mkdir(parents=True, exist_ok=True)
    if tmp.exists():
        tmp.unlink()
    con = sqlite3.connect(tmp)
    if stop:  # lets Stop interrupt long SQLite steps (sorting, indexing, compacting)
        con.set_progress_handler(lambda: 1 if stop() else 0, 100_000)
    try:
        con.execute("create table raw (id text, fen text, moves text, rating int, themes text)")
        buckets: dict[int, list] = {}
        seen: dict[int, int] = {}
        batch = []
        for n, r in enumerate(rows, 1):
            if stop and stop():
                raise Stopped()
            if filters and not _good(r):
                continue
            try:
                item = (r[ID], r[FEN], r[MOVES], int(r[RATING]), r[THEMES])
            except ValueError:
                continue
            if per_bucket is None:
                batch.append(item)
                if len(batch) >= 10_000:
                    con.executemany("insert into raw values (?,?,?,?,?)", batch)
                    batch.clear()
            else:
                rating = min(max(item[3], SLICE_MIN), SLICE_MAX)
                b = rating // BUCKET
                seen[b] = seen.get(b, 0) + 1
                kept = buckets.setdefault(b, [])
                if len(kept) < per_bucket:
                    kept.append(item)
                else:  # reservoir sampling: every puzzle in the bucket has the same chance
                    j = rng.randrange(seen[b])
                    if j < per_bucket:
                        kept[j] = item
            if progress and n % 50_000 == 0:
                progress(n)
        if per_bucket is not None:
            batch = [item for kept in buckets.values() for item in kept]
        con.executemany("insert into raw values (?,?,?,?,?)", batch)
        if stop and stop():
            raise Stopped()
        if on_sorting:
            on_sorting()
        con.execute("create table puzzles as select * from raw order by rating")
        con.execute("drop table raw")
        con.execute("create index puzzles_rating on puzzles (rating)")
        con.commit()
        total = con.execute("select count(*) from puzzles").fetchone()[0]
        con.execute("vacuum")
    except BaseException as e:
        con.close()
        tmp.unlink(missing_ok=True)
        if isinstance(e, sqlite3.OperationalError) and stop and stop():
            raise Stopped() from None  # SQLite reports the interruption as an error
        raise
    con.close()
    os.replace(tmp, out)
    return total


def _connect(db: Path) -> sqlite3.Connection:
    """Open read-only. The path is escaped, so folder names with # or % work too."""
    from urllib.request import pathname2url
    return sqlite3.connect(f"file:{pathname2url(str(Path(db).resolve()))}?mode=ro", uri=True)


_counts: dict[str, tuple] = {}  # path -> (modified time, size, count): counting millions of rows takes a moment


def count(db: Path) -> int:
    """How many puzzles the file holds; 0 if it's missing or damaged."""
    path = Path(db)
    try:
        st = path.stat()
    except OSError:
        return 0
    if not path.is_file():
        return 0
    key = (st.st_mtime_ns, st.st_size)
    cached = _counts.get(str(path))
    if cached and cached[:2] == key:
        return cached[2]
    try:
        con = _connect(db)
        try:
            n = con.execute("select count(*) from puzzles").fetchone()[0]
        finally:
            con.close()
    except sqlite3.Error:
        n = 0
    _counts[str(path)] = (*key, n)
    return n


def pick(db: Path, lo: int, hi: int, exclude: set[str], theme: str | None,
         rng: random.Random, exhaustive: bool = False) -> Puzzle | None:
    """A random puzzle rated lo..hi, not in `exclude`, with `theme` if given; None if none is found.

    Normally tries 200 random puzzles in the range (fast even with millions); exhaustive=True checks
    every one, starting at a random place, so None then really means there is none."""
    con = _connect(db)
    try:
        first, last = con.execute("select min(rowid), max(rowid) from puzzles where rating between ? and ?",
                                  (lo, hi)).fetchone()
        if first is None:
            return None
        cols = "select id, fen, moves, rating, themes from puzzles"
        if exhaustive:
            start = rng.randint(first, last)
            rows = itertools.chain(
                con.execute(f"{cols} where rowid between ? and ? order by rowid", (start, last)),
                con.execute(f"{cols} where rowid between ? and ? order by rowid", (first, start - 1)))
        else:
            if last - first + 1 <= 200:
                candidates = list(range(first, last + 1))
                rng.shuffle(candidates)
            else:
                candidates = [rng.randint(first, last) for _ in range(200)]
            found = {r[0]: r[1:] for r in con.execute(
                f"select rowid, id, fen, moves, rating, themes from puzzles where rowid in "
                f"({','.join('?' * len(candidates))})", candidates)}
            rows = (found[c] for c in candidates if c in found)
        for r in rows:
            if r[0] in exclude:
                continue
            themes = r[4].split()
            if theme and theme not in themes:
                continue
            return Puzzle(r[0], r[1], r[2].split(), r[3], themes)
        return None
    finally:
        con.close()
