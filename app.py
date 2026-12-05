import os
import tempfile
import time

import streamlit as st

from core.i2v import PRICE_PER_SEC_USD
from core.llm import DEFAULT_MODELS, generate_script
from core.pipeline import VISUAL_MODES, build_topic_video, build_video, estimate_ai_cost
from core.prompts import FORMATS, NICHES, TOPIC_STYLES, build_prompt, build_topic_prompt
from core.sources import find_sources
from core.tts import VOICES

st.set_page_config(page_title="AI Video Maker", page_icon="🎬", layout="centered")
USD_TO_IDR = 16500  # kurs kasar untuk estimasi


def secret(name: str) -> str:
    try:
        return st.secrets.get(name, "")
    except Exception:
        return ""


# ------------------------------------------------------------------ kunci aplikasi
# API key HANYA dibaca dari Secrets (tidak pernah tampil atau diketik di halaman).
# APP_PASSWORD (opsional) mencegah orang lain memakai aplikasi & menghabiskan kuota/biaya Anda.
app_password = secret("APP_PASSWORD")
if app_password and not st.session_state.get("unlocked"):
    st.title("🎬 AI Video Maker")
    pw = st.text_input("Password aplikasi", type="password")
    if st.button("Masuk", type="primary"):
        if pw == app_password:
            st.session_state.unlocked = True
            st.rerun()
        st.error("Password salah.")
    st.stop()

gemini_key = secret("GEMINI_API_KEY")
anthropic_key = secret("ANTHROPIC_API_KEY")
pexels_key = secret("PEXELS_API_KEY")

# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.header("⚙️ Pengaturan")
    st.caption("Status layanan")
    for label, ok in [("Gemini", gemini_key), ("Pexels", pexels_key), ("Claude", anthropic_key)]:
        st.write(f"{'🟢' if ok else '⚪'} {label}: {'terhubung' if ok else 'belum diatur'}")
    if not app_password:
        st.warning("APP_PASSWORD belum diatur: siapa pun yang punya link bisa memakai "
                   "aplikasi ini dengan API key Anda.", icon="🔓")

    providers = [p for p, k in [("Gemini", gemini_key), ("Claude", anthropic_key)] if k] or ["Gemini"]
    provider = st.radio("AI untuk naskah", providers, horizontal=True)
    key_name = "GEMINI_API_KEY" if provider == "Gemini" else "ANTHROPIC_API_KEY"
    api_key = gemini_key if provider == "Gemini" else anthropic_key
    model = secret(f"{provider.upper()}_MODEL") or DEFAULT_MODELS[provider]
    st.divider()
    voice_label = st.selectbox("Suara narator", list(VOICES))
    subtitles = st.toggle("Subtitle otomatis", value=True)
    sub_style = {"Viral (kata kunci kuning)": "viral", "Sederhana": "simple"}[
        st.selectbox("Gaya subtitle", ["Viral (kata kunci kuning)", "Sederhana"], disabled=not subtitles)
    ]
    music = st.file_uploader("Musik latar (opsional, bebas royalti)", type=["mp3", "wav", "m4a"])

# ------------------------------------------------------------------ state
ss = st.session_state
ss.setdefault("workdir", tempfile.mkdtemp(prefix="aivideo_"))
ss.setdefault("ver", 0)  # naik tiap naskah baru, agar kolom edit ikut ter-reset

# ------------------------------------------------------------------ input
st.title("🎬 AI Video Maker")
mode = st.radio("Buat video dari", ["💡 Topik", "📷 Gambar"], horizontal=True)
is_topic = mode.startswith("💡")
if ss.get("script_mode") and ss.script_mode != mode:
    ss.pop("script", None)
    ss.pop("result", None)

fmt = st.selectbox("Format", list(FORMATS))
durations = FORMATS[fmt]["durations"]
duration = st.select_slider(
    "Durasi target", options=durations, value=durations[0],
    format_func=lambda s: f"{s} detik" if s < 120 else f"{s // 60} menit",
)

if is_topic:
    st.caption("Ketik topik → AI menulis naskah → tiap scene dicarikan klip yang cocok "
               "(NASA → Pexels → AI Video) → video jadi.")
    topic = st.text_input("Topik", placeholder="mis. Mengapa bumi berputar?")
    style = st.selectbox("Gaya penyampaian", list(TOPIC_STYLES))
    c1, c2 = st.columns(2)
    use_nasa = c1.toggle("Klip NASA (gratis)", value=True,
                         help="Paling cocok untuk sains & luar angkasa.")
    use_ai = c2.toggle("AI Video untuk scene tanpa klip", value=False,
                       help="Berbayar. Hanya dipakai jika klip stok tidak ditemukan.")
    max_ai = st.slider("Maksimal klip AI", 1, 6, 2, disabled=not use_ai) if use_ai else 0
    use_cards = st.toggle("Kartu sumber (cek fakta lewat Google Search)", value=bool(gemini_key),
                          disabled=not gemini_key,
                          help="AI mencari sumber nyata untuk 2-3 klaim penting, lalu menampilkannya "
                               "sebagai kartu beranimasi dengan highlight. Butuh GEMINI_API_KEY.")
    image, ready = None, bool(topic.strip())
else:
    st.caption("Upload satu gambar → AI menganalisis → naskah → video.")
    niche = st.selectbox("Niche", list(NICHES))
    mode_label = st.selectbox(
        "Visual video", list(VISUAL_MODES),
        help="AI Video: gambar Anda dianimasikan AI menjadi video sungguhan (berbayar). "
             "Gratis: gambar dengan efek kamera + klip stok Pexels.",
    )
    visual_mode = VISUAL_MODES[mode_label]
    image = st.file_uploader("Upload gambar", type=["jpg", "jpeg", "png", "webp"])
    if image:
        st.image(image, width=260)
    ready = image is not None

extra = st.text_input("Catatan tambahan (opsional)",
                      placeholder="mis. target penonton, poin yang wajib dibahas")
if not fmt.startswith("Shorts"):
    st.info("Long video butuh waktu render lebih lama. Di Streamlit Cloud gratis, "
            "mulailah dari 3 menit.", icon="⏱️")

# ------------------------------------------------------------------ langkah 1: naskah
if st.button("✍️ 1. Buat naskah", type="primary", disabled=not ready):
    if not api_key:
        st.error(f"{key_name} belum diatur. Tambahkan di Streamlit Cloud: Manage app → Settings → Secrets.")
        st.stop()
    with st.spinner("AI sedang menulis naskah..."):
        try:
            if is_topic:
                prompt = build_topic_prompt(topic, style, fmt, duration, extra)
                ss.script = generate_script(None, prompt, provider, api_key, model)
                ss.image_bytes = None
                ss.sources = {"cards": {}, "search_html": "", "dropped": 0}
                if use_cards:
                    with st.spinner("Mencari sumber nyata untuk klaim penting..."):
                        try:
                            ss.sources = find_sources(
                                ss.script["scenes"], topic, gemini_key,
                                model if provider == "Gemini" else "",
                                max_cards=2 if fmt.startswith("Shorts") else 4)
                        except Exception as e:
                            st.warning(f"Pencarian sumber gagal, lanjut tanpa kartu: {e}")
            else:
                prompt = build_prompt(niche, fmt, duration, extra)
                ss.script = generate_script(image.getvalue(), prompt, provider, api_key, model)
                ss.image_bytes = image.getvalue()
            ss.script_mode = mode
            ss.ver += 1
            ss.pop("result", None)
        except Exception as e:
            st.error(f"Gagal membuat naskah: {e}")

