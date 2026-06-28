import subprocess
import sys
import os
import urllib.request
import zipfile
import shutil

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BIN_DIR = os.path.join(BASE_DIR, "bin")
FFMPEG_EXE = os.path.join(BIN_DIR, "ffmpeg.exe")

FFMPEG_URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"


def download_ffmpeg():
    print("ffmpeg not found. Downloading...")
    os.makedirs(BIN_DIR, exist_ok=True)

    zip_path = os.path.join(BIN_DIR, "ffmpeg.zip")

    def reporthook(count, block_size, total_size):
        if total_size > 0:
            pct = min(count * block_size / total_size * 100, 100)
            print(f"\r  Downloading... {pct:.1f}%", end="", flush=True)

    urllib.request.urlretrieve(FFMPEG_URL, zip_path, reporthook)
    print()

    print("  Extracting...")
    with zipfile.ZipFile(zip_path, "r") as z:
        for member in z.namelist():
            if member.endswith("ffmpeg.exe") and "/bin/" in member:
                z.extract(member, BIN_DIR)
                extracted = os.path.join(BIN_DIR, member)
                shutil.move(extracted, FFMPEG_EXE)
                break

    # Cleanup zip and extracted folder
    os.remove(zip_path)
    for item in os.listdir(BIN_DIR):
        item_path = os.path.join(BIN_DIR, item)
        if os.path.isdir(item_path):
            shutil.rmtree(item_path)

    print(f"  ffmpeg ready at {FFMPEG_EXE}")


def main():
    if os.name == "nt" and not os.path.exists(FFMPEG_EXE):
        download_ffmpeg()
    elif os.name != "nt":
        # Mac/Linux: dùng ffmpeg từ PATH
        if not shutil.which("ffmpeg"):
            print("ffmpeg not found. Please install it:")
            print("  Mac:   brew install ffmpeg")
            print("  Linux: sudo apt install ffmpeg")
            sys.exit(1)

    backend = subprocess.Popen(
        [sys.executable, "main.py"],
        cwd=BASE_DIR,
    )
    frontend = subprocess.Popen(
        ["npm", "run", "dev"],
        cwd=os.path.join(BASE_DIR, "frontend"),
        shell=True,
    )
    try:
        backend.wait()
    except KeyboardInterrupt:
        backend.terminate()
        frontend.terminate()


if __name__ == "__main__":
    main()
