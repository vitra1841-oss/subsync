import os
import subprocess
import tempfile
import shutil
from PIL import Image, ImageDraw, ImageFont
from .export import build_captions
from .presets import get_font_path
from .utils import get_base_path

def _ffmpeg_bin() -> str:
    path = os.path.join(get_base_path(), "bin", "ffmpeg.exe")
    return path if os.path.exists(path) else "ffmpeg"


RENDER_FPS = 30
RENDER_WIDTH  = 960
STRIP_PADDING = 20


def _load_font(font_path: str, font_size: int):
    try:
        return ImageFont.truetype(font_path, font_size)
    except (OSError, IOError):
        return ImageFont.load_default()


def _normalize_hex(hex_color: str) -> str:
    h = hex_color.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return h


def _hex_to_rgba(hex_color: str, alpha=255):
    h = _normalize_hex(hex_color)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


def _rgba_to_hex(rgba: tuple) -> str:
    r, g, b, a = rgba
    return f"#{r:02x}{g:02x}{b:02x}"


def _draw_text_with_outline(draw, text, x, y, font, fill_rgba, outline_rgba, outline_width):
    for dx, dy in [(-outline_width, 0), (outline_width, 0), (0, -outline_width), (0, outline_width)]:
        draw.text((x + dx, y + dy), text, font=font, fill=outline_rgba)
    draw.text((x, y), text, font=font, fill=fill_rgba)


def _draw_bg_pill(draw, x, y, w, h, radius, color_rgba):
    draw.rounded_rectangle(
        [x - 8, y - 4, x + w - 4, y + h + 4],
        radius=radius,
        fill=color_rgba,
    )


