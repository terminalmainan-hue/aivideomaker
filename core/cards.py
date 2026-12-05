"""Kartu sumber beranimasi: kartu muncul → frasa penting di-highlight → kamera zoom ke highlight.

Desain kartu dibuat sendiri (bukan tiruan Google/situs berita) agar aman dari masalah merek.
Frame dibuat dengan Pillow lalu dialirkan langsung ke FFmpeg (hemat RAM).
"""
import subprocess

from PIL import Image, ImageDraw

from .renderer import FPS, _font, _norm

BG_TOP, BG_BOTTOM = (15, 23, 42), (30, 41, 59)
INK, MUTED, ACCENT, MARK = (17, 24, 39), (100, 116, 139), (37, 99, 235), (255, 214, 0)
SCALE = 1.6  # kartu dibuat lebih besar agar tetap tajam saat di-zoom


def _wrap_words(draw, words, font, max_w):
    """Susun kata per baris; kembalikan [(baris_idx, kata, x, lebar)]."""
    out, line, x, space = [], 0, 0, draw.textlength(" ", font=font)
    for w in words:
        wl = draw.textlength(w, font=font)
        if x > 0 and x + wl > max_w:
            line, x = line + 1, 0
        out.append((line, w, x, wl))
        x += wl + space
    return out, line + 1


def _layout(card: dict, size: tuple):
    W, H = int(size[0] * SCALE), int(size[1] * SCALE)
    portrait = H > W
    cw = int(W * (0.88 if portrait else 0.62))
    cx = (W - cw) // 2
    pad = int(cw * 0.07)
    base = W if portrait else H * 0.9

    f_head = _font(int(base * 0.032), bold=False)
    f_title = _font(int(base * 0.058))
    f_body = _font(int(base * 0.046), bold=False)
    tmp = ImageDraw.Draw(Image.new("RGB", (1, 1)))

    title_words, n_title = _wrap_words(tmp, card.get("judul", "").split(), f_title, cw - 2 * pad)
    body_words, n_body = _wrap_words(tmp, card["poin"].split(), f_body, cw - 2 * pad)
    lh_title, lh_body = int(f_title.size * 1.25), int(f_body.size * 1.5)
    head_h = int(f_head.size * 2.6)
    ch = pad + head_h + n_title * lh_title + int(pad * 0.6) + n_body * lh_body + pad
    cy = int(H * 0.12) if portrait else (H - ch) // 2
    return dict(W=W, H=H, cx=cx, cy=cy, cw=cw, ch=ch, pad=pad, f_head=f_head, f_title=f_title,
                f_body=f_body, title_words=title_words, body_words=body_words,
                lh_title=lh_title, lh_body=lh_body, head_h=head_h)


def _draw_card(card, L, with_mark: bool):
    W, H = L["W"], L["H"]
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):  # latar gradasi
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(BG_TOP, BG_BOTTOM)))

    cx, cy, cw, ch, pad = L["cx"], L["cy"], L["cw"], L["ch"], L["pad"]
    d.rounded_rectangle([cx + 8, cy + 12, cx + cw + 8, cy + ch + 12], radius=pad // 2, fill=(5, 10, 25))
    d.rounded_rectangle([cx, cy, cx + cw, cy + ch], radius=pad // 2, fill=(255, 255, 255))

    # header: titik warna + nama situs
    hy = cy + pad
    r = L["f_head"].size // 2
    d.ellipse([cx + pad, hy + r // 2, cx + pad + 2 * r, hy + r // 2 + 2 * r], fill=ACCENT)
    d.text((cx + pad + 3 * r, hy), card.get("situs", ""), font=L["f_head"], fill=MUTED)
    d.line([(cx + pad, hy + L["head_h"] - r), (cx + cw - pad, hy + L["head_h"] - r)],
           fill=(226, 232, 240), width=3)

    ty = hy + L["head_h"]
    for line, w, x, _ in L["title_words"]:
        d.text((cx + pad + x, ty + line * L["lh_title"]), w, font=L["f_title"], fill=INK)

    by = ty + (L["title_words"][-1][0] + 1 if L["title_words"] else 0) * L["lh_title"] + int(pad * 0.6)
    L["body_y"] = by
    rects = []
    hl = [_norm(w) for w in card.get("highlight", "").split()]
    words = [_norm(w) for _, w, _, _ in L["body_words"]]
    start = next((k for k in range(len(words)) if words[k:k + len(hl)] == hl), -1) if hl else -1
    for k, (line, w, x, wl) in enumerate(L["body_words"]):
        y = by + line * L["lh_body"]
        if start != -1 and start <= k < start + len(hl):
            box = (cx + pad + x - 6, y - 4, cx + pad + x + wl + 6, y + int(L["f_body"].size * 1.2))
            rects.append(box)
            if with_mark:
                d.rectangle(box, fill=MARK)
        d.text((cx + pad + x, y), w, font=L["f_body"], fill=INK)
    return img, rects


def _ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def render_card_clip(card: dict, size: tuple, duration: float, out_path: str) -> str:
    W, H = size
    L = _layout(card, size)
    plain, rects = _draw_card(card, L, with_mark=False)
    marked, _ = _draw_card(card, L, with_mark=True)

    # titik fokus zoom: tengah highlight, atau tengah kartu jika tidak ada highlight
    if rects:
        fx = (min(r[0] for r in rects) + max(r[2] for r in rects)) / 2
        fy = (min(r[1] for r in rects) + max(r[3] for r in rects)) / 2
    else:
        fx, fy = L["cx"] + L["cw"] / 2, L["cy"] + L["ch"] / 2
    total_w = sum(r[2] - r[0] for r in rects) or 1

    frames = int(duration * FPS)
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-pix_fmt", "yuv420p", out_path],
        stdin=subprocess.PIPE,
    )
    bw, bh = L["W"], L["H"]
    for f in range(frames):
        t = f / FPS
        frame = plain.copy()
        # highlight menyapu dari kiri ke kanan, kata demi kata
        reveal = _ease((t - 0.7) / 1.3) * total_w
        for r in rects:
            if reveal <= 0:
                break
            w = min(r[2] - r[0], reveal)
            box = (int(r[0]), int(r[1]), int(r[0] + w), int(r[3]))
            frame.paste(marked.crop(box), box[:2])
            reveal -= w
        # kamera: mulai lebar, perlahan zoom ke highlight
        z = 1.0 + 0.35 * _ease((t - 0.8) / max(duration - 1.0, 0.5))
        vw, vh = bw / z, bh / z
        x0 = min(max(bw / 2 + (fx - bw / 2) * (z - 1) / 0.35 - vw / 2, 0), bw - vw) if z > 1 else 0
        y0 = min(max(bh / 2 + (fy - bh / 2) * (z - 1) / 0.35 - vh / 2, 0), bh - vh) if z > 1 else 0
        view = frame.crop((int(x0), int(y0), int(x0 + vw), int(y0 + vh))).resize((W, H), Image.BILINEAR)
        # kartu muncul: fade-in dari latar
        a = _ease(t / 0.4)
        if a < 1:
            view = Image.blend(Image.new("RGB", (W, H), BG_TOP), view, a)
        proc.stdin.write(view.tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("Gagal membuat kartu sumber")
    return out_path
