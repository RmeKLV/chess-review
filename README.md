# Chess Review

**Free, deep review of your chess.com games, on your own computer.** Chess Review downloads your games, has Stockfish (the strongest chess engine there is) analyse every move, and shows you your blunders, mistakes and missed chances, with the best move and how each line would have played out.

No account, no subscription, and nothing is uploaded anywhere.

![Demo: the review page, the first start, and playing out how the opponent punishes a mistake](docs/demo.gif)

## Download for Windows

**[⬇ Download the latest version](../../releases/latest)** (`ChessReview-Setup-x.y.z.exe`, about 15 MB), run it, and follow the setup. No administrator rights are needed, and you can choose where it's installed.

> **"Windows protected your PC"?** Windows shows this for apps from small publishers who haven't bought a code-signing certificate. Click **More info → Run anyway**. Chess Review is open source: everything it does is in this repository.

Needs Windows 10 or 11 (64-bit). Mac and Linux users can use the [command-line version](#mac-linux-or-the-command-line).

## Using the app

1. **First start** takes about a minute: type your chess.com username, download the Stockfish engine (once, about 80 MB, from its official site), run a 12-second speed test (keep the window in front while it runs), and choose a precision level. Chess Review suggests one based on your rating and shows how long each level takes on *your* computer.
2. **Analyse new games** fetches your latest games from chess.com. When there's more than one, it asks how many to analyse, with a time estimate. A progress bar shows how far it is, and **Stop** keeps every game that's already finished.
3. **Click a game** to review it: step through the moves with ← →, jump between your mistakes with ↑ ↓, and use the buttons to play out the best line or see how your move gets punished.
4. **Games against bots**: chess.com doesn't share those automatically. Open the game on chess.com, click **Share → PGN → Copy**, then use **+ Add game** in Chess Review and paste it (or drop a `.pgn` file there).
5. **Settings** (⚙): change your username or precision level, redo the speed test, or open the folder with your data.

Uninstalling removes the program. It asks before deleting your games and analysis, so a reinstall can pick up where you left off.

## What you get

- **Every one of your moves graded** as blunder, mistake or inaccuracy, the way Lichess does it (by how much the move lowered your chances of winning).
- **The best move** drawn as a green arrow, with your move as a red arrow.
- **Explanations you can play through**: for each mistake, *Play the best line* shows what would have happened, and *What happens after your move* shows how your opponent could punish it. Each line comes with a summary worked out from the moves themselves, for example "You win a rook" or "This line ends in checkmate for you".
- **Plain-words labels** when they're certain: *Left your knight undefended*, *Missed a free bishop*, *Missed checkmate in 2*, *Walked into checkmate*.
- **Missed chances**: when your opponent blundered and you didn't take advantage of it.
- **A "who was winning" graph** for each game. Click any point to jump there.
- **Light and dark mode**, with a ☀/☾ switch.
- **Same precision on every computer**: Stockfish does the same amount of work per move on any PC. A slower PC just takes longer, and it tells you how long before you start.

**Precision levels** (depth = how many moves ahead Stockfish looks):

| Level | Work per move | Depth | Fast PC (about 12M positions/s) | Modest laptop (about 2M/s) |
|---|---|---|---|---|
| Standard | 10 million positions | ~23 | about 1 min per game | about 6 min per game |
| Deep | 40 million | ~27 | about 4 min | about 23 min |
| Maximum | 150 million | ~33 | about 14 min | about 1.5 hours |

Suggested: Standard below 1200 rating, Deep up to 2000, Maximum above. Stockfish uses all your CPU cores (it doesn't use the graphics card).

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

Chess Review is free and always will be. If it helps your chess, you can **[buy me a coffee on Ko-fi](https://ko-fi.com/rmeklv)**. Thank you! ♞

## Privacy

Chess Review only talks to the internet to download **your public games from chess.com** (the same data anyone can see on your profile) and, once, **Stockfish from its official GitHub releases**. Everything else stays on your computer: your games, the analysis and your settings live in the program's folder.

## For developers

```sh
python -m pip install -r requirements.txt       # command-line version
python -m pip install -r requirements-app.txt   # also the Windows app and its build tools
python app.py                                    # run the app from source
python app.py --dev                              # the app's pages in a normal browser, for debugging
build.bat                                        # build the installer (needs Inno Setup 6)
```

The code is in `chessreview/`: `fetch.py` (chess.com), `analyse.py` (Stockfish), `grading.py` and `labels.py` (move grading and labels), `lines.py` (explanation lines), `core.py` (the analysis steps shared by the app and the command line), `report.py` with `templates/` (the review pages), and `app/` (the Windows app's backend and pages).

## License

- Code: [GPL-3.0](LICENSE).
- Chess pieces: *Cardinal* by sadsnake1, from [Lichess](https://github.com/lichess-org/lila), under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). Non-commercial use only. See `chessreview/pieces/cardinal/LICENSE.txt`.
- Stockfish is GPL-3.0, and is downloaded from its official releases rather than included.
- The demo shows Morphy's 1858 "Opera Game" (public domain).

Not affiliated with chess.com.
