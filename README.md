# SubSync

AI-powered subtitle generator built with [faster-whisper](https://github.com/SYSTRAN/faster-whisper).

Upload a video or audio file → get subtitles in seconds.

<video src="assets/demo/demo.mp4" autoplay loop muted playsinline width="800"></video>

## Screenshots

| Dark | Light |
|------|-------|
| ![Dark theme](assets/demo/Dark-theme.png) | ![Light theme](assets/demo/Light-theme.png) |

## Features

- 🎙️ AI transcription via faster-whisper (small / medium / large-v3)
- 🎨 Multiple style presets with word-highlight animation
- 📝 Optional script input for higher accuracy alignment
- 📦 3 export formats:
  - **MOV** — transparent background video with animated word-by-word captions
  - **SRT** — standard subtitle file
  - **ASS** — advanced subtitle with karaoke tags
- 🖥️ Works as a desktop app (Windows .exe) or local web app

## Download

Go to [Releases](../../releases) and download the latest `SubSync.zip`.

Extract and run `SubSync.exe` — no Python or ffmpeg required.

> ⚠️ First run will automatically download the AI model (~500MB–3GB depending on model size). Internet connection required.

## Run from source

```bash
git clone https://github.com/vitra1841-oss/subsync
cd subsync
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
cd frontend && npm install && cd ..
python dev.py
```

Open `http://localhost:5173` in your browser.

## Tech stack

- Backend: FastAPI + faster-whisper
- Frontend: React + Vite + Tailwind CSS
- Desktop: PyInstaller + pywebview

## License

MIT — free for any use.