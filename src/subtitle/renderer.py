import os
import subprocess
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
        print(f"Warning: font '{font_path}' not found, using default")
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

    print(f"[render_webm] primary={primary_color} -> rgba{fill_rgba}")
    print(f"[render_webm] highlight={highlight_color} -> rgba{_hex_to_rgba(highlight_color)}")
    print(f"[render_webm] outline={outline_color} -> rgba{outline_rgba}")
    print(f"[render_webm] bg_color={bg_color} -> rgba{_hex_to_rgba(bg_color, alpha=bg_opacity) if bg_enabled else 'disabled'}")

    kwargs = {}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    proc = subprocess.Popen(
        [_ffmpeg_bin(), "-f", "rawvideo", "-vcodec", "rawvideo",
         "-s", f"{RENDER_WIDTH}x{STRIP_HEIGHT}", "-pix_fmt", "rgba",
         "-r", str(RENDER_FPS), "-i", "pipe:0", "-c:v", "qtrle",
         "-y", output_path],
        stdin=subprocess.PIPE,
        **kwargs,
    )

    for frame_idx in range(total_frames):
        t = frame_idx / RENDER_FPS
        img = Image.new("RGBA", (RENDER_WIDTH, STRIP_HEIGHT), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        if display_mode == "word":
            active_word = None
            for w in words:
                if w["start"] <= t < w["end"]:
                    active_word = w
                    break
            if active_word:
                word_text = active_word["word"]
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
            active_cap = None
            for cap in captions:
                if cap["start"] <= t < cap["end"]:
                    active_cap = cap
                    break

            if active_cap:
                active_idx = None
                for wi, w in enumerate(active_cap["words"]):
                    if w["start"] <= t < w["end"]:
                        active_idx = wi
                        break
                if active_idx is None:
                    for wi, w in enumerate(active_cap["words"]):
                        if t >= w["start"]:
                            active_idx = wi

                full_text = " ".join(w["word"] for w in active_cap["words"])
                bbox   = draw.textbbox((0, 0), full_text, font=font)
                text_w = bbox[2] - bbox[0]
                x      = (RENDER_WIDTH - text_w) // 2
                y      = STRIP_PADDING - min(bbox[1], 0)

                cursor_x = x
                for wi, w in enumerate(active_cap["words"]):
                    is_last   = (wi == len(active_cap["words"]) - 1)
                    word_text = w["word"] if is_last else w["word"] + " "
                    is_active = (wi == active_idx)
                    word_color = _hex_to_rgba(highlight_color, alpha=255) if is_active else fill_rgba

                    wb     = draw.textbbox((cursor_x, y), word_text, font=font)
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

        proc.stdin.write(img.tobytes())

        if progress_callback and frame_idx % 30 == 0:
            pct = frame_idx / total_frames
            progress_callback(f"Rendering frame {frame_idx}/{total_frames}", pct)

    proc.stdin.close()
    proc.wait()

    return output_path
