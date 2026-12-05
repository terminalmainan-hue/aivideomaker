"""Image-to-video: gambar upload dijadikan klip video sungguhan oleh AI.

Memakai Gemini Omni 1.2 Flash lewat Gemini API (Interactions API).
- Butuh akun Gemini API dengan billing aktif (tidak ada free tier untuk video).
- Durasi 3–15 detik per klip, rasio 16:9 atau 9:16.
- Hasil di-cache per (gambar + prompt + durasi + rasio) agar render ulang tidak bayar lagi.
"""
import base64
import hashlib
import os
import time

DEFAULT_MODEL = "gemini-omni-1.2-flash"
PRICE_PER_SEC_USD = 0.07  # 720p, per pengumuman Google Nov 2026; cek halaman harga resmi
MIN_SEC, MAX_SEC = 3, 15


def clip_seconds(audio_dur: float) -> int:
    return int(min(MAX_SEC, max(MIN_SEC, round(audio_dur + 0.5))))


def estimate_cost(durations: list) -> float:
    return sum(clip_seconds(d) for d in durations) * PRICE_PER_SEC_USD


def _cache_path(cache_dir, image_jpg, prompt, seconds, aspect):
    h = hashlib.sha256(image_jpg + f"|{prompt}|{seconds}|{aspect}".encode()).hexdigest()[:20]
    return os.path.join(cache_dir, f"ai_{h}.mp4")


def _write_video_bytes(data, out_path):
    if isinstance(data, str):
        data = base64.b64decode(data)
    elif isinstance(data, (bytes, bytearray)) and b"ftyp" not in bytes(data[:64]):
        data = base64.b64decode(data)  # sebagian versi SDK mengembalikan base64 dalam bytes
    with open(out_path, "wb") as f:
        f.write(data)


def generate_clip(*, image_jpg, motion_prompt: str, seconds: int, aspect: str,
                  api_key: str, out_dir: str, model: str = DEFAULT_MODEL) -> str:
    """image_jpg=None → text-to-video (dipakai Mode Topik)."""
    os.makedirs(out_dir, exist_ok=True)
    out_path = _cache_path(out_dir, image_jpg or b"", motion_prompt, seconds, aspect)
    if os.path.exists(out_path) and os.path.getsize(out_path) > 10_000:
        return out_path  # sudah pernah dibuat, tidak bayar lagi

    from google import genai

    client = genai.Client(api_key=api_key)
    if image_jpg:
        prompt = (
            "Use the attached image as the first frame and keep the main subject identical "
            "(same shape, colors, logo, and text). Animate it into a realistic, smooth video. "
            f"{motion_prompt} No on-screen text, no dialogue, no music."
        )
        inputs = [
            {"type": "image", "data": base64.b64encode(image_jpg).decode(), "mime_type": "image/jpeg"},
            {"type": "text", "text": prompt},
        ]
    else:
        inputs = (f"{motion_prompt} Cinematic, scientifically accurate, documentary style. "
                  "No on-screen text, no dialogue, no music.")
    interaction = client.interactions.create(
        model=model,
        input=inputs,
        response_format={
            "type": "video",
            "duration": f"{seconds}s",
            "aspect_ratio": aspect,
            "resolution": "720p",
            "delivery": "uri",
        },
    )
    video = interaction.output_video

    if getattr(video, "data", None):
        _write_video_bytes(video.data, out_path)
        return out_path

    # Pengiriman lewat URI: tunggu file ACTIVE lalu unduh
    name = "files/" + video.uri.rstrip("/").split("/")[-1].split("?")[0].split(":")[0]
    for _ in range(120):  # maks ~10 menit
        state = client.files.get(name=name).state.name
        if state == "ACTIVE":
            break
        if state == "FAILED":
            raise RuntimeError("Pembuatan video AI gagal di server.")
        time.sleep(5)
    else:
        raise TimeoutError("Video AI terlalu lama dibuat.")
    _write_video_bytes(client.files.download(file=video.uri), out_path)
    return out_path
