"""Menyatukan semua langkah: suara → visual → render → gabung → musik.

Dua mode:
- build_video        : Mode Gambar (dari 1 gambar upload)
- build_topic_video  : Mode Topik (dari teks topik; klip NASA → Pexels → AI Video)
"""
import os
from concurrent.futures import ThreadPoolExecutor, as_completed

from . import broll, cards, i2v, nasa, renderer, tts
from .llm import prepare_image

VISUAL_MODES = {
    "AI Video (semua scene)": "ai_all",
    "AI Video pembuka & penutup + B-roll Pexels (hemat)": "ai_edges",
    "Gambar bergerak + B-roll Pexels (gratis)": "free",
}


# ================================================================ helper umum

def _voices(scenes, workdir, tts_fn, progress):
    audios, durs, n = [], [], len(scenes)
    for i, sc in enumerate(scenes):
        progress(0.15 * i / n, f"Membuat suara narator {i + 1}/{n}")
        a = tts_fn(sc["narasi"].strip(), os.path.join(workdir, f"voice_{i}.mp3"))
        audios.append(a)
        durs.append(tts.media_duration(a))
    return audios, durs


def _ai_clips(jobs, image_jpg, aspect, gemini_key, cache_dir, i2v_fn, progress, warnings, p0, p1):
    """jobs: {scene_index: (motion_prompt, audio_dur)} → {scene_index: path}"""
    out = {}
    if not jobs:
        return out
    progress(p0, f"AI sedang membuat {len(jobs)} klip video (bisa beberapa menit)")
    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = {
            ex.submit(i2v_fn, image_jpg=image_jpg, motion_prompt=prompt,
                      seconds=i2v.clip_seconds(dur), aspect=aspect,
                      api_key=gemini_key, out_dir=cache_dir): i
            for i, (prompt, dur) in jobs.items()
        }
        for k, fut in enumerate(as_completed(futs), 1):
            i = futs[fut]
            try:
                out[i] = fut.result()
            except Exception as e:
                warnings.append(f"Scene {i + 1}: AI Video gagal ({e}).")
            progress(p0 + (p1 - p0) * k / len(jobs), f"Klip AI selesai {k}/{len(jobs)}")
    return out


def _render_and_join(scenes, visuals, audios, durs, size, workdir, subtitles, music_path, progress,
                     sub_style="viral"):
    n, segments = len(scenes), []
    for i, sc in enumerate(scenes):
        progress(0.75 + 0.2 * i / n, f"Render scene {i + 1}/{n}")
        v = visuals[i]
        src_dur = tts.media_duration(v["path"]) if v["kind"] == "video" else 0.0
        segments.append(renderer.render_scene(
            kind=v["kind"], source=v["path"], audio=audios[i], audio_dur=durs[i],
            narration=sc["narasi"].strip(), size=size,
            out_path=os.path.join(workdir, f"seg_{i}.mp4"), workdir=workdir, idx=i,
            subtitles=subtitles, src_dur=src_dur, src_start=v.get("start", 0.0),
            sub_style=sub_style, highlight=sc.get("highlight") or [],
        ))
    progress(0.96, "Menggabungkan semua scene")
    final = renderer.concat(segments, os.path.join(workdir, "video_tanpa_musik.mp4"), workdir)
    if music_path:
        progress(0.98, "Menambahkan musik latar")
        final = renderer.add_music(final, music_path, os.path.join(workdir, "video_final.mp4"))
    progress(1.0, "Selesai")
    return final


def _clean(scenes):
    scenes = [s for s in scenes if s.get("narasi", "").strip()]
    if not scenes:
        raise ValueError("Tidak ada narasi untuk dirender.")
    return scenes


# ================================================================ Mode Gambar

def _uses_ai(mode: str, i: int, n: int) -> bool:
    return mode == "ai_all" or (mode == "ai_edges" and (i == 0 or i == n - 1))


def estimate_ai_cost(scenes: list, mode: str) -> float:
    """Perkiraan biaya (USD) dari jumlah kata, sebelum suara dibuat."""
    n = len(scenes)
    durs = [len(s["narasi"].split()) / 2.3 for i, s in enumerate(scenes) if _uses_ai(mode, i, n)]
    return i2v.estimate_cost(durs)


