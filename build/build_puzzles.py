"""Build the bundled puzzle file (chessreview/puzzledata/puzzles.db) from the Lichess puzzle database.

Download lichess_db_puzzle.csv.zst from https://database.lichess.org/#puzzles (CC0), then:
    python build/build_puzzles.py downloads/lichess_db_puzzle.csv.zst
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from chessreview import puzzledb  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", type=Path, help="lichess_db_puzzle.csv or .csv.zst")
    ap.add_argument("--out", type=Path, default=puzzledb.BUNDLED)
    ap.add_argument("--per-bucket", type=int, default=10800, help="puzzles per 100 rating points (26 buckets)")
    args = ap.parse_args()
    n = puzzledb.build(puzzledb.read_rows(args.source), args.out, per_bucket=args.per_bucket, filters=True,
                       progress=lambda k: print(f"  read {k:,} puzzles", end="\r"))
    print(f"\n{n} puzzles written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
