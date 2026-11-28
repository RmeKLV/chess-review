# Chess Review

**Free, local game review for your chess.com games.** It downloads your games, has Stockfish analyse every move on your own computer, and shows you your blunders, mistakes and missed chances, with the best move and how each line would have played out.

No account or subscription needed, and nothing is uploaded anywhere.

![Demo: jumping to a mistake, switching to dark mode, and playing out how the opponent punishes it](docs/demo.gif)

## What you get

- **Every one of your moves graded** as blunder, mistake or inaccuracy, the way Lichess does it (by how much the move lowered your chances of winning).
- **The best move** drawn as a green arrow, with your move as a red arrow.
- **Explanations you can play through**: for each mistake, *Play the best line* shows what would have happened, and *What happens after your move* shows how your opponent could punish it. Each line comes with a summary worked out from the moves themselves, for example "You win a rook" or "This line ends in checkmate for you".
- **Plain-words labels** when they're certain: *Left your knight undefended*, *Missed a free bishop*, *Missed checkmate in 2*, *Walked into checkmate*.
- **Missed chances**: when your opponent blundered and you didn't take advantage of it.
- **A "who was winning" graph** for each game. Click any point to jump there.
- **Light and dark mode**: follows your system setting, or use the ☀/☾ button (top right).
- **Same precision on every computer**: you choose a precision level once (Standard, Deep or Maximum), and Stockfish does the same amount of work per move on any PC. A slower PC just takes longer, and it tells you how long before you start.

## Install and run

You need **Python 3.9 or newer** ([python.org/downloads](https://www.python.org/downloads/); on Windows, tick *Add python.exe to PATH* during setup).

1. Download this project: click **Code → Download ZIP** above, and unzip it. Or use `git clone`.
2. Start it:
   - **Windows:** double-click `analyse.bat`.
   - **Mac / Linux:** open a terminal in the folder and run `./analyse.sh`.
3. Type your chess.com username when asked. A one-time speed test (about 12 seconds) follows; it tells you before it starts, and you should keep the window in front while it runs, because Windows slows down background programs. Then you choose how precise the analysis should be. It suggests a level based on your rating and shows how long each takes on your computer. All of this is remembered.

The first run installs what's needed by itself: the `python-chess` library, plus the official [Stockfish](https://stockfishchess.org) engine for your computer, downloaded from its GitHub releases. Then it analyses your games and opens the report in your browser.

Later runs only analyse new games, so just run `analyse.bat` / `./analyse.sh` again after you've played.

**How many games?** When more than one game hasn't been analysed yet, it first asks how many of your latest games to analyse, with a time estimate for your computer and level. Press Enter for 5. Older games you skipped aren't offered again; use `--last N` whenever you want to go further back.

### Games against bots (and other sites)

chess.com doesn't share games against its bots with other programs, so add those yourself with **`add-game.bat`** (Mac/Linux: `./add-game.sh`):

- **Paste:** on chess.com, open the game, click **Share**, choose **PGN**, and click **Copy**. Double-click `add-game.bat`, paste (right-click or Ctrl+V), and press Enter.
- **Or drag** a downloaded `.pgn` file onto `add-game.bat`.

The game is saved and analysed straight away, and it stays in your game list from then on. Games from other sites work the same way. A file can hold many games, and your username must be White or Black in it.

### Options

| Command | What it does |
|---|---|
| `analyse.bat otheruser` | Review another chess.com player's games (this becomes the remembered name) |
| `analyse.bat --last 50` | Analyse your latest 50 games (without asking; can go further back than before) |
| `analyse.bat --level deep` | Change the precision level: `standard`, `deep` or `maximum`. Games analysed at a lower level are redone when you choose a higher one |
| `analyse.bat --benchmark` | Test your computer's speed again and choose the level again |
| `analyse.bat --no-open` | Don't open the browser at the end |

On Mac/Linux, use `./analyse.sh` with the same options.

**Precision levels** (depth = how many moves ahead Stockfish looks):

| Level | Work per move | Depth | Fast PC (about 12M positions/s) | Modest laptop (about 2M/s) |
|---|---|---|---|---|
| Standard | 10 million positions | ~23 | about 1 min per game | about 6 min per game |
| Deep | 40 million | ~27 | about 4 min | about 23 min |
| Maximum | 150 million | ~33 | about 14 min | about 1.5 hours |

Suggested: Standard below 1200 rating, Deep up to 2000, Maximum above. Stockfish uses all your CPU cores (it doesn't use the graphics card).

## Where things are

- `reports/index.html`: the list of your games. Open it any time.
- `data/`: your downloaded games and the saved analysis.
- `engine/`: Stockfish.
- `data/imported/`: games you added with `add-game.bat`.
- `config.json`: your username, your computer's speed and your precision level.

## For developers

```sh
python -m pip install -r requirements.txt
python install.py        # download Stockfish
python -m pytest         # run the tests
```

The code is in `chessreview/`: `fetch.py` (chess.com API), `analyse.py` (Stockfish), `grading.py` and `labels.py` (move grading and labels), `lines.py` (explanation lines), and `report.py` with `templates/` (the HTML pages).

## License

- Code: [GPL-3.0](LICENSE).
- Chess pieces: *Cardinal* by sadsnake1, from [Lichess](https://github.com/lichess-org/lila), under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). Non-commercial use only. See `chessreview/pieces/cardinal/LICENSE.txt`.
- Stockfish is GPL-3.0, and is downloaded from its official releases rather than included here.
- The demo shows Morphy's 1858 "Opera Game" (public domain).

Not affiliated with chess.com.
