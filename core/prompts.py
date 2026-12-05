"""Template prompt per niche. Tambah niche baru cukup dengan menambah entri di NICHES."""

NICHES = {
    "Produk & Affiliate": {
        "angle": (
            "Buat konten promosi produk yang jujur dan meyakinkan. Tonjolkan masalah yang "
            "diselesaikan produk, 2-3 keunggulan yang TERLIHAT dari gambar, siapa yang cocok "
            "memakainya, lalu ajakan untuk cek link di bio/keranjang kuning."
        ),
        "tone": "energik, santai, seperti teman merekomendasikan barang",
    },
    "Wisata & Sejarah": {
        "angle": (
            "Kenali tempat/bangunan/objek pada gambar. Ceritakan sejarah, fakta unik, dan "
            "alasan orang harus mengunjunginya. Jika tidak yakin lokasinya, katakan dengan "
            "jujur dan bahas jenis tempatnya secara umum."
        ),
        "tone": "bercerita, hangat, membuat penasaran",
    },
    "Kuliner": {
        "angle": (
            "Kenali makanan/minuman pada gambar. Bahas asal-usulnya, rasa, bahan utama, "
            "dan tips singkat cara membuat atau menikmatinya."
        ),
        "tone": "menggugah selera, akrab",
    },
    "Fakta Hewan & Alam": {
        "angle": (
            "Kenali hewan/tumbuhan/fenomena alam pada gambar. Sampaikan fakta-fakta unik "
            "yang akurat dan jarang diketahui orang."
        ),
        "tone": "edukatif, seru, penuh rasa kagum",
    },
}

FORMATS = {
    "Shorts (9:16)": {"size": (720, 1280), "sec_per_scene": 7, "durations": [30, 45, 60]},
    "Long video (16:9)": {"size": (1280, 720), "sec_per_scene": 20, "durations": [180, 300, 480]},
}


TOPIC_STYLES = {
    "Edukasi santai": "santai, jelas, seperti kakak menjelaskan ke adik, sesekali bertanya ke penonton",
    "Dokumenter dramatis": "dramatis, sinematik, membangun rasa penasaran seperti film dokumenter",
    "Untuk anak-anak": "sederhana, ceria, kalimat sangat pendek, pakai perumpamaan sehari-hari",
}


def build_topic_prompt(topic: str, style: str, fmt: str, duration_sec: int, extra: str = "") -> str:
    f = FORMATS[fmt]
    is_short = fmt.startswith("Shorts")
    sec_per_scene = 8 if is_short else 12  # scene pendek = potongan klip lebih variatif
    n_scenes = max(4, round(duration_sec / sec_per_scene))
    words = int(duration_sec * 2.3)

    return f"""Kamu adalah penulis naskah video edukasi {'YouTube Shorts/TikTok' if is_short else 'YouTube'} berbahasa Indonesia.

TOPIK: {topic}
GAYA: {TOPIC_STYLES[style]}
DURASI TARGET: {duration_sec} detik (total narasi sekitar {words} kata)
JUMLAH SCENE: {n_scenes} (tiap scene sekitar {sec_per_scene} detik)
{('CATATAN DARI PENGGUNA: ' + extra) if extra.strip() else ''}

ATURAN:
- Isi HARUS akurat secara ilmiah/sejarah. Jika ada mitos populer, luruskan.
- Scene pertama adalah HOOK berupa pertanyaan atau fakta mengejutkan (maksimal 12 kata).
- Narasi ditulis untuk DIUCAPKAN: kalimat pendek, tanpa emoji/simbol.
- Scene terakhir berisi kesimpulan singkat + ajakan follow/komentar.
- "highlight": 1-2 KATA KUNCI dari narasi scene itu (kata persis seperti di narasi) yang paling
  penting/mengejutkan, untuk diberi warna kuning di subtitle.
- Setiap scene WAJIB punya visual yang jelas. Tulis "keywords": 2-3 kata kunci BAHASA INGGRIS,
  urut dari paling spesifik ke paling umum, berupa BENDA/PEMANDANGAN yang bisa difilmkan
  (contoh: ["earth rotating from space", "earth globe", "planet earth"]). Hindari kata abstrak.
- "video_prompt": deskripsi adegan BAHASA INGGRIS 1-2 kalimat untuk AI video jika klip stok
  tidak ditemukan (contoh: "Planet Earth slowly rotating in space, sunlight sweeping across the oceans").

Balas HANYA dengan JSON valid, tanpa teks lain:
{{
  "judul": "judul video yang menarik, maks 70 karakter",
  "scenes": [
    {{"narasi": "string", "highlight": ["string"], "keywords": ["string", "string"], "video_prompt": "string"}}
  ],
  "caption": "caption/deskripsi untuk diunggah, 1-3 kalimat",
  "hashtags": ["#contoh", "#contoh2"]
}}"""


