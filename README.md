# Chess Review

Free Windows app that reviews your chess.com games on your own computer. Chess Review downloads your games, analyses every move with Stockfish, and shows your blunders, mistakes and missed chances, with the best move and how each line plays out. Then it trains you with puzzles, including ones made from your own mistakes.

No account needed, and nothing is uploaded.

![Demo: the game list, a review with the best line and how the opponent punishes a mistake, then a Lichess puzzle and a puzzle from your own game](docs/demo.gif)

## Download for Windows

**[Download the latest release](../../releases/latest)** (`ChessReview-Setup-x.y.z.exe`) and run it.

> Windows may show "Windows protected your PC" because the installer isn't code-signed. Click **More info → Run anyway**.

Needs Windows 10 or 11 (64-bit). Mac and Linux users can use the [command-line version](#mac-linux-or-the-command-line).

## Using the app

1. **First start:** enter your chess.com username, download Stockfish (about 80 MB, once), run a 12-second speed test (keep the window in front), and pick a precision level. The suggested level depends on your rating.
2. **Analyse new games** fetches your latest games from chess.com and asks how many to analyse. **Stop** keeps the games that are already finished.
3. **Click a game** to review it: ← → steps through the moves, ↑ ↓ jumps between your mistakes.
4. **Games against bots** aren't available from chess.com's API. On chess.com use **Share → PGN → Copy**, then **+ Add game** in Chess Review (or drop a `.pgn` file).
5. **Puzzles** (tab at the top): find the best move. Drag or click a piece; **Hint** and **Show solution** help, **Enter** gives the next puzzle. Puzzles from your own games say where they came from and link back to the game.
6. **Settings** (⚙): username, precision level, speed test, puzzle set and puzzle rating, re-analysing games reviewed by an older version, deleting old reviews automatically (each row also has a delete button; starred games in the Favourites tab are never deleted automatically), data folder.

When a new version is out, the app shows a small notice with a download link.

The uninstaller asks whether to delete your games and analysis too.

## Features

- **Move grading**: blunder, mistake or inaccuracy, by how much a move lowered your winning chances (the Lichess method).
- **The best move** drawn as a green arrow, with your move as a red arrow.
- **Playable lines**: for each mistake, step through the best line and the line that punishes your move, each with a short summary ("You win a rook", "This line ends in checkmate for you") and the engine's verdict on it compared with your move, so a quiet best move shows what it is worth.
- **Labels** when they're certain: *Left your knight undefended*, *Missed a free bishop*, *Missed checkmate in 2*, *Walked into checkmate*.
- **Missed chances**: your opponent blundered and you didn't punish it.
- **Evaluation graph**; click to jump to a move.
- **Puzzles**: endless puzzles near your level, getting harder as you solve them. Your puzzle rating starts from your chess.com rating. Some puzzles come from your own reviewed mistakes ("find a better move"), and the rest lean towards the themes you get wrong most. About 200,000 Lichess puzzles are built in; in Settings you can download all of them (about 6 million, 310 MB).
- **Light and dark mode.**
- **Same precision on every PC**: a fixed amount of engine work per move; slower PCs take longer.
- **Two passes**: a quick look at every move, then a full-strength search wherever something may have gone wrong. Same results as searching every move fully, in about 70% of the time.

**Precision levels** (depth = how many moves ahead Stockfish looks):

| Level | Work per move | Depth | Fast PC (about 12M positions/s) | Modest laptop (about 2M/s) |
|---|---|---|---|---|
| Standard | 10 million positions | ~23 | under a minute per game | about 4 min per game |
| Deep | 40 million | ~27 | about 3 min | about 16 min |
| Maximum | 150 million | ~33 | about 10 min | about 1 hour |

Suggested: Standard below 1200 rating, Deep up to 2000, Maximum above. Stockfish runs on the CPU (all cores).

## Mac, Linux, or the command line

You need **Python 3.9 or newer** ([python.org/downloads](https://www.python.org/downloads/)). Download this repository (**Code → Download ZIP**, or `git clone`), then:

- **Windows:** double-click `analyse.bat`. **Mac / Linux:** run `./analyse.sh` in a terminal in the folder.

The first run installs the `python-chess` library and the official Stockfish for your computer, asks for your username, runs the speed test and asks for a precision level. It then analyses your games and opens the report (`reports/index.html`) in your browser. Run it again after you've played; only new games are analysed.

Games against bots: run `add-game.bat` (Mac/Linux: `./add-game.sh`) and paste the PGN, or drag a `.pgn` file onto it.

| Command | What it does |
|---|---|
| `analyse.bat otheruser` | Review another chess.com player's games (this becomes the remembered name) |
| `analyse.bat --last 50` | Analyse your latest 50 games without asking (can go further back than before) |
| `analyse.bat --level deep` | Change the precision level: `standard`, `deep` or `maximum` |
| `analyse.bat --benchmark` | Redo the speed test and choose the level again |
| `analyse.bat --no-open` | Don't open the browser at the end |

## Support

Chess Review is free. If you'd like to support it: **[Ko-fi](https://ko-fi.com/rmeklv)**.

## Privacy

Chess Review only connects to the internet to download your public games from chess.com and, once, Stockfish from its official GitHub releases. Your games, analysis and settings stay in the program's folder.

## For developers

```sh
python -m pip install -r requirements.txt       # command-line version
python -m pip install -r requirements-app.txt   # also the Windows app and its build tools
python app.py                                    # run the app from source
python app.py --dev                              # the app's pages in a normal browser, for debugging
build.bat                                        # build the installer (needs Inno Setup 6)
```

The installer includes a puzzle set built from the Lichess puzzle database. Before the first build, download `lichess_db_puzzle.csv.zst` from [database.lichess.org](https://database.lichess.org/#puzzles) into `downloads/`; `build.bat` then runs `build/build_puzzles.py` once.

The code is in `chessreview/`: `fetch.py` (chess.com), `analyse.py` (Stockfish), `grading.py` and `labels.py` (move grading and labels), `lines.py` (explanation lines), `core.py` (the analysis steps shared by the app and the command line), `report.py` with `templates/` (the review pages), `puzzledb.py` and `puzzles.py` (puzzles), and `app/` (the Windows app's backend and pages).

## License

- Code: [GPL-3.0](LICENSE).
- Chess pieces: *Cardinal* by sadsnake1, from [Lichess](https://github.com/lichess-org/lila), under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). Non-commercial use only. See `chessreview/pieces/cardinal/LICENSE.txt`.
- Puzzles: the [Lichess puzzle database](https://database.lichess.org/#puzzles), CC0 (public domain).
- Stockfish is GPL-3.0, and is downloaded from its official releases rather than included.
- The demo shows Morphy's 1858 "Opera Game" (public domain).

Not affiliated with chess.com.
