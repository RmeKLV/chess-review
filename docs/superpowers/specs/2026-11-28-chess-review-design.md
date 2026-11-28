# Chess.com game review: design (approved 2026-11-28)

## Intent
A free, local replacement for chess.com's paid Game Review. The user (a beginner on chess.com) wants to see the mistakes in their games, with the games analysed as well as possible, so they learn efficiently.

## Goals
- One click (`analyse.bat`): fetch new chess.com games, analyse them, open the report in the browser.
- Deep Stockfish analysis of every move. Already-analysed games are skipped.
- Grade moves as inaccuracy, mistake or blunder by win-probability drop (Lichess method).
- For each flagged move: the move played, the best move (an arrow on the board), and the engine's line.
- Plain-words labels, only where they are provably correct: hung piece, missed free piece, missed mate, walked into mate.
- Flag missed chances: the opponent blundered and the user didn't punish it.
- Report pages: an index of games; per game, a board you can step through (arrow keys), an eval graph (click to jump), and a mistake list (click to jump).

## Non-goals (for now)
Puzzle trainer, cross-game weakness summary, Maia or Lc0, AI-written explanations.

## Anti-goals
Wrong explanations. A label that might be wrong is left out.

## Constraints
- Windows 11, Python 3.11 installed. Everything lives in this folder.
- Stockfish: the official Windows build only (github.com/official-stockfish).
- chess.com public API, with a generic User-Agent.

## Approaches considered
1. Local web app with a server and saved progress. This was needed for puzzles; with puzzles dropped, it's overkill.
2. **Chosen:** a Python script that generates static HTML report pages, with no server and simple to run.
3. Lichess for reviews, building only puzzles. Rejected: no plain-words labels, and games end up in two places.

## Decided how
Python + `python-chess` + Stockfish; static HTML with an interactive board.

## Left to the builder
Exact depth or time per move (target 2–4 min per game), the board library, the page styling, and the label detection details.
