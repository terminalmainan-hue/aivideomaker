"""Cari dan unduh B-roll dari Pexels (gratis, boleh komersial)."""
import os

import requests

API_URL = "https://api.pexels.com/videos/search"


def _pick_file(video: dict, target_w: int, target_h: int):
    """Pilih file mp4 dengan resolusi paling dekat (tapi tidak terlalu besar)."""
    files = [f for f in video.get("video_files", []) if f.get("file_type") == "video/mp4"]
    files = [f for f in files if f.get("width") and f.get("height")]
    if not files:
        return None
    target = max(target_w, target_h)
    files.sort(key=lambda f: abs(max(f["width"], f["height"]) - target))
    return files[0]["link"]


def find_clip(keyword: str, api_key: str, size: tuple, min_duration: float, used_ids: set):
    w, h = size
    orientation = "portrait" if h > w else "landscape"
    r = requests.get(
        API_URL,
        headers={"Authorization": api_key},
        params={"query": keyword, "orientation": orientation, "per_page": 10},
        timeout=20,
    )
    r.raise_for_status()
    videos = r.json().get("videos", [])
    # utamakan klip yang belum dipakai dan cukup panjang
    videos.sort(key=lambda v: (v["id"] in used_ids, v.get("duration", 0) < min_duration))
    for v in videos:
        link = _pick_file(v, w, h)
        if link:
            used_ids.add(v["id"])
            return {"id": v["id"], "url": link, "page": v.get("url"), "author": v.get("user", {}).get("name")}
    return None


def download(url: str, out_path: str) -> str:
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        with open(out_path, "wb") as f:
            for chunk in r.iter_content(1 << 16):
                f.write(chunk)
    if os.path.getsize(out_path) < 10_000:
        raise IOError("File B-roll terlalu kecil / rusak")
    return out_path