def build_video(*, scenes: list, image_path: str, size: tuple, workdir: str, voice: str,
                visual_mode: str = "free", gemini_key: str = "", pexels_key: str = "",
                ai_cache_dir: str = "", subtitles: bool = True, music_path: str = "",
                sub_style: str = "viral", tts_fn=None, i2v_fn=None,
                progress=lambda p, msg: None) -> dict:
    os.makedirs(workdir, exist_ok=True)
    tts_fn = tts_fn or (lambda text, out: tts.synthesize(text, voice, out))
    i2v_fn = i2v_fn or i2v.generate_clip
    ai_cache_dir = ai_cache_dir or os.path.join(workdir, "ai_cache")
    aspect = "9:16" if size[1] > size[0] else "16:9"
    scenes = _clean(scenes)
    n, credits, warnings = len(scenes), [], []

    audios, durs = _voices(scenes, workdir, tts_fn, progress)
    still = renderer.make_still(image_path, size, os.path.join(workdir, "still.jpg"))
    visuals = [{"kind": "image", "path": still} for _ in range(n)]

    ai_idx = [i for i in range(n) if _uses_ai(visual_mode, i, n)]
    if ai_idx and not gemini_key:
        warnings.append("GEMINI_API_KEY kosong: scene AI Video diganti gambar bergerak.")
        ai_idx = []
    if ai_idx:
        with open(image_path, "rb") as f:
            image_jpg = prepare_image(f.read(), max_side=1280)
        jobs = {i: (scenes[i].get("video_prompt") or "Slow cinematic camera push in.", durs[i])
                for i in ai_idx}
        done = _ai_clips(jobs, image_jpg, aspect, gemini_key, ai_cache_dir, i2v_fn,
                         progress, warnings, 0.15, 0.7)
        for i, path in done.items():
            visuals[i] = {"kind": "video", "path": path}

    used = set()
    for i, sc in enumerate(scenes):
        if i in ai_idx or i == 0 or i == n - 1 or visual_mode == "ai_all":
            continue
        if not (pexels_key and sc.get("broll_keyword")):
            continue
        progress(0.7, f"Scene {i + 1}: mencari B-roll '{sc['broll_keyword']}'")
        try:
            clip = broll.find_clip(sc["broll_keyword"], pexels_key, size, durs[i], used)
            if clip:
                path = broll.download(clip["url"], os.path.join(workdir, f"broll_{i}.mp4"))
                visuals[i] = {"kind": "video", "path": path}
                credits.append(f"Video oleh {clip['author']} dari Pexels ({clip['page']})")
            else:
                warnings.append(f"Scene {i + 1}: B-roll tidak ditemukan, pakai gambar.")
        except Exception as e:
            warnings.append(f"Scene {i + 1}: gagal ambil B-roll ({e}), pakai gambar.")

    final = _render_and_join(scenes, visuals, audios, durs, size, workdir, subtitles,
                             music_path, progress, sub_style)
    return {"video": final, "credits": credits, "warnings": warnings}


# ================================================================ Mode Topik

def _pick_start(src_dur: float, need: float) -> float:
    """Lewati pembuka (logo/judul) klip panjang, ambil bagian sekitar 25% durasi."""
    if src_dur <= need + 2:
        return 0.0
    return round(max(0.0, min(src_dur * 0.25, src_dur - need - 0.5)), 2)


