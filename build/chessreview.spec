# PyInstaller recipe for Chess Review (one-folder, windowed). Build with build.bat.
from pathlib import Path

ROOT = Path(SPECPATH).parent  # noqa: F821 (provided by PyInstaller)

a = Analysis(
    [str(ROOT / "app.py")],
    pathex=[str(ROOT)],
    datas=[
        (str(ROOT / "chessreview" / "templates"), "chessreview/templates"),
        (str(ROOT / "chessreview" / "pieces"), "chessreview/pieces"),
        (str(ROOT / "chessreview" / "puzzledata"), "chessreview/puzzledata"),
        (str(ROOT / "chessreview" / "app" / "ui"), "chessreview/app/ui"),
    ],
    hiddenimports=["install"],
    excludes=["tkinter", "pytest", "PIL", "numpy"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ChessReview",
    icon=str(ROOT / "build" / "icon.ico"),
    console=False,
    upx=False,
    version=str(ROOT / "build" / "version_info.txt"),
)
coll = COLLECT(exe, a.binaries, a.datas, name="ChessReview", upx=False)
