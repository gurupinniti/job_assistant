"""Hirelark desktop window: starts the local server, then shows it in a native window."""
import os
import secrets
import socket
import sys
import threading
import time
import traceback
from pathlib import Path

os.environ.setdefault("HIRELARK_TOKEN", secrets.token_urlsafe(32))
sys.path.insert(0, str(Path(__file__).resolve().parent))


def _name_the_app():
    """Show 'Hirelark' and its icon instead of Python in the menu bar and Dock."""
    try:
        from AppKit import NSApplication, NSImage
        from Foundation import NSBundle
        info = NSBundle.mainBundle().localizedInfoDictionary() or NSBundle.mainBundle().infoDictionary()
        info["CFBundleName"] = "Hirelark"
        icon = Path(__file__).resolve().parent / "assets" / "icon.png"
        if icon.exists():
            NSApplication.sharedApplication().setApplicationIconImage_(NSImage.alloc().initWithContentsOfFile_(str(icon)))
    except Exception:
        pass


def _single_instance(data_dir):
    import fcntl
    handle = open(data_dir / "app.lock", "w")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return handle
    except OSError:
        return None


def start_server():
    import uvicorn
    from job_apply_api import app
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))
    server.install_signal_handlers = lambda: None
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    deadline = time.time() + 30
    while not server.started and thread.is_alive() and time.time() < deadline:
        time.sleep(0.05)
    if not server.started:
        raise RuntimeError("The Hirelark server did not start.")
    return server, thread, f"http://127.0.0.1:{port}/launch?token={os.environ['HIRELARK_TOKEN']}"


def main():
    from paths import DATA_DIR
    lock = _single_instance(DATA_DIR)
    if not lock:
        print("Hirelark is already open.")
        return
    server, thread, url = start_server()
    try:
        import webview
        _name_the_app()
        webview.settings["ALLOW_DOWNLOADS"] = True
        webview.create_window("Hirelark", url, width=1180, height=860, min_size=(860, 600), text_select=True)
        webview.start()
    finally:
        server.should_exit = True
        thread.join(timeout=12)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        if sys.platform == "darwin":
            import subprocess
            subprocess.run(["/usr/bin/osascript", "-e", 'display alert "Hirelark could not open" message '
                            '"Details are in Library/Application Support/Hirelark/hirelark.log"'], capture_output=True)
        sys.exit(1)