def build_topic_video(*, scenes: list, title: str, size: tuple, workdir: str, voice: str,
                      use_nasa: bool = True, pexels_key: str = "", gemini_key: str = "",
                      max_ai_clips: int = 0, ai_cache_dir: str = "", subtitles: bool = True,
                      music_path: str = "", sub_style: str = "viral", tts_fn=None,
                      i2v_fn=None, progress=lambda p, msg: None) -> dict:
    """
    scenes: [{"narasi", "keywords": [..], "video_prompt", "highlight", "kartu"?}, ...]
    Scene dengan "kartu" memakai kartu sumber beranimasi.
    Urutan sumber scene lain: NASA → Pexels → AI Video (maks max_ai_clips) → kartu judul.
    """
    os.makedirs(workdir, exist_ok=True)
    tts_fn = tts_fn or (lambda text, out: tts.synthesize(text, voice, out))
    i2v_fn = i2v_fn or i2v.generate_clip
    ai_cache_dir = ai_cache_dir or os.path.join(workdir, "ai_cache")
    aspect = "9:16" if size[1] > size[0] else "16:9"
    scenes = _clean(scenes)
    n, credits, warnings = len(scenes), [], []

    audios, durs = _voices(scenes, workdir, tts_fn, progress)
    visuals = [None] * n
    used_nasa, used_pexels = set(), set()

    # 0) Kartu sumber beranimasi
    for i, sc in enumerate(scenes):
        card = sc.get("kartu")
        if not card:
            continue
        progress(0.15, f"Scene {i + 1}: membuat kartu sumber")
        try:
            path = cards.render_card_clip(card, size, round(durs[i] + 0.35, 3),
                                          os.path.join(workdir, f"card_{i}.mp4"))
            visuals[i] = {"kind": "video", "path": path}
            credits.append(f"Sumber fakta scene {i + 1}: {card.get('situs', '')}")
        except Exception as e:
            warnings.append(f"Scene {i + 1}: gagal membuat kartu sumber ({e}).")

    # 1) Klip stok (NASA lalu Pexels), dicocokkan per keyword
    for i, sc in enumerate(scenes):
        if visuals[i] is not None:
            continue
        keywords = [k for k in sc.get("keywords", []) if k and k.strip()]
        progress(0.15 + 0.35 * i / n, f"Scene {i + 1}/{n}: mencari klip yang cocok")
        clip, source = None, None
        for kw in keywords:
            if use_nasa:
                try:
                    clip = nasa.find_clip(kw, used_nasa)
                    source = "nasa" if clip else None
                except Exception as e:
                    warnings.append(f"Scene {i + 1}: pencarian NASA error ({e}).")
            if not clip and pexels_key:
                try:
                    clip = broll.find_clip(kw, pexels_key, size, durs[i], used_pexels)
                    source = "pexels" if clip else None
                except Exception as e:
                    warnings.append(f"Scene {i + 1}: pencarian Pexels error ({e}).")
            if clip:
                break
        if not clip:
            continue
        try:
            path = os.path.join(workdir, f"stock_{i}.mp4")
            (nasa if source == "nasa" else broll).download(clip["url"], path)
            visuals[i] = {"kind": "video", "path": path,
                          "start": _pick_start(tts.media_duration(path), durs[i])}
            if source == "nasa":
                credits.append(f"Video: NASA – {clip['title']} ({clip['page']})")
            else:
                credits.append(f"Video oleh {clip['author']} dari Pexels ({clip['page']})")
        except Exception as e:
            warnings.append(f"Scene {i + 1}: gagal unduh klip ({e}).")

    # 2) Scene tanpa klip stok → AI text-to-video (dibatasi agar biaya terkendali)
    missing = [i for i in range(n) if visuals[i] is None]
    if missing and gemini_key and max_ai_clips > 0:
        jobs = {i: (scenes[i].get("video_prompt") or scenes[i]["narasi"], durs[i])
                for i in missing[:max_ai_clips]}
        done = _ai_clips(jobs, None, aspect, gemini_key, ai_cache_dir, i2v_fn,
                         progress, warnings, 0.5, 0.72)
        for i, path in done.items():
            visuals[i] = {"kind": "video", "path": path}

    # 3) Cadangan terakhir: kartu judul bergerak
    card = None
    for i in range(n):
        if visuals[i] is None:
            card = card or renderer.make_card(title or "", size, os.path.join(workdir, "card.jpg"))
            visuals[i] = {"kind": "image", "path": card}
            warnings.append(f"Scene {i + 1}: tidak ada klip cocok, memakai kartu judul. "
                            "Coba ubah keyword scene ini.")

    final = _render_and_join(scenes, visuals, audios, durs, size, workdir, subtitles,
                             music_path, progress, sub_style)
    return {"video": final, "credits": credits, "warnings": warnings}
