import os
import sys
import io

os.environ["PYTHONIOENCODING"] = "utf-8"
os.environ["HF_HOME"] = os.path.join(os.path.expanduser("~"), ".subsync", "models")

if getattr(sys, 'frozen', False):
    log_path = os.path.join(os.path.expanduser("~"), ".subsync", "subsync.log")
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    log_file = open(log_path, "a", encoding="utf-8", errors="replace")
    sys.stdout = log_file
    sys.stderr = log_file
else:
    if hasattr(sys.stdout, 'buffer'):
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    if hasattr(sys.stderr, 'buffer'):
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

import threading
import time
import webview
import uvicorn
from src.subtitle.api import app as fastapi_app

HOST = "127.0.0.1"
PORT = 8000

SPLASH_HTML = """
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body {
    background: #111111;
    display: flex;
    align-items: center;
    justify-content: center;
    height: 100vh;
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  }
  h1 {
    color: #ffffff;
    font-size: 2.5rem;
    font-weight: 700;
    letter-spacing: 0.05em;
    animation: pulse 1.6s ease-in-out infinite;
  }
  @keyframes pulse {
    0%, 100% { opacity: 1; }
    50%       { opacity: 0.3; }
  }
</style>
</head>
<body>
  <h1>SubSync</h1>
</body>
</html>
"""


def start_server():
    uvicorn.run(fastapi_app, host=HOST, port=PORT, log_level="warning")


def main():
    t = threading.Thread(target=start_server, daemon=True)
    t.start()

    window = webview.create_window(
        "SubSync",
        html=SPLASH_HTML,
        width=1280,
        height=800,
        resizable=True,
    )

    def _wait_then_load():
        time.sleep(1.5)
        window.load_url(f"http://{HOST}:{PORT}")

    threading.Thread(target=_wait_then_load, daemon=True).start()
    webview.start()

if __name__ == "__main__":
    main()