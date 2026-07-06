import os
import json
import uuid
import tempfile
import subprocess
import asyncio
import threading
from fastapi import FastAPI, UploadFile, File, Form, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from typing import Optional

from .transcribe import transcribe
from .align import flatten_script, align_script_to_whisper
from .export import build_captions, to_srt, to_ass
from .renderer import render_webm, _ffmpeg_bin
from .presets import PRESETS, FONT_LIBRARY, get_font_path


app = FastAPI(title="SubSync API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def extract_audio(video_path: str) -> str:
    wav = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    wav.close()
    kwargs = {}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    subprocess.run(
        [_ffmpeg_bin(), "-i", video_path, "-vn",
         "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1",
         "-y", wav.name],
        check=True, capture_output=True,
        **kwargs,
    )
    return wav.name


AUDIO_EXTS = {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".wma"}
VIDEO_EXTS = {".mp4", ".mkv", ".avi", ".mov", ".webm", ".m4v", ".flv", ".ts"}


# ── Task store for progress streaming ──────────────────────────────────────

class CancelledError(Exception):
    pass


task_store: dict[str, dict] = {}
_task_lock = threading.Lock()


def _update_task(task_id: str, **kwargs):
    with _task_lock:
        if task_id in task_store:
            task_store[task_id].update(kwargs)
        else:
            task_store[task_id] = kwargs


def _get_task(task_id: str):
    with _task_lock:
        return task_store.get(task_id)


# ── Background pipeline ─────────────────────────────────────────────────────

def _run_pipeline(task_id: str, params: dict):
    cancel = _get_task(task_id)["cancel_event"]

    def progress(msg: str, pct: float):
        if cancel.is_set():
            raise CancelledError()
        _update_task(task_id, progress_msg=msg, progress_pct=pct)

    try:
        progress("Đang xử lý audio/video...", 0.01)
        ext = os.path.splitext(params["audio_path"])[1].lower()
        if ext in VIDEO_EXTS:
            audio_path = extract_audio(params["audio_path"])
        else:
            audio_path = params["audio_path"]

        # ── Pre-flight: check what needs downloading before showing any message ──
        MODEL_REPOS = {
            "small": "Systran/faster-whisper-small",
            "large-v3-turbo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo",
        }
        model_size = params["model_size"]
        model_repo = MODEL_REPOS.get(model_size, f"Systran/faster-whisper-{model_size}")
        cache_dir = os.path.join(os.path.expanduser("~"), ".subsync", "models", "hub")

        need_model = False
        need_cuda = False

        # HF_HOME đã được set trong app_window.py → dùng default cache
        # Chỉ cần check file tồn tại thay vì dùng try_to_load_from_cache
        import glob
        model_slug = model_repo.replace("/", "--")
        hub_dir = os.path.join(os.path.expanduser("~"), ".subsync", "models", "hub")
        pattern = os.path.join(hub_dir, f"models--{model_slug}", "snapshots", "*", "config.json")
        matches = glob.glob(pattern)
        need_model = len(matches) == 0

        try:
            import ctranslate2 as ct2
            if ct2.get_cuda_device_count() > 0:
                from .transcribe import _cuda_dlls_installed
                need_cuda = not _cuda_dlls_installed()
        except Exception:
            pass

        # ── Download what's needed ───────────────────────────────────────────────
        current_pct = 0.02

        if need_cuda:
            from .transcribe import _install_cuda_libs, _setup_cuda_dll_paths
            def cuda_cb(msg, pct):
                progress(msg, current_pct + pct * 0.10)
            _install_cuda_libs(progress_callback=cuda_cb)
            _setup_cuda_dll_paths()
            current_pct = 0.12

        if need_model:
            progress(f"Đang tải model {model_size} lần đầu (có thể mất vài phút)...", current_pct)
            try:
                from huggingface_hub import snapshot_download
                snapshot_download(repo_id=model_repo, cache_dir=cache_dir)
            except Exception:
                pass
            current_pct += 0.05

        # ── Whisper ──────────────────────────────────────────────────────────────
        def whisper_cb(msg, pct):
            progress(msg, current_pct + pct * (0.55 - current_pct))

        progress("Đang chạy Whisper...", current_pct)
        wh_words, total_duration = transcribe(
            audio_path, model_size=params["model_size"], language="vi",
            progress_callback=whisper_cb,
        )

        has_script = bool(params["script_text"].strip())

        if has_script:
            script_lines = [l.strip() for l in params["script_text"].strip().splitlines() if l.strip()]
            progress("Đang align script...", 0.56)
            script_tokens = flatten_script(script_lines)
            words = align_script_to_whisper(script_tokens, wh_words, total_duration)
        else:
            words = [{"word": w["text"], "start": w["start"], "end": w["end"], "line_idx": 0} for w in wh_words]

        progress("Đang build captions...", 0.63)
        captions = build_captions(words)

        fmt = params["output_format"].strip().upper()

        if fmt == "MOV":
            resolved_font = get_font_path(params["font_display_name"], params["uploaded_font_path"])
            tmp = tempfile.NamedTemporaryFile(suffix=".mov", delete=False)
            tmp.close()

            def render_cb(msg, pct):
                progress(msg, 0.68 + pct * 0.30)

            progress("Đang render video...", 0.68)
            render_webm(
                words,
                output_path     = tmp.name,
                font_path       = resolved_font,
                font_size       = params["font_size"],
                primary_color   = params["primary_color"],
                outline_color   = params["outline_color"],
                highlight_color = params["highlight_color"],
                outline_width   = params["outline_width"],
                bg_enabled      = params["bg_enabled"].lower() == "true",
                bg_color        = params["bg_color"],
                bg_opacity      = params["bg_opacity"],
                bg_radius       = params["bg_radius"],
                display_mode    = params["display_mode"],
                progress_callback=render_cb,
            )
            _update_task(task_id,
                result_path=tmp.name,
                media_type="video/quicktime",
                filename=f"{params['output_base']}_captions.mov")

        elif fmt == "SRT":
            progress("Đang xuất SRT...", 0.68)
            text = to_srt(captions)
            tmp = tempfile.NamedTemporaryFile(suffix=".srt", delete=False, mode="w", encoding="utf-8")
            tmp.write(text)
            tmp.close()
            _update_task(task_id,
                result_path=tmp.name,
                media_type="text/plain",
                filename=f"{params['output_base']}_captions.srt")

        elif fmt == "ASS":
            progress("Đang xuất ASS...", 0.68)
            text = to_ass(words)
            tmp = tempfile.NamedTemporaryFile(suffix=".ass", delete=False, mode="w", encoding="utf-8")
            tmp.write(text)
            tmp.close()
            _update_task(task_id,
                result_path=tmp.name,
                media_type="text/plain",
                filename=f"{params['output_base']}_captions.ass")

        progress("Hoàn thành!", 1.0)
        _update_task(task_id, status="done")

    except CancelledError:
        _update_task(task_id, status="cancelled", progress_msg="Đã hủy")
    except MemoryError:
        _update_task(task_id, status="error", error="TRANS_OUT_OF_MEMORY", progress_msg="Hết bộ nhớ RAM")
    except Exception as e:
        msg = str(e).lower()
        if "allocate" in msg or "memory" in msg or "cuda" in msg or "bad_alloc" in msg:
            _update_task(task_id, status="error", error="TRANS_OUT_OF_MEMORY", progress_msg="Hết bộ nhớ RAM")
        else:
            _update_task(task_id, status="error", error=str(e), progress_msg=str(e)[:60])


# ── Endpoints ───────────────────────────────────────────────────────────────

@app.get("/api/presets")
def get_presets():
    return {
        "presets": PRESETS,
        "fonts": list(FONT_LIBRARY.keys()),
    }


@app.get("/api/device")
def get_device():
    try:
        import ctranslate2
        cuda_available = ctranslate2.get_cuda_device_count() > 0
    except Exception:
        cuda_available = False
    return {"device": "cuda" if cuda_available else "cpu"}


@app.get("/api/font")
async def get_font(name: str = Query(...)):
    path = get_font_path(name)
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Font not found")
    ext = os.path.splitext(path)[1].lower()
    media_type = {"ttf": "font/ttf", "otf": "font/otf", "woff": "font/woff", "woff2": "font/woff2"}.get(ext, "application/octet-stream")
    return FileResponse(path, media_type=media_type)


@app.post("/api/generate")
async def generate(
    audio_file: UploadFile = File(...),
    script_text: str = Form(...),
    model_size: str = Form("large-v3-turbo"),
    output_format: str = Form("MOV"),
    font_display_name: str = Form("Montserrat (Classic bold)"),
    font_size: int = Form(60),
    primary_color: str = Form("#FFFFFF"),
    highlight_color: str = Form("#FFD700"),
    outline_color: str = Form("#000000"),
    outline_width: float = Form(3.0),
    bg_enabled: str = Form("false"),
    bg_color: str = Form("#000000"),
    bg_opacity: int = Form(180),
    bg_radius: int = Form(10),
    display_mode: str = Form("chunk"),
    uploaded_font: Optional[UploadFile] = File(None),
):
    task_id = str(uuid.uuid4())
    cancel_event = threading.Event()

    ext = os.path.splitext(audio_file.filename or "audio.wav")[1].lower()
    tmp_input = tempfile.NamedTemporaryFile(suffix=ext, delete=False)
    tmp_input.write(await audio_file.read())
    tmp_input.close()

    uploaded_font_path = None
    if uploaded_font and uploaded_font.filename:
        fext = os.path.splitext(uploaded_font.filename)[1] or ".ttf"
        ftmp = tempfile.NamedTemporaryFile(suffix=fext, delete=False)
        ftmp.write(await uploaded_font.read())
        ftmp.close()
        uploaded_font_path = ftmp.name

    base = os.path.splitext(audio_file.filename or "audio")[0]
    params = {
        "audio_path": tmp_input.name,
        "script_text": script_text,
        "model_size": model_size,
        "output_base": base,
        "output_format": output_format,
        "font_display_name": font_display_name,
        "font_size": font_size,
        "primary_color": primary_color,
        "highlight_color": highlight_color,
        "outline_color": outline_color,
        "outline_width": outline_width,
        "bg_enabled": bg_enabled,
        "bg_color": bg_color,
        "bg_opacity": bg_opacity,
        "bg_radius": bg_radius,
        "uploaded_font_path": uploaded_font_path,
        "display_mode": display_mode,
    }

    _update_task(task_id,
        status="running",
        progress_msg="Đang khởi tạo...",
        progress_pct=0.0,
        cancel_event=cancel_event,
        result_path=None,
        media_type=None,
        filename=None,
        error=None)

    thread = threading.Thread(target=_run_pipeline, args=(task_id, params), daemon=True)
    thread.start()

    return {"task_id": task_id}


@app.get("/api/generate/progress/{task_id}")
async def generate_progress(task_id: str):
    task = _get_task(task_id)
    if not task:
        return JSONResponse({"error": "task not found"}, status_code=404)

    async def event_stream():
        last_pct = -1.0
        while True:
            t = _get_task(task_id)
            if not t:
                break

            pct = t.get("progress_pct", 0)
            msg = t.get("progress_msg", "")
            status = t.get("status", "running")

            if pct != last_pct:
                last_pct = pct
                data = json.dumps({"msg": msg, "pct": pct, "status": status})
                yield f"data: {data}\n\n"

            if status in ("done", "error", "cancelled"):
                data = {"msg": msg, "pct": pct, "status": status}
                if status == "done" and t.get("filename"):
                    data["filename"] = t["filename"]
                yield f"data: {json.dumps(data)}\n\n"
                break

            await asyncio.sleep(0.3)

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.get("/api/generate/download/{task_id}")
async def generate_download(task_id: str):
    t = _get_task(task_id)
    if not t or t["status"] != "done" or not t.get("result_path"):
        return JSONResponse({"error": "not ready"}, status_code=404)
    return FileResponse(
        t["result_path"],
        media_type=t["media_type"],
        filename=t["filename"],
    )


@app.get("/api/generate/save/{task_id}")
async def generate_save(task_id: str):
    t = _get_task(task_id)
    if not t or t["status"] != "done" or not t.get("result_path"):
        return JSONResponse({"error": "not ready"}, status_code=404)

    import webview
    import shutil

    ext = os.path.splitext(t["result_path"])[1]
    filename = t["filename"]

    windows = webview.windows
    if not windows:
        return JSONResponse({"error": "no window"}, status_code=500)

    save_path = windows[0].create_file_dialog(
        webview.SAVE_DIALOG,
        directory=os.path.expanduser("~"),
        save_filename=filename,
    )

    if not save_path:
        return JSONResponse({"cancelled": True})

    # save_path có thể là tuple hoặc string tùy platform
    if isinstance(save_path, (list, tuple)):
        save_path = save_path[0]

    shutil.copy2(t["result_path"], save_path)
    return JSONResponse({"saved": save_path})


@app.post("/api/generate/cancel/{task_id}")
async def generate_cancel(task_id: str):
    t = _get_task(task_id)
    if t and t["status"] == "running":
        t["cancel_event"].set()
        _update_task(task_id, status="cancelled", progress_msg="Đã hủy")
    return {"ok": True}


@app.get("/api/health")
def health():
    return {"status": "ok"}


frontend_path = os.path.join(
    os.path.dirname(__file__), "..", "..", "frontend", "dist"
)
if os.path.exists(frontend_path):
    app.mount("/", StaticFiles(directory=frontend_path, html=True), name="frontend")
