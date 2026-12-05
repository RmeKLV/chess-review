"""Chess Review for Windows: opens the app window.

Run from source with `python app.py`; the installed app runs the same code (packaged with PyInstaller).
"""
from __future__ import annotations

import json
import sys
import secrets
import time
from pathlib import Path

import webview

from chessreview import engines
from chessreview.app import server
from chessreview.app.api import Api
from chessreview.paths import app_root

UI_DIR = Path(__file__).resolve().parent / "chessreview" / "app" / "ui"


def dev(root: Path) -> None:
    """Developer mode: no window; serve the UI to a normal browser (http://127.0.0.1:<port>/ui/index.html?dev&key=...)."""
    events: list = []
    api = Api(root, lambda name, data: events.append([name, data]))
    key = secrets.token_urlsafe(24)  # only this printed address can use the backend
    url, stop_server = server.start(root, UI_DIR, port=0, dev_api=api, dev_events=events, dev_key=key)
    address = f"{url}/ui/index.html?dev&key={key}"
    # The installed app has no console to print to, so the address is also saved in a file.
    address_file = Path(root) / "data" / "dev-address.txt"
    address_file.parent.mkdir(parents=True, exist_ok=True)
    address_file.write_text(address + "\n", encoding="utf-8")
    try:
        print(f"Developer mode: open {address}   (Ctrl+C to stop)", flush=True)
    except (OSError, AttributeError, ValueError):  # no console (windowed app): the file has it
        pass
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        api.stop()
        engines.close_all()
        stop_server()
        address_file.unlink(missing_ok=True)


def main() -> None:
    root = app_root()
    if "--root" in sys.argv:  # for testing: use another app folder
        root = Path(sys.argv[sys.argv.index("--root") + 1])
    if "--dev" in sys.argv:
        return dev(Path(sys.argv[sys.argv.index("--dev") + 1]) if len(sys.argv) > sys.argv.index("--dev") + 1 else root)
    holder: dict = {}

    def notify(name: str, data: dict) -> None:
        window = holder.get("window")
        if window is None:
            return
        try:
            window.evaluate_js(f"window.onAppEvent({json.dumps(name)}, {json.dumps(data)})")
        except Exception:
            pass  # the window is closing

    api = Api(root, notify)
    ui_dir = UI_DIR if UI_DIR.is_dir() else Path(__file__).resolve().parent / "ui"
    url, stop_server = server.start(root, ui_dir)
    window = webview.create_window("Chess Review", url + "/ui/index.html", js_api=api,
                                   width=1200, height=840, min_size=(900, 640), background_color="#f6f5f2")
    holder["window"] = window

    def on_closing():
        holder.pop("window", None)
        api.stop()  # also shuts down any running Stockfish right away
        api.wait(10)

    window.events.closing += on_closing
    try:
        webview.start(private_mode=False, storage_path=str(root / "data" / "webview"))
    finally:
        engines.close_all()
        stop_server()


if __name__ == "__main__":
    main()
