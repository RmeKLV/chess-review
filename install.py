"""One-time setup: install the Python library and download the official Stockfish engine.

Run it with `python install.py`. `analyse.bat` / `analyse.sh` run it for you when something is missing.
"""
from __future__ import annotations

import io
import json
import platform
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from chessreview.paths import app_root

ROOT = Path(__file__).resolve().parent
RELEASES = "https://api.github.com/repos/official-stockfish/Stockfish/releases/latest"
UA = {"User-Agent": "chess-review-tool"}

OS_KEYS = {"Windows": ("windows",), "Linux": ("linux", "ubuntu"), "Darwin": ("macos",)}
ARCH_KEYS = {
    "amd64": ("x86-64",), "x86_64": ("x86-64",),
    "arm64": ("arm64", "m1", "apple-silicon"), "aarch64": ("arm64",),
}
RISKY = ("avx512", "vnni", "bmi2", "avxvnni")  # builds that crash on many older CPUs


class DownloadError(Exception):
    """The engine could not be downloaded; the message says why in plain words."""


def engine_path(root: Path | None = None) -> Path:
    return Path(root or app_root()) / "engine" / ("stockfish.exe" if platform.system() == "Windows" else "stockfish")


def pick_asset(names: list[str], system: str, machine: str) -> str | None:
    """Choose the Stockfish download for this computer from a release's file names."""
    os_keys = OS_KEYS.get(system, ())
    arch_keys = ARCH_KEYS.get(machine.lower(), ())
    candidates = [n for n in names if any(f"-{k}-" in n or f"-{k}." in n for k in os_keys)]
    if system != "Darwin" or not any("universal" in n for n in candidates):
        candidates = [n for n in candidates if any(k in n for k in arch_keys)]
    candidates = [n for n in candidates if not any(r in n for r in RISKY)]
    if not candidates:
        return None

    def rank(n: str) -> tuple:
        return (0 if "universal" in n else 1 if "avx2" in n else 2, len(n))

    return sorted(candidates, key=rank)[0]


def _ensure_python_packages() -> None:
    try:
        import chess  # noqa: F401
        return
    except ImportError:
        pass
    print("Installing the python-chess library...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "--quiet", "-r", str(ROOT / "requirements.txt")])


def download_engine(root: Path | None = None, progress=None) -> Path:
    """Download the official Stockfish for this computer into <root>/engine.

    progress(bytes_done, bytes_total) is called while downloading. Raises DownloadError.
    """
    target = engine_path(root)
    try:
        with urlopen(Request(RELEASES, headers=UA), timeout=30) as r:
            release = json.load(r)
        assets = {a["name"]: a["browser_download_url"] for a in release["assets"]}
        name = pick_asset(list(assets), platform.system(), platform.machine())
        if not name:
            raise DownloadError(f"No Stockfish download found for {platform.system()} {platform.machine()}. "
                                f"Get it from https://stockfishchess.org/download/ and put it at {target}.")
        with urlopen(Request(assets[name], headers=UA), timeout=300) as r:
            total = int(r.headers.get("Content-Length") or 0)
            buf = io.BytesIO()
            while True:
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                buf.write(chunk)
                if progress:
                    progress(buf.tell(), total or buf.tell())
        data = buf.getvalue()
    except DownloadError:
        raise
    except (URLError, HTTPError, HTTPException, TimeoutError, OSError, ValueError, KeyError) as e:
        raise DownloadError("Couldn't download Stockfish. Check your internet connection and try again. "
                            f"({e})") from e
    with tempfile.TemporaryDirectory() as tmp:
        try:
            if name.endswith(".zip"):
                zipfile.ZipFile(io.BytesIO(data)).extractall(tmp)
            else:
                with tarfile.open(fileobj=io.BytesIO(data)) as t:
                    try:
                        t.extractall(tmp, filter="data")
                    except TypeError:  # Python without extraction filters
                        t.extractall(tmp)
        except (zipfile.BadZipFile, tarfile.TarError) as e:
            raise DownloadError(f"The Stockfish download was damaged. Please try again. ({e})") from e
        exes = [p for p in Path(tmp).rglob("stockfish*") if p.is_file() and p.suffix in ("", ".exe")]
        if not exes:
            raise DownloadError("The Stockfish download did not contain the engine. Please report this.")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(max(exes, key=lambda p: p.stat().st_size), target)
    target.chmod(target.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return target


def _download_engine() -> None:
    print("Downloading the official Stockfish engine...")
    try:
        path = download_engine(progress=lambda d, t: print(f"\r  {d / 1e6:5.1f} / {t / 1e6:.1f} MB", end="", flush=True))
    except DownloadError as e:
        sys.exit(f"\n{e}")
    print(f"\nStockfish installed at {path}")


def main() -> None:
    only_if_needed = "--if-needed" in sys.argv
    if sys.version_info < (3, 9):
        sys.exit("Python 3.9 or newer is needed. Get it from https://www.python.org/downloads/")
    _ensure_python_packages()
    if engine_path().exists() and only_if_needed:
        return
    if engine_path().exists():
        print(f"Stockfish is already installed at {engine_path()}. Delete it to download again.")
    else:
        _download_engine()
    if not only_if_needed:
        print("Setup complete. Now run analyse.bat (Windows) or ./analyse.sh (Mac/Linux).")


if __name__ == "__main__":
    main()
