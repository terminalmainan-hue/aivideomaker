"""Render video langsung dengan FFmpeg + Pillow.

Sengaja tidak memakai MoviePy: FFmpeg jauh lebih hemat RAM, sehingga aman
dijalankan di Streamlit Community Cloud yang resource-nya kecil.
"""
import os
import subprocess
import textwrap

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

FPS = 30
_HERE = os.path.dirname(os.path.abspath(__file__))
FONT_CANDIDATES = [
    os.path.join(_HERE, "..", "assets", "font.ttf"),  # taruh font sendiri di sini jika mau
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]


def _run(cmd: list):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError("FFmpeg gagal:\n" + p.stderr[-1500:])


def _font(size: int):
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size)


# ---------------------------------------------------------------- visual diam

def make_still(image_path: str, size: tuple, out_path: str, scale: int = 2) -> str:
    """Latar blur + gambar utuh di tengah, dibuat 2x lebih besar agar zoom halus."""
    W, H = size[0] * scale, size[1] * scale
    img = ImageOps.exif_transpose(Image.open(image_path)).convert("RGB")

    bg = ImageOps.fit(img, (W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(40))
    bg = Image.blend(bg, Image.new("RGB", (W, H), (0, 0, 0)), 0.35)

    fg = img.copy()
    fg.thumbnail((int(W * 0.94), int(H * 0.94)), Image.LANCZOS)
    bg.paste(fg, ((W - fg.width) // 2, (H - fg.height) // 2))
    bg.save(out_path, quality=92)
    return out_path


def make_card(title: str, size: tuple, out_path: str, scale: int = 2) -> str:
    """Latar gradasi + judul, cadangan Mode Topik jika tidak ada klip sama sekali."""
    W, H = size[0] * scale, size[1] * scale
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=(int(12 + 20 * t), int(18 + 40 * t), int(48 + 70 * t)))
    font = _font(int(min(W, H) * 0.075))
    lines = textwrap.wrap(title, 18 if H > W else 30)
    lh = int(font.size * 1.3)
    y0 = (H - lh * len(lines)) // 2
    for i, ln in enumerate(lines):
        w = d.textlength(ln, font=font)
        d.text(((W - w) / 2, y0 + i * lh), ln, font=font, fill=(255, 255, 255))
    img.save(out_path, quality=92)
    return out_path


def probe_size(path: str):
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height", "-of", "csv=p=0", path],
                       capture_output=True, text=True)
    try:
        w, h = p.stdout.strip().split("\n")[0].split(",")[:2]
        return int(w), int(h)
    except Exception:
        return 0, 0


# ---------------------------------------------------------------- subtitle

def _chunks(text: str, max_words: int):
    words = text.split()
    return [" ".join(words[i : i + max_words]) for i in range(0, len(words), max_words)]


def make_subtitle_png(text: str, size: tuple, out_path: str) -> str:
    W, H = size
    portrait = H > W
    font_size = int(W * 0.068) if portrait else int(H * 0.058)
    font = _font(font_size)
    stroke = max(3, font_size // 12)

    chars_per_line = 22 if portrait else 42
    lines = textwrap.wrap(text, chars_per_line) or [" "]
    draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    boxes = [draw.textbbox((0, 0), ln, font=font, stroke_width=stroke) for ln in lines]
    line_h = max(b[3] - b[1] for b in boxes) + int(font_size * 0.25)
    box_w = min(W - 20, max(b[2] - b[0] for b in boxes) + 2 * stroke + 20)
    box_h = line_h * len(lines) + 10

    img = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for i, (ln, b) in enumerate(zip(lines, boxes)):
        x = (box_w - (b[2] - b[0])) // 2 - b[0]
        d.text((x, i * line_h + 5 - b[1]), ln, font=font, fill=(255, 255, 255),
               stroke_width=stroke, stroke_fill=(0, 0, 0))
    img.save(out_path)
    return out_path


# ---------------------------------------------------------------- per scene

def render_scene(*, kind: str, source: str, audio: str, audio_dur: float, narration: str,
                 size: tuple, out_path: str, workdir: str, idx: int, subtitles: bool = True,
                 src_dur: float = 0.0, src_start: float = 0.0) -> str:
    """kind = 'image' (path still dari make_still) atau 'video' (path klip B-roll)."""
    W, H = size
    dur = round(audio_dur + 0.35, 3)
    frames = int(dur * FPS)

    inputs, filters = [], []
    if kind == "image":
        inputs += ["-i", source]
        # variasi gerakan kamera agar tidak monoton
        moves = [
            ("1+0.12*on/{f}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),   # zoom in tengah
            ("1.12-0.12*on/{f}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),  # zoom out
            ("1.10", "(iw-iw/zoom)*on/{f}", "ih/2-(ih/zoom/2)"),           # geser kanan
            ("1.10", "(iw-iw/zoom)*(1-on/{f})", "ih/2-(ih/zoom/2)"),       # geser kiri
        ]
        z, x, y = (m.format(f=frames) for m in moves[idx % len(moves)])
        filters.append(
            f"[0:v]zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={W}x{H}:fps={FPS},setsar=1[v0]"
        )
    else:
        # Jika klip lebih pendek dari narasi, perlambat sedikit (maks 1.4x) sebelum diulang
        slow = 1.0
        avail = (src_dur - src_start) if src_dur else 0
        if avail and avail < dur:
            slow = round(min(dur / avail, 1.4), 3)
        if src_start > 0:
            inputs += ["-ss", f"{src_start:.2f}"]
        inputs += ["-stream_loop", "-1", "-i", source]
        sw, sh = probe_size(source)
        mismatch = sw and sh and ((sw > sh) != (W > H))
        if mismatch:
            # mis. klip landscape untuk Shorts: video utuh di tengah, latar blur
            filters.append(
                f"[0:v]setpts={slow}*PTS,fps={FPS},split[a][b];"
                f"[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                f"boxblur=20:2,eq=brightness=-0.12[bg];"
                f"[b]scale='min({W},iw*{H}/ih)':-2[fg];"
                f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1,"
                f"trim=duration={dur},setpts=PTS-STARTPTS[v0]"
            )
        else:
            filters.append(
                f"[0:v]setpts={slow}*PTS,scale={W}:{H}:force_original_aspect_ratio=increase,"
                f"crop={W}:{H},fps={FPS},setsar=1,trim=duration={dur},setpts=PTS-STARTPTS[v0]"
            )

    inputs += ["-i", audio]
    last = "v0"

    if subtitles:
        max_words = 5 if H > W else 9
        parts = _chunks(narration, max_words)
        total_chars = sum(len(p) for p in parts) or 1
        t = 0.0
        for j, part in enumerate(parts):
            seg = audio_dur * len(part) / total_chars
            png = make_subtitle_png(part, size, os.path.join(workdir, f"sub_{idx}_{j}.png"))
            inputs += ["-i", png]
            in_idx = 2 + j
            y_pos = "H*0.70" if H > W else "H*0.80"
            nxt = f"v{j + 1}"
            filters.append(
                f"[{last}][{in_idx}:v]overlay=x=(W-w)/2:y={y_pos}:"
                f"enable='between(t,{t:.3f},{t + seg:.3f})'[{nxt}]"
            )
            last = nxt
            t += seg

    filters.append(f"[1:a]aresample=44100,apad,atrim=0:{dur}[a]")

    _run([
        "ffmpeg", "-y", *inputs,
        "-filter_complex", ";".join(filters),
        "-map", f"[{last}]", "-map", "[a]",
        "-t", str(dur), "-r", str(FPS),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-ac", "2", "-ar", "44100",
        out_path,
    ])
    return out_path


# ---------------------------------------------------------------- final

def concat(segments: list, out_path: str, workdir: str) -> str:
    list_file = os.path.join(workdir, "concat.txt")
    with open(list_file, "w") as f:
        for s in segments:
            f.write(f"file '{os.path.abspath(s)}'\n")
    _run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_file,
          "-c", "copy", "-movflags", "+faststart", out_path])
    return out_path


def add_music(video: str, music: str, out_path: str, volume: float = 0.12) -> str:
    _run([
        "ffmpeg", "-y", "-i", video, "-stream_loop", "-1", "-i", music,
        "-filter_complex",
        f"[1:a]volume={volume},aresample=44100[m];"
        f"[0:a][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]",
        "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
        "-movflags", "+faststart", out_path,
    ])
    return out_path
