import gc
from faster_whisper import WhisperModel

SUPPORTED_MODELS = ("small", "medium", "large-v3")


def transcribe(
    audio_path: str,
    model_size: str = "small",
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
    if model_size not in SUPPORTED_MODELS:
        raise ValueError(f"model_size must be one of {SUPPORTED_MODELS}")

    if progress_callback:
        progress_callback(f"Đang load model {model_size}...", 0.0)

    model = WhisperModel(model_size, device="cpu", compute_type="int8")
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

    print(f"  {len(wh_words)} word timestamps in {total_dur:.1f}s")
    if wh_words:
        first_text = wh_words[0]['text']
        last_text  = wh_words[-1]['text']
        print(f"  first: {wh_words[0]['start']:.2f}s \"{first_text}\"  "
            f"last: {wh_words[-1]['end']:.2f}s \"{last_text}\"")

    del model
    gc.collect()

    if progress_callback:
        progress_callback("Transcription done.", 1.0)

    return wh_words, total_dur
