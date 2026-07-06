import gc
import os
import sys
import subprocess
from pathlib import Path
from faster_whisper import WhisperModel

SUPPORTED_MODELS = ("small", "large-v3-turbo")

MODELS_DIR = Path(os.path.expanduser("~")) / ".subsync" / "models"

MODEL_FOLDER_MAP = {
    "small":          "models--Systran--faster-whisper-small",
    "large-v3-turbo": "models--mobiuslabsgmbh--faster-whisper-large-v3-turbo",
}

def _is_model_cached(model_size: str) -> bool:
    folder_name = MODEL_FOLDER_MAP.get(model_size)
    if not folder_name:
        return False
    blobs = MODELS_DIR / "hub" / folder_name / "blobs"
    return blobs.exists() and any(blobs.iterdir())


CUDA_LIBS_DIR = Path(os.path.expanduser("~")) / ".subsync" / "cuda_libs"


def _get_nvidia_base() -> Path:
    return CUDA_LIBS_DIR / "nvidia"


def _cuda_dlls_installed() -> bool:
    return (_get_nvidia_base() / "cublas" / "bin").exists()


CUDA_WHEELS = [
    {
        "name": "nvidia-cublas-cu12",
        "url": "https://files.pythonhosted.org/packages/20/e2/fc9a0e985249d873150276d5afb02e39a66817fedbf1a385724393e505ed/nvidia_cublas_cu12-12.9.2.10-py3-none-win_amd64.whl",
        "size_mb": 553,
    },
    {
        "name": "nvidia-cuda-runtime-cu12",
        "url": "https://files.pythonhosted.org/packages/59/df/e7c3a360be4f7b93cee39271b792669baeb3846c58a4df6dfcf187a7ffab/nvidia_cuda_runtime_cu12-12.9.79-py3-none-win_amd64.whl",
        "size_mb": 4,
    },
    {
        "name": "nvidia-cudnn-cu12",
        "url": "https://files.pythonhosted.org/packages/75/ec/62b56fc5e8219a268c6f62c4e9fb1369ebec049512328e650d1a9a28bcc8/nvidia_cudnn_cu12-9.23.1.3-py3-none-win_amd64.whl",
        "size_mb": 690,
    },
]

TOTAL_CUDA_MB = sum(w["size_mb"] for w in CUDA_WHEELS)


def _install_cuda_libs(progress_callback=None):
    import urllib.request
    import zipfile

    CUDA_LIBS_DIR.mkdir(parents=True, exist_ok=True)

    downloaded_mb = 0.0

    for pkg in CUDA_WHEELS:
        whl_path = CUDA_LIBS_DIR / (pkg["name"] + ".whl")

        if progress_callback:
            progress_callback(
                f"Đang tải thư viện CUDA lần đầu (có thể tốn vài phút)... {downloaded_mb:.0f}MB / {TOTAL_CUDA_MB}MB",
                0.01 + (downloaded_mb / TOTAL_CUDA_MB) * 0.85,
            )

        def _reporthook(block_num, block_size, total_size, _pkg=pkg):
            if total_size > 0:
                mb_done = block_num * block_size / (1024 * 1024)
                pct = 0.01 + ((downloaded_mb + mb_done) / TOTAL_CUDA_MB) * 0.85
                if progress_callback:
                    progress_callback(
                        f"Đang tải thư viện CUDA lần đầu (có thể tốn vài phút)... {downloaded_mb + mb_done:.0f}MB / {TOTAL_CUDA_MB}MB",
                        min(pct, 0.86),
                    )

        try:
            urllib.request.urlretrieve(pkg["url"], whl_path, reporthook=_reporthook)
        except Exception as e:
            raise RuntimeError(f"Không thể tải {pkg['name']}: {e}")

        try:
            with zipfile.ZipFile(whl_path, "r") as zf:
                for member in zf.namelist():
                    if member.lower().endswith(".dll"):
                        zf.extract(member, CUDA_LIBS_DIR)
        except Exception as e:
            raise RuntimeError(f"Không thể extract {pkg['name']}: {e}")
        finally:
            try:
                whl_path.unlink()
            except Exception:
                pass

        downloaded_mb += pkg["size_mb"]

    if progress_callback:
        progress_callback("CUDA libraries đã tải xong.", 0.99)


