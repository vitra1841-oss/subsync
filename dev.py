import subprocess
import sys
import os
import signal

def main():
    backend = subprocess.Popen(
        [sys.executable, "main.py"],
        cwd=os.path.dirname(__file__),
    )
    frontend = subprocess.Popen(
        ["npm", "run", "dev"],
        cwd=os.path.join(os.path.dirname(__file__), "frontend"),
        shell=True,
    )
    try:
        backend.wait()
    except KeyboardInterrupt:
        backend.terminate()
        frontend.terminate()

if __name__ == "__main__":
    main()