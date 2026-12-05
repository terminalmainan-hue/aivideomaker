"""Cari sumber nyata untuk klaim di naskah (Gemini + Google Search grounding).

Hasilnya dipakai untuk "kartu sumber": kartu teks beranimasi berisi poin penting,
nama situs, dan highlight. Isi kartu adalah parafrase AI (bukan salinan artikel),
dan hanya kartu yang situsnya benar-benar muncul di hasil pencarian yang dipakai.
"""
import json

from .llm import DEFAULT_MODELS


def _domain(s: str) -> str:
    s = (s or "").lower().strip()
    for p in ("https://", "http://", "www."):
        if s.startswith(p):
            s = s[len(p):]
    return s.split("/")[0]


def find_sources(scenes: list, topic: str, api_key: str, model: str = "", max_cards: int = 3) -> dict:
    """Mengembalikan {"cards": {scene_idx: card}, "search_html": str, "dropped": int}."""
    from google import genai
    from google.genai import types

    numbered = "\n".join(f"{i}. {s['narasi']}" for i, s in enumerate(scenes))
    prompt = f"""Topik video: {topic}

Naskah per scene (nomor. narasi):
{numbered}

Tugas: pilih maksimal {max_cards} scene yang berisi klaim FAKTA paling penting, lalu cari
sumber tepercaya di internet (situs sains, lembaga resmi, ensiklopedia, media kredibel)
yang mendukung klaim itu. JANGAN pilih scene pertama (hook) atau terakhir.

Untuk tiap scene terpilih, tulis kartu dalam Bahasa Indonesia:
- "judul": judul singkat topik sumber, maks 8 kata
- "poin": ringkasan isi sumber dengan KATA-KATAMU SENDIRI, 1-3 kalimat, maks 35 kata
- "highlight": frasa 2-6 kata yang PERSIS ada di dalam "poin" (bagian terpenting)
- "situs": domain situs sumber, mis. "nasa.gov"

Jika klaim di naskah ternyata keliru menurut sumber, isi "koreksi" dengan narasi yang benar.

Balas HANYA JSON:
{{"cards": [{{"scene": 2, "judul": "...", "poin": "...", "highlight": "...", "situs": "...", "koreksi": ""}}]}}"""

    client = genai.Client(api_key=api_key)
    resp = client.models.generate_content(
        model=model or DEFAULT_MODELS["Gemini"],
        contents=prompt,
        config=types.GenerateContentConfig(
            tools=[types.Tool(google_search=types.GoogleSearch())], temperature=0.3
        ),
    )

    meta = None
    try:
        meta = resp.candidates[0].grounding_metadata
    except Exception:
        pass
    found = {}
    for ch in (getattr(meta, "grounding_chunks", None) or []):
        web = getattr(ch, "web", None)
        if web and web.title:
            found[_domain(web.title)] = web.uri
    search_html = ""
    try:
        search_html = meta.search_entry_point.rendered_content or ""
    except Exception:
        pass

    text = resp.text or ""
    start, end = text.find("{"), text.rfind("}")
    data = json.loads(text[start:end + 1]) if start != -1 else {"cards": []}

    cards, dropped = {}, 0
    for c in data.get("cards", []):
        try:
            i = int(c["scene"])
        except Exception:
            continue
        dom = _domain(c.get("situs", ""))
        # hanya terima situs yang benar-benar ada di hasil pencarian
        match = next((d for d in found if d and (d == dom or d.endswith("." + dom) or dom.endswith("." + d))), None)
        if not (0 < i < len(scenes) - 1) or not match or not c.get("poin"):
            dropped += 1
            continue
        if c.get("highlight", "") not in c["poin"]:
            c["highlight"] = ""
        c["situs"] = match
        c["url"] = found[match]
        cards[i] = c
    return {"cards": cards, "search_html": search_html, "dropped": dropped}

