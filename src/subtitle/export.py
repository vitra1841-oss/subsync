"""
Export aligned words to subtitle formats:
  - build_captions()  → list[dict]  (karaoke JSON for CaptionRenderer)
  - to_srt()          → str         (standard SRT subtitle)
  - to_ass()          → str         (ASS with optional {\k} karaoke tags)
"""

CAPTION_MAX_WORDS    = 8
CAPTION_MAX_CHARS    = 60
CAPTION_MAX_DURATION = 3.5
CAPTION_MIN_WORDS    = 2

BREAK_PUNCTUATION = {',', '—', ';', ':', '.', '!', '?'}


# ── internal helpers ───────────────────────────────────────────────────────

def _fmt_srt(seconds: float) -> str:
    h   = int(seconds // 3600)
    m   = int((seconds % 3600) // 60)
    s   = int(seconds % 60)
    ms  = int(round((seconds - int(seconds)) * 1000))
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _fmt_ass(seconds: float) -> str:
    h  = int(seconds // 3600)
    m  = int((seconds % 3600) // 60)
    s  = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _hex_to_ass(hex_color: str) -> str:
    """#RRGGBB → &H00BBGGRR (ASS BGR order, alpha=00)."""
    h = hex_color.lstrip("#")
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H00{b}{g}{r}"


# ── public API ─────────────────────────────────────────────────────────────

def build_captions(
    words:  list[dict],
    max_w:  int   = CAPTION_MAX_WORDS,
    max_c:  int   = CAPTION_MAX_CHARS,
    max_d:  float = CAPTION_MAX_DURATION,
    min_w:  int   = CAPTION_MIN_WORDS,
) -> list[dict]:
    """Chunk aligned words into karaoke caption groups."""

    def is_break(tok: str) -> bool:
        return bool(tok) and tok[-1] in BREAK_PUNCTUATION

    caps: list[dict] = []

    def flush(chunk: list[dict]) -> None:
        if not chunk:
            return
        objs = [{"word": w["word"], "start": w["start"], "end": w["end"]} for w in chunk]
        if len(chunk) < min_w and caps:
            prev = caps[-1]
            prev["text"] += " " + " ".join(w["word"] for w in chunk)
            prev["end"]   = round(chunk[-1]["end"], 2)
            prev["words"].extend(objs)
        else:
            caps.append({
                "text":  " ".join(w["word"] for w in chunk),
                "start": round(chunk[0]["start"],  2),
                "end":   round(chunk[-1]["end"],    2),
                "words": objs,
            })

    chunk:    list[dict] = []
    cur_line: int = words[0].get("line_idx", 0) if words else 0

    for idx, w in enumerate(words):
        line_idx = w.get("line_idx", cur_line)
        if line_idx != cur_line:
            flush(chunk);  chunk.clear()
            cur_line = line_idx

        candidate  = chunk + [w]
        cand_text  = " ".join(t["word"] for t in candidate)
        cand_dur   = candidate[-1]["end"] - candidate[0]["start"]

        hard = len(candidate) > max_w or len(cand_text) > max_c or cand_dur > max_d
        rem  = sum(1 for t in words[idx + 1:] if t["line_idx"] == cur_line)
        brk  = len(chunk) >= min_w and is_break(w["word"]) and rem >= min_w

        if (hard or brk) and chunk:
            if brk and not hard:
                chunk.append(w);  flush(chunk);  chunk.clear()
            else:
                flush(chunk);  chunk.clear();  chunk.append(w)
        else:
            chunk.append(w)

    flush(chunk)
    return caps


def to_srt(captions: list[dict]) -> str:
    """Convert caption chunks to SRT string."""
    lines = []
    for i, cap in enumerate(captions, start=1):
        lines.append(str(i))
        lines.append(f"{_fmt_srt(cap['start'])} --> {_fmt_srt(cap['end'])}")
        lines.append(cap["text"])
        lines.append("")
    return "\n".join(lines)


ASS_MAX_WORDS = 5
ASS_MIN_WORDS = 2


def to_ass(
    words:           list[dict],
    font_name:       str   = "Arial",
    font_size:       int   = 48,
    primary_color:   str   = "#FFFFFF",
    outline_color:   str   = "#000000",
    bold:            bool  = False,
    italic:          bool  = False,
    alignment:       int   = 2,
    margin_v:        int   = 30,
    outline_width:   float = 2.0,
    shadow:          float = 0.0,
    karaoke:         bool  = True,
) -> str:
    """Build ASS subtitle with optional {\k} karaoke tags. Chunks at max 5/min 2."""
    captions = build_captions(words, max_w=ASS_MAX_WORDS, min_w=ASS_MIN_WORDS)
    header = f"""[Script Info]
ScriptType: v4.00+
Collisions: Normal
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font_name},{font_size},{_hex_to_ass(primary_color)},{_hex_to_ass(primary_color)},{_hex_to_ass(outline_color)},{_hex_to_ass(outline_color)},{-1 if bold else 0},{-1 if italic else 0},0,0,100,100,0,0,1,{outline_width},{shadow},{alignment},10,10,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header.rstrip()]
    for cap in captions:
        start = _fmt_ass(cap["start"])
        end   = _fmt_ass(cap["end"])
        if karaoke:
            parts = []
            for w in cap["words"]:
                dur_cs = max(1, int(round((w["end"] - w["start"]) * 100)))
                parts.append(f"{{\\k{dur_cs}}}{w['word']}")
            text = " ".join(parts)
        else:
            text = cap["text"]
        lines.append(f"Dialogue: 0,{start},{end},Default,,0,0,0,,{text}")
    return "\n".join(lines)
