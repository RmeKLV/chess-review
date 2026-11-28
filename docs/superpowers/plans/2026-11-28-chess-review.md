# Chess.com Game Review Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One-click tool that downloads a chess.com user's games, analyses every move with Stockfish, and writes browsable HTML review pages that show mistakes.

**Architecture:** A Python package `chessreview/` in four parts: fetch (chess.com API to JSON cache), analyse (python-chess + Stockfish to per-game analysis JSON), labels/grading (pure functions), and report (analysis JSON to static HTML with an embedded vanilla-JS board). `main.py` ties them together and skips games already analysed.

**Tech Stack:** Python 3.11, `python-chess`, `pytest`, Stockfish (official Windows build), vanilla HTML/JS/SVG (no CDN, works offline).

**Spec:** `docs/superpowers/specs/2026-11-28-chess-review-design.md`

## Global Constraints

- Windows 11, Python 3.11. All files live in `D:\AI projects\Chess training`.
- Stockfish: the official build from github.com/official-stockfish/Stockfish/releases only, at `engine/stockfish.exe`. **Ask the user before downloading** (state the filename and size).
- chess.com requests send `User-Agent: chess-review-tool` and nothing personal.
- Grading follows the Lichess method: winning chances `wc(cp) = 2/(1+exp(-0.00368208*cp)) - 1` (range -1..1, from the mover's point of view). A drop of ≥0.3 is a blunder, ≥0.2 a mistake, ≥0.1 an inaccuracy.
- A label is attached only when its condition is provably met by the board plus the engine's best line (anti-goal: wrong explanations).
- Engine budget: `Limit(time=2.0)` per position, `Threads = os.cpu_count()`, `Hash = 1024`, which targets 2–4 minutes per game. Make it configurable via `--time`.
- Only `rules == "chess"` games are analysed (skip chess960 and other variants).

## Review Focus

1. **The user plays Black:** the board must be flipped and "your" mistakes must be Black's moves. Covered by a test in Task 3 and in Task 4.
2. **A game with 0–1 moves** (abandoned or resigned immediately) must produce a page without crashing. Covered by a test in Task 3.
3. **Mate scores** must not break grading or the graph: convert with `mate_score=10000` and clamp the graph to ±1000 cp. Covered by a test in Task 2.
4. **Network error or HTTP 429 from chess.com:** keep the cached games, print a warning and continue. Covered by a test in Task 1.
5. **Username case** (`EXAMPLEUSER` vs `<username>`): match the colour case-insensitively. Covered by a test in Task 1.

---

### Task 1: Project setup + fetching games

**Files:**
- Create: `requirements.txt` (`chess>=1.10`, `pytest`), `chessreview/__init__.py`, `chessreview/fetch.py`, `.gitignore` (`engine/`, `data/`, `reports/`, `__pycache__/`)
- Test: `tests/test_fetch.py`

**Interfaces:**
- Produces: `GameRecord` dataclass `(id: str, pgn: str, user_color: str  # "white"|"black", time_class: str, end_time: int, white: str, black: str, result: str)`; `fetch_games(username: str, cache_dir: Path, http_get=urlopen_json) -> list[GameRecord]` (reads and writes `cache_dir/<id>.json`; the id is the last path segment of the game `url`); `urlopen_json(url: str) -> dict`.

- [ ] Step 1: `git init` and install dependencies: `python -m pip install -r requirements.txt`
- [ ] Step 2: Write tests, using a fake `http_get` that returns an archives list plus one month with 2 games (one `rules: "chess960"`):
  - `test_fetch_saves_standard_games_only`: returns 1 record and writes 1 cache file
  - `test_user_color_case_insensitive`: username `"EXAMPLEUSER"`, game black=`"<username>"` gives `user_color == "black"`
  - `test_network_error_returns_cached`: pre-seed the cache with 1 game, `http_get` raises `URLError`; the result has 1 record and nothing is raised
- [ ] Step 3: Run `pytest tests/test_fetch.py -v`. Expected: FAIL (module missing).
- [ ] Step 4: Implement `fetch.py`. The API is `https://api.chess.com/pub/player/{u}/games/archives`, then each archive URL. Re-download only the current and last month if they're already cached; older months only when no game from that month is cached.
- [ ] Step 5: Run the tests. Expected: PASS. Commit `feat: fetch chess.com games`.

### Task 2: Grading + labels (pure functions)

**Files:**
- Create: `chessreview/grading.py`, `chessreview/labels.py`
- Test: `tests/test_grading.py`, `tests/test_labels.py`

**Interfaces:**
- Produces:
  - `winning_chances(cp: int) -> float`
  - `grade(cp_before: int, cp_after: int) -> str | None` (both from the mover's POV; returns `"blunder"|"mistake"|"inaccuracy"|None`)
  - `score_to_cp(score: chess.engine.PovScore, color: chess.Color) -> int` (`mate_score=10000`)
  - `PIECE_NAMES` dict
  - `label_move(board_before: chess.Board, played: chess.Move, best: chess.Move, reply_best: chess.Move | None, mate_before: int | None, mate_after_for_opponent: int | None) -> str | None`

- [ ] Step 1: Write tests:
  - `winning_chances(0) == 0`
  - `grade(0, -1000) == "blunder"`
  - `grade(0, -60) is None`
  - `grade(300, 0)` is `"mistake"` or worse, checked by computing the drop explicitly in the test
  - `score_to_cp` of `Mate(2)` gives 10000 − 2 and keeps the sign for the losing side
  - Label tests, each with a FEN:
    - **missed mate:** `mate_before=1`, played ≠ best gives `"Missed checkmate in 1 (best: …)"`
    - **walked into mate:** `mate_after_for_opponent=2`, `mate_before is None` gives `"Walked into checkmate in 2"`
    - **hung piece:** after `played`, `reply_best` captures a non-pawn piece of the mover on a square with no mover defenders gives `"Left your knight on c4 undefended"` (square and piece name taken from the board)
    - **missed free piece:** `best` captures an opponent non-pawn piece whose square has no opponent defenders before the move, and played ≠ best, gives `"Missed a free bishop on e5"`
    - **plain bad move:** none of the above gives `None`
- [ ] Step 2: Run `pytest tests/test_grading.py tests/test_labels.py -v`. Expected: FAIL.
- [ ] Step 3: Implement. Priority order when several apply: missed mate, walked into mate, hung piece, missed free piece. The defender checks use `board.attackers(color, square)` on the relevant board (after the move for a hung piece, before it for a free piece).
- [ ] Step 4: Run the tests. Expected: PASS. Commit `feat: move grading and plain-words labels`.

### Task 3: Engine analysis

**Files:**
- Create: `chessreview/analyse.py`, `setup_engine.md` (one paragraph: where to get `stockfish-windows-x86-64-avx2.zip` and where to unzip it)
- Test: `tests/test_analyse.py` (skipped if `engine/stockfish.exe` is missing)

**Interfaces:**
- Consumes: `GameRecord`, `grade`, `score_to_cp`, `label_move`.
- Produces: `analyse_game(rec: GameRecord, engine_path: Path, time_per_move: float = 2.0) -> dict` with keys `id, white, black, user_color, result, time_class, end_time, start_fen, moves: list[dict]`. Each move dict has:
  - `ply, san, uci, color` (`"white"|"black"`), `fen_before`
  - `eval_after_white_cp` (clamped ±1000, for the graph)
  - `best_san, best_uci, pv_san` (up to 6 moves)
  - `grade, label`
  - `is_user: bool`, `missed_chance: bool`

- [ ] Step 1: Ask the user for permission, then download the official Stockfish avx2 zip into a new empty `downloads/` folder and extract `stockfish.exe` to `engine/`. Verify with `engine\stockfish.exe` → `uci` → `uciok`.
- [ ] Step 2: Write tests with `time_per_move=0.05`:
  - `test_fools_mate_user_white`: PGN `1. f3 e5 2. g4 Qh4#` with the user as white. `moves[2]` (g4) has `grade == "blunder"` and `label` starts with `"Walked into checkmate"`.
  - `test_user_black_flags_black_moves`: same game with the user as black. Exactly the black moves have `is_user`.
  - `test_empty_game`: a PGN with no moves returns `moves == []`.
  - `test_missed_chance`: a position where the opponent hangs a queen and the user doesn't take it gives `missed_chance` on the user's move.
- [ ] Step 3: Run `pytest tests/test_analyse.py -v`. Expected: FAIL.
- [ ] Step 4: Implement. Analyse each position once with `multipv=1` and reuse it: the eval after move N is the eval before move N+1, plus one final position. A terminal position (mate or stalemate) is scored from the board, not the engine. `missed_chance` = the previous opponent move graded `"blunder"` and this user move graded `"mistake"` or worse.
- [ ] Step 5: Run the tests. Expected: PASS. Commit `feat: stockfish game analysis`.

### Task 4: HTML report

**Files:**
- Create: `chessreview/report.py`, `chessreview/templates/game.html`, `chessreview/templates/index.html`
- Test: `tests/test_report.py`

**Interfaces:**
- Consumes: the analysis dicts from Task 3.
- Produces: `write_game_page(analysis: dict, out_dir: Path) -> Path` (writes `out_dir/game_<id>.html`) and `write_index(analyses: list[dict], out_dir: Path) -> Path` (writes `out_dir/index.html`, newest first).

- [ ] Step 1: Write tests using a hand-made analysis dict:
  - the page contains the embedded JSON (`const GAME =`)
  - the user is black, so the page has `orientation: "black"`
  - an empty `moves` list still writes a page
  - each index row links `game_<id>.html` and shows opponent, result, time class, date, and counts of blunders, mistakes and inaccuracies
- [ ] Step 2: Run `pytest tests/test_report.py -v`. Expected: FAIL.
- [ ] Step 3: Implement. Templates use `string.Template`; the JSON goes in via `json.dumps` with `</` escaped. The game page JS is vanilla:
  - board: an 8×8 grid, pieces as inline SVG or Unicode glyphs, flipped for black
  - positions from `fen_before` plus a final FEN
  - ←/→ and Home/End to step through moves
  - an SVG arrow for `best_uci` on flagged moves
  - an SVG eval graph where clicking jumps to that ply
  - a sidebar listing the user's flagged moves (grade colour, played vs best, label, PV, a "missed chance" badge); clicking one jumps there
  - works in light and dark mode
- [ ] Step 4: Run the tests. Expected: PASS. Open one page manually in the browser pane and check it. Commit `feat: html review pages`.

### Task 5: Entry point + one-click run

**Files:**
- Create: `main.py`, `analyse.bat`, `README.md` (how to run, about 10 lines)
- Test: `tests/test_main.py`

**Interfaces:**
- Consumes: everything above.
- Produces: `run(username: str, root: Path, time_per_move: float, fetch=fetch_games, analyse=analyse_game) -> list[Path]`. Analysis is cached in `root/data/analysis/<id>.json` (skipped if present), games in `root/data/games/`, pages in `root/reports/`. The CLI is `python main.py [username=<username>] [--time 2.0]`, which prints progress as `Analysing 3/5: vs opp (rapid)…`.

- [ ] Step 1: Write a test with fake fetch/analyse: on the second run, `analyse` is not called for cached ids and the index is still rewritten.
- [ ] Step 2: Run it. Expected: FAIL. Implement. Run it again. Expected: PASS.
- [ ] Step 3: `analyse.bat` runs `python "%~dp0main.py" <username> %*` and then `start "" "%~dp0reports\index.html"`.
- [ ] Step 4: A real run on the user's games: all pages open and the 15-move checkmate loss shows the mating blunder. Run the full `pytest`. Commit `feat: one-click review`.
