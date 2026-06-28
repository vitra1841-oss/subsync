import uvicorn
import argparse
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from src.subtitle.api import app
import os
import sys

# Xác định đường dẫn dist dù chạy từ source hay từ exe
if getattr(sys, 'frozen', False):
    BASE_DIR = sys._MEIPASS
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DIST_DIR = os.path.join(BASE_DIR, "frontend", "dist")

# Serve static assets (js, css, images...)
app.mount("/assets", StaticFiles(directory=os.path.join(DIST_DIR, "assets")), name="assets")

# Mọi route không phải /api → trả index.html (React Router)
@app.get("/{full_path:path}")
async def serve_spa(full_path: str):
    index = os.path.join(DIST_DIR, "index.html")
    return FileResponse(index)

def main():
    parser = argparse.ArgumentParser(description="SubSync")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    uvicorn.run(app, host=args.host, port=args.port)

if __name__ == "__main__":
    main()