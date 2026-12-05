"""Cari & unduh video dari NASA Image and Video Library (gratis, tanpa API key).

Materi NASA umumnya tidak dilindungi hak cipta, tapi:
- jangan memakai logo NASA atau mengesankan video Anda didukung NASA;
- sebagian kecil materi milik pihak ketiga (cek deskripsi di halaman sumber).
"""
import os

import requests

SEARCH_URL = "https://images-api.nasa.gov/search"
PAGE_URL = "https://images.nasa.gov/details/{}"
MAX_BYTES = 80 * 1024 * 1024  # hindari file raksasa di server gratis

# Judul seperti ini biasanya orang bicara di depan kamera, bukan visual yang bagus
SKIP_WORDS = ("briefing", "conference", "interview", "live", "lecture", "q&a", "talk",
              "news", "minute", "town hall", "panel", "remarks", "ceremony", "webinar")
PREFERRED = ("~small.mp4", "~mobile.mp4", "~medium.mp4", "~preview.mp4")


def _https(url: str) -> str:
    return url.replace("http://", "https://", 1)


def _pick_mp4(collection_url: str):
    files = requests.get(_https(collection_url), timeout=20).json()
    for suffix in PREFERRED:
        for f in files:
            if f.endswith(suffix):
                url = _https(f)
                try:
                    size = int(requests.head(url, timeout=15, allow_redirects=True)
                               .headers.get("content-length", 0))
                except Exception:
                    size = 0
                if 0 < size <= MAX_BYTES:
                    return url
    return None


def find_clip(keyword: str, used_ids: set):
    r = requests.get(SEARCH_URL, params={"q": keyword, "media_type": "video", "page_size": 25},
                     timeout=20)
    r.raise_for_status()
    for item in r.json().get("collection", {}).get("items", []):
        data = (item.get("data") or [{}])[0]
        nasa_id, title = data.get("nasa_id"), data.get("title", "")
        if not nasa_id or nasa_id in used_ids:
            continue
        if any(w in title.lower() for w in SKIP_WORDS):
            continue
        url = _pick_mp4(item["href"])
        if url:
            used_ids.add(nasa_id)
            return {"id": nasa_id, "url": url, "title": title, "page": PAGE_URL.format(nasa_id)}
    return None


def download(url: str, out_path: str) -> str:
    with requests.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        with open(out_path, "wb") as f:
            for chunk in r.iter_content(1 << 16):
                f.write(chunk)
    if os.path.getsize(out_path) < 10_000:
        raise IOError("File NASA terlalu kecil / rusak")
    return out_path
