@echo off
rem Builds build\Output\ChessReview-Setup-<version>.exe  (needs: pip install -r requirements-app.txt, and Inno Setup 6)
setlocal
cd /d "%~dp0"
set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" (echo Inno Setup 6 not found. & exit /b 1)

for /f "delims=" %%v in ('python -c "import chessreview; print(chessreview.__version__)"') do set "VERSION=%%v"
echo Building Chess Review %VERSION%

if exist tests (python -m pytest -q || (echo Tests failed. & exit /b 1))
if not exist chessreview\puzzledata\puzzles.db (
  if not exist downloads\lichess_db_puzzle.csv.zst (echo Download lichess_db_puzzle.csv.zst from database.lichess.org into downloads\ first. & exit /b 1)
  python build\build_puzzles.py downloads\lichess_db_puzzle.csv.zst || exit /b 1
)
python build\make_icon.py || exit /b 1
python build\make_version_info.py || exit /b 1
python -m PyInstaller build\chessreview.spec --noconfirm --distpath build\dist --workpath build\work || exit /b 1
"%ISCC%" /Q /DVersion=%VERSION% build\installer.iss || exit /b 1
echo.
echo Done: build\Output\ChessReview-Setup-%VERSION%.exe