# ------------------------------------------------------------------ editor naskah
script = ss.get("script")
if script:
    if not is_topic and script.get("analisis"):
        a = script["analisis"]
        st.subheader("Hasil analisis")
        st.write(f"**{a.get('objek_utama', '-')}**: {a.get('deskripsi', '')}")
        st.caption(f"Mood: {a.get('mood', '-')} · Keyakinan AI: {a.get('keyakinan', '-')}")

    st.subheader("Naskah (bisa diedit)")
    src = ss.get("sources") if is_topic else None
    if src and src.get("cards"):
        st.caption(f"✅ {len(src['cards'])} kartu sumber ditemukan dan diverifikasi lewat Google Search.")
    if src and src.get("dropped"):
        st.caption(f"{src['dropped']} kartu dibuang karena sumbernya tidak terverifikasi.")
    if src and src.get("search_html"):
        st.html(src["search_html"])  # wajib ditampilkan menurut ketentuan Google Search grounding
    v = ss.ver
    title = st.text_input("Judul", script.get("judul", ""), key=f"t{v}")
    edited = []
    for i, sc in enumerate(script["scenes"]):
        with st.container(border=True):
            label = "Scene 1 · HOOK" if i == 0 else f"Scene {i + 1}"
            narasi = st.text_area(label, sc.get("narasi", ""), key=f"n{v}_{i}", height=90)
            hl = st.text_input("Kata kunci kuning (pisahkan dengan koma)",
                               ", ".join(sc.get("highlight", [])), key=f"h{v}_{i}")
            hl = [h.strip() for h in hl.split(",") if h.strip()]
            if is_topic:
                kws = st.text_input("Keyword klip (Inggris, pisahkan dengan koma)",
                                    ", ".join(sc.get("keywords", [])), key=f"k{v}_{i}")
                vp = st.text_input("Adegan AI Video (cadangan)", sc.get("video_prompt", ""),
                                   key=f"v{v}_{i}") if use_ai else sc.get("video_prompt", "")
                item = {"narasi": narasi, "video_prompt": vp, "highlight": hl,
                        "keywords": [k.strip() for k in kws.split(",") if k.strip()]}
                card = ss.get("sources", {}).get("cards", {}).get(i)
                if card:
                    with st.expander(f"🗂️ Kartu sumber: {card['situs']}", expanded=False):
                        if card.get("koreksi"):
                            st.warning(f"Saran koreksi narasi: {card['koreksi']}")
                        on = st.checkbox("Pakai kartu ini sebagai visual scene", True, key=f"c{v}_{i}")
                        cj = st.text_input("Judul kartu", card.get("judul", ""), key=f"cj{v}_{i}")
                        cp = st.text_area("Isi kartu", card["poin"], key=f"cp{v}_{i}", height=80)
                        ch = st.text_input("Frasa yang di-highlight (harus ada di isi)",
                                           card.get("highlight", ""), key=f"ch{v}_{i}")
                        st.caption(f"[Buka sumber]({card['url']})")
                    if on:
                        item["kartu"] = {"judul": cj, "poin": cp, "situs": card["situs"],
                                         "highlight": ch if ch in cp else ""}
                edited.append(item)
            else:
                c1, c2 = st.columns(2)
                vp = c1.text_input("Gerakan AI Video (Inggris)", sc.get("video_prompt", ""),
                                   key=f"v{v}_{i}")
                kw = c2.text_input("Keyword B-roll (Inggris)", sc.get("broll_keyword", ""),
                                   key=f"k{v}_{i}")
                edited.append({"narasi": narasi, "video_prompt": vp, "broll_keyword": kw,
                               "highlight": hl})

    total_words = sum(len(s["narasi"].split()) for s in edited)
    st.caption(f"Perkiraan durasi narasi: ±{int(total_words / 2.3)} detik")
    if is_topic and use_ai:
        worst = max_ai * 9 * PRICE_PER_SEC_USD
        st.info(f"Biaya AI Video maksimal ±US${worst:.2f} (±Rp{worst * USD_TO_IDR:,.0f}), "
                "hanya jika klip stok tidak ditemukan.", icon="💰")
    elif not is_topic and visual_mode != "free":
        cost = estimate_ai_cost(edited, visual_mode)
        st.info(f"Perkiraan biaya AI Video: ±US${cost:.2f} (±Rp{cost * USD_TO_IDR:,.0f}). "
                "Render ulang dengan gerakan yang sama tidak dikenai biaya lagi.", icon="💰")

    # ------------------------------------------------------------------ langkah 2: render
    if st.button("🎞️ 2. Render video", type="primary"):
        workdir = os.path.join(ss.workdir, str(int(time.time())))
        os.makedirs(workdir, exist_ok=True)
        music_path = ""
        if music:
            music_path = os.path.join(workdir, "music" + os.path.splitext(music.name)[1])
            with open(music_path, "wb") as f:
                f.write(music.getvalue())
        common = dict(
            scenes=edited, size=FORMATS[fmt]["size"], workdir=workdir,
            voice=VOICES[voice_label], gemini_key=gemini_key, pexels_key=pexels_key,
            ai_cache_dir=os.path.join(ss.workdir, "ai_cache"), subtitles=subtitles,
            music_path=music_path, sub_style=sub_style,
        )
        bar = st.progress(0.0, "Menyiapkan...")
        common["progress"] = lambda p, msg: bar.progress(min(p, 1.0), msg)
        try:
            if is_topic:
                ss.result = build_topic_video(title=title, use_nasa=use_nasa,
                                              max_ai_clips=max_ai, **common)
            else:
                img_path = os.path.join(workdir, "input_image")
                with open(img_path, "wb") as f:
                    f.write(ss.image_bytes)
                ss.result = build_video(image_path=img_path, visual_mode=visual_mode, **common)
            ss.result["title"] = title
        except Exception as e:
            st.error(f"Render gagal: {e}")

# ------------------------------------------------------------------ hasil
result = ss.get("result")
if result and script:
    st.subheader("✅ Video siap")
    for w in result["warnings"]:
        st.warning(w)
    with open(result["video"], "rb") as f:
        data = f.read()
    st.video(data)
    st.download_button("⬇️ Download MP4", data, file_name="video.mp4", mime="video/mp4")

    st.subheader("Teks untuk upload")
    caption = f"{result.get('title', '')}\n\n{script.get('caption', '')}\n\n" + " ".join(
        script.get("hashtags", [])
    )
    if result["credits"]:
        caption += "\n\nSumber video:\n" + "\n".join(result["credits"])
    st.code(caption, language=None)
    if any("NASA" in c for c in result["credits"]):
        st.caption("Klip NASA: jangan pakai logo NASA di thumbnail/judul dan jangan mengesankan "
                   "video ini dibuat atau didukung NASA.")