def build_prompt(niche: str, fmt: str, duration_sec: int, extra: str = "") -> str:
    n = NICHES[niche]
    f = FORMATS[fmt]
    n_scenes = max(3, round(duration_sec / f["sec_per_scene"]))
    words = int(duration_sec * 2.3)  # ~2.3 kata/detik untuk narasi Bahasa Indonesia
    is_short = fmt.startswith("Shorts")

    return f"""Kamu adalah penulis naskah video {'YouTube Shorts/TikTok' if is_short else 'YouTube'} berbahasa Indonesia.

Analisis gambar terlampir, lalu tulis naskah video.

NICHE: {niche}
ARAH KONTEN: {n['angle']}
GAYA BAHASA: {n['tone']}
DURASI TARGET: {duration_sec} detik (total narasi sekitar {words} kata)
JUMLAH SCENE: {n_scenes}
{('CATATAN DARI PENGGUNA: ' + extra) if extra.strip() else ''}

ATURAN:
- Scene pertama adalah HOOK yang kuat (maksimal 12 kata) agar penonton tidak scroll.
- Narasi ditulis untuk DIUCAPKAN: kalimat pendek, tanpa emoji, tanpa simbol, angka ditulis wajar.
- Jangan mengarang klaim yang tidak bisa dipastikan dari gambar (harga, merek, spesifikasi teknis).
- Scene terakhir berisi ajakan (follow/komentar/cek link) yang sesuai niche.
- "highlight": 1-2 KATA KUNCI dari narasi scene itu (kata persis seperti di narasi) yang paling
  penting/mengejutkan, untuk diberi warna kuning di subtitle.
- "broll_keyword" adalah kata kunci BAHASA INGGRIS 2-4 kata untuk mencari video stok di Pexels
  yang cocok dengan isi scene (contoh: "woman drinking coffee", "jakarta city night").
- "video_prompt" adalah instruksi BAHASA INGGRIS 1-2 kalimat untuk AI yang akan MENGANIMASIKAN
  gambar ini menjadi video. Jelaskan gerakan kamera & aksi yang realistis sesuai isi scene,
  dan buat tiap scene BERBEDA (contoh: "Slow orbit around the bottle as steam rises from the cup",
  "Close-up dolly in on the texture, soft morning light shifts"). Jangan ubah objek utamanya.

Balas HANYA dengan JSON valid, tanpa teks lain, dengan struktur:
{{
  "analisis": {{
    "objek_utama": "string",
    "deskripsi": "string, 1-2 kalimat",
    "mood": "string",
    "keyakinan": "tinggi|sedang|rendah"
  }},
  "judul": "judul video yang menarik, maks 70 karakter",
  "scenes": [
    {{"narasi": "string", "highlight": ["string"], "video_prompt": "string", "broll_keyword": "string"}}
  ],
  "caption": "caption/deskripsi untuk diunggah, 1-3 kalimat",
  "hashtags": ["#contoh", "#contoh2"]
}}"""