def render_webm(
    words,
    output_path,
    font_path,
    font_size=48,
    primary_color="#FFFFFF",
    outline_color="#000000",
    bold=False,
    outline_width=2.0,
    highlight_color="#FFD700",
    bg_enabled=False,
    bg_color="#000000",
    bg_opacity=180,
    bg_radius=10,
    display_mode="chunk",
    progress_callback=None,
):

    total_duration = words[-1]["end"] if words else 0
    total_frames = int(total_duration * RENDER_FPS) + 1

    font = _load_font(font_path, font_size)

    if display_mode == "word":
        tmp_img = Image.new("RGBA", (RENDER_WIDTH, 200), (0, 0, 0, 0))
        tmp_draw = ImageDraw.Draw(tmp_img)
        max_h = 0
        for w in words:
            bbox = tmp_draw.textbbox((0, 0), w["word"], font=font)
            h = bbox[3] - min(bbox[1], 0)
            if h > max_h:
                max_h = h
        del tmp_img, tmp_draw
        STRIP_HEIGHT = max_h + STRIP_PADDING * 2
    else:
        captions = build_captions(words, max_w=5, min_w=2)
        tmp_img = Image.new("RGBA", (RENDER_WIDTH, 200), (0, 0, 0, 0))
        tmp_draw = ImageDraw.Draw(tmp_img)
        max_h = 0
        for cap in captions:
            bbox = tmp_draw.textbbox((0, 0), cap["text"], font=font)
            h = bbox[3] - min(bbox[1], 0)
            if h > max_h:
                max_h = h
        del tmp_img, tmp_draw
        STRIP_HEIGHT = max_h + STRIP_PADDING * 2

    fill_rgba = _hex_to_rgba(primary_color, alpha=255)
    outline_rgba = _hex_to_rgba(outline_color, alpha=255)

    # Build timeline states (unique visual states)
    states = []
    # Helper to append non-zero-length state
    def _append_state(slist, start, end, **kwargs):
        if end is None or end <= start:
            return
        entry = {"start": start, "end": end}
        entry.update(kwargs)
        slist.append(entry)

    if display_mode == "word":
        cursor = 0.0
        for w in words:
            if w["start"] > cursor:
                _append_state(states, cursor, w["start"], word=None)
            _append_state(states, w["start"], w["end"], word=w)
            cursor = max(cursor, w["end"])
        if cursor < total_duration:
            _append_state(states, cursor, total_duration, word=None)
    else:
        # captions was computed earlier
        cursor = 0.0
        for ci, cap in enumerate(captions):
            if cap["start"] > cursor:
                _append_state(states, cursor, cap["start"], cap=None, active_idx=None)
            words_in_cap = cap.get("words", [])
            # initial unhighlighted segment inside caption
            if words_in_cap:
                first_w = words_in_cap[0]
                if cap["start"] < first_w["start"]:
                    _append_state(states, cap["start"], first_w["start"], cap=cap, active_idx=None)
                for wi, w in enumerate(words_in_cap):
                    next_start = words_in_cap[wi + 1]["start"] if wi + 1 < len(words_in_cap) else cap["end"]
                    _append_state(states, w["start"], next_start, cap=cap, active_idx=wi)
            else:
                _append_state(states, cap["start"], cap["end"], cap=cap, active_idx=None)
            cursor = max(cursor, cap["end"])
        if cursor < total_duration:
            _append_state(states, cursor, total_duration, cap=None, active_idx=None)

    

    # Create temp dir and render one PNG per unique state
    temp_dir = tempfile.mkdtemp()
    try:
        png_paths = []
        blank_png_path = None
        total_states = len(states)
        for idx, st in enumerate(states):
            is_gap = False
            if display_mode == "word":
                is_gap = (st.get("word") is None)
            else:
                is_gap = (st.get("cap") is None)

            # Decide PNG path. For the first encountered gap, render blank into its state filename and reuse.
            png_name = f"frame_{idx:04d}.png"
            png_path = os.path.join(temp_dir, png_name)

            if is_gap:
                if blank_png_path is None:
                    # render transparent blank
                    img = Image.new("RGBA", (RENDER_WIDTH, STRIP_HEIGHT), (0, 0, 0, 0))
                    img.save(png_path, "PNG")
                    blank_png_path = png_path
                else:
                    png_path = blank_png_path
            else:
                img = Image.new("RGBA", (RENDER_WIDTH, STRIP_HEIGHT), (0, 0, 0, 0))
                draw = ImageDraw.Draw(img)
                if display_mode == "word":
                    w = st["word"]
                    word_text = w["word"]
                    bbox = draw.textbbox((0, 0), word_text, font=font)
                    text_w = bbox[2] - bbox[0]
                    x = (RENDER_WIDTH - text_w) // 2
                    y = STRIP_PADDING - min(bbox[1], 0)

                    if bg_enabled:
                        wb = draw.textbbox((x, y), word_text, font=font)
                        word_w = wb[2] - wb[0]
                        word_h = wb[3] - wb[1]
                        bg_rgba = _hex_to_rgba(bg_color, alpha=bg_opacity)
                        draw.rounded_rectangle(
                            [wb[0] - 8, wb[1] - 4, wb[0] + word_w + 8, wb[1] + word_h + 4],
                            radius=bg_radius,
                            fill=bg_rgba,
                        )

                    _draw_text_with_outline(
                        draw, word_text, x, y,
                        font, fill_rgba, outline_rgba, int(outline_width),
                    )
                else:
                    cap = st.get("cap")
                    active_idx = st.get("active_idx")
                    if cap:
                        full_text = " ".join(w["word"] for w in cap["words"])
                        bbox = draw.textbbox((0, 0), full_text, font=font)
                        text_w = bbox[2] - bbox[0]
                        x = (RENDER_WIDTH - text_w) // 2
                        y = STRIP_PADDING - min(bbox[1], 0)

                        cursor_x = x
                        for wi, w in enumerate(cap["words"]):
                            is_last = (wi == len(cap["words"]) - 1)
                            word_text = w["word"] if is_last else w["word"] + " "
                            is_active = (wi == active_idx)
                            word_color = _hex_to_rgba(highlight_color, alpha=255) if is_active else fill_rgba

                            wb = draw.textbbox((cursor_x, y), word_text, font=font)
                            word_w = wb[2] - wb[0]
                            word_h = wb[3] - wb[1]

                            if bg_enabled and is_active:
                                bg_rgba = _hex_to_rgba(bg_color, alpha=bg_opacity)
                                _draw_bg_pill(draw, wb[0], wb[1], word_w, word_h, bg_radius, bg_rgba)

                            _draw_text_with_outline(
                                draw, word_text, cursor_x, y,
                                font, word_color, outline_rgba, int(outline_width),
                            )
                            cursor_x += word_w

                img.save(png_path, "PNG")

            png_paths.append(png_path)

            # progress callback after each unique frame render
            if progress_callback:
                pct = (idx + 1) / max(1, total_states)
                progress_callback(f"Rendering unique frame {idx + 1}/{total_states}", pct)

        # Build concat.txt
        concat_path = os.path.join(temp_dir, "concat.txt")
        with open(concat_path, "w", encoding="utf-8") as cf:
            for st, p in zip(states, png_paths):
                raw_duration = st["end"] - st["start"]
                n_frames = max(1, round(raw_duration * RENDER_FPS))
                duration = n_frames / RENDER_FPS
                safe_p = p.replace("\\", "/")
                cf.write(f"file '{safe_p}'\n")
                cf.write(f"duration {duration:.6f}\n")
            if png_paths:
                last = png_paths[-1].replace("\\", "/")
                cf.write(f"file '{last}'\n")

        # Run ffmpeg with concat demuxer
        kwargs = {}
        if os.name == "nt":
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        cmd = [_ffmpeg_bin(), "-f", "concat", "-safe", "0", "-i", concat_path, "-r", str(RENDER_FPS), "-c:v", "qtrle", "-y", output_path]
        subprocess.check_call(cmd, **kwargs)

    finally:
        try:
            shutil.rmtree(temp_dir)
        except Exception:
            pass

    return output_path