def _setup_cuda_dll_paths():
    nvidia_base = _get_nvidia_base()
    if not nvidia_base.exists():
        return False
    subdirs = [
        "cublas/bin",
        "cuda_runtime/bin",
        "cudnn/bin",
        "cusolver/bin",
        "cufft/bin",
    ]
    found = False
    for subdir in subdirs:
        dll_path = nvidia_base / subdir
        if dll_path.exists():
            found = True
            try:
                os.add_dll_directory(str(dll_path))
            except (OSError, AttributeError):
                pass
            os.environ["PATH"] = str(dll_path) + os.pathsep + os.environ.get("PATH", "")
    print(f"[cuda] DLL setup complete, found={found}")
    for subdir in subdirs:
        dll_path = nvidia_base / subdir
        print(f"[cuda]   {dll_path} exists={dll_path.exists()}")
    return found


def transcribe(
    audio_path: str,
    model_size: str = "large-v3-turbo",
    language: str = "vi",
    progress_callback=None,
) -> tuple[list[dict], float]:
    """
    Run faster-whisper on audio_path.

    Returns:
        wh_words      — list of {text, start, end}
        total_duration — float seconds
    
    progress_callback(msg: str, frac: float) — optional, called with message and progress 0-1.
    """
    _setup_cuda_dll_paths()

    if model_size not in SUPPORTED_MODELS:
        raise ValueError(f"model_size must be one of {SUPPORTED_MODELS}")

    if not _is_model_cached(model_size):
        msg = f"Đang tải model {model_size} lần đầu, có thể mất vài phút..."
    else:
        msg = f"Đang load model {model_size}..."

    if progress_callback:
        progress_callback(msg, 0.01)

    # Detect GPU
    try:
        import ctranslate2 as ct2
        cuda_available = ct2.get_cuda_device_count() > 0
    except Exception:
        cuda_available = False

    if cuda_available:
        # Install CUDA libs if missing
        if not _cuda_dlls_installed():
            _install_cuda_libs(progress_callback)

        # Setup DLL paths
        _setup_cuda_dll_paths()

        # Select best compute type
        try:
            supported = ct2.get_supported_compute_types("cuda")
            for compute_type in ("float16", "int8_float16", "int8_float32", "int8"):
                if compute_type in supported:
                    device = "cuda"
                    break
            else:
                device = "cpu"
                compute_type = "int8"
        except Exception:
            device = "cpu"
            compute_type = "int8"
    else:
        device = "cpu"
        compute_type = "int8"

    model = None
    try:
        try:
            model = WhisperModel(model_size, device=device, compute_type=compute_type)
        except Exception as e:
            print(f"[transcribe] GPU failed ({e}), falling back to CPU")
            device = "cpu"
            compute_type = "int8"
            model = WhisperModel(model_size, device=device, compute_type=compute_type)

        seg_gen, info = model.transcribe(
            audio_path,
            language=language,
            word_timestamps=True,
        )

        total_dur = info.duration
        wh_words = []
        for seg in seg_gen:
            if progress_callback and total_dur > 0:
                pct = min(seg.end / total_dur, 0.95)
                progress_callback(f"Transcribing... {seg.end:.1f}s / {total_dur:.1f}s", pct)
            if seg.words:
                for w in seg.words:
                    if w.end > w.start or (w.start == w.end and wh_words):
                        wh_words.append({
                            "text": w.word.strip(),
                            "start": round(w.start, 3),
                            "end":   round(w.end,   3),
                        })
    finally:
        if model is not None:
            del model
        gc.collect()

    if progress_callback:
        progress_callback("Transcription done.", 1.0)

    return wh_words, total_dur
