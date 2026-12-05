# 🎬 AI Video Maker

Upload satu gambar → AI menganalisis → menulis naskah sesuai niche → suara narator →
B-roll dari Pexels → subtitle → video MP4 siap unggah (Shorts 9:16 atau Long 16:9).

## Alur

1. **Upload gambar**, pilih niche (Produk, Wisata, Kuliner, Fakta Hewan) dan format.
2. **Analisis & naskah**: Gemini atau Claude membaca gambar dan menulis naskah per scene (hook → isi → ajakan).
3. **Edit naskah** langsung di aplikasi.
4. **Render**: suara (edge-tts), B-roll Pexels untuk scene tengah, gambar Anda dengan efek zoom/geser untuk scene pertama & terakhir, subtitle otomatis, musik latar opsional.
5. **Download MP4** + caption, hashtag, dan kredit B-roll siap salin.

## Mode Topik (tanpa gambar)

Ketik topik, misalnya *"Mengapa bumi berputar?"*. AI menulis naskah per scene (±8 detik
untuk Shorts, ±12 detik untuk long video) beserta keyword visual. Untuk tiap scene,
aplikasi mencari klip yang cocok secara berurutan:

1. **NASA Image & Video Library**: gratis, tanpa API key, sangat cocok untuk sains & luar angkasa
2. **Pexels**: klip stok umum (butuh `PEXELS_API_KEY`)
3. **AI Video** (opsional, berbayar, jumlahnya dibatasi): dibuat dari deskripsi adegan
4. Kartu judul, jika semua sumber tidak menemukan apa pun

Klip dipotong otomatis sesuai panjang narasi; bagian pembuka klip NASA (logo/judul) dilewati.
Klip landscape di video Shorts ditampilkan utuh dengan latar blur. Daftar sumber video
otomatis ditambahkan ke caption.

### Kartu sumber (cek fakta)

Jika "Kartu sumber" aktif (butuh `GEMINI_API_KEY`), setelah naskah jadi AI mencari sumber
nyata lewat Google Search untuk 2 klaim penting (Shorts) atau 4 klaim (long video).
Scene itu lalu memakai kartu beranimasi: kartu muncul → frasa penting di-highlight kuning →
kamera zoom ke highlight. Isi kartu adalah ringkasan AI, bukan salinan artikel.
Kartu yang situsnya tidak benar-benar muncul di hasil pencarian otomatis dibuang. Jika
sumber menunjukkan narasi keliru, aplikasi menampilkan saran koreksi.
Google Search di Gemini API gratis 5.000 pencarian/bulan, setelah itu berbayar.

### Subtitle gaya viral

Frasa pendek huruf kapital dengan kata kunci berwarna kuning, plus teks kecil kalimat lengkap
di bawahnya. Kata kunci dipilih AI per scene dan bisa diedit. Gaya "Sederhana" tetap tersedia.

Catatan NASA: materi NASA umumnya bebas dipakai, tapi jangan memakai logo NASA atau
mengesankan video Anda dibuat/didukung NASA. Sebagian kecil materi milik pihak ketiga;
cek halaman sumbernya jika ragu.

## Mode Gambar: tiga pilihan visual

| Mode | Hasil | Biaya |
|---|---|---|
| **AI Video (semua scene)** | Gambar Anda dianimasikan AI jadi video sungguhan di setiap scene, dengan gerakan berbeda tiap scene | ±US$0,07/detik (Gemini Omni 1.2 Flash, 720p) |
| **AI Video pembuka & penutup + B-roll** | Klip AI di hook & penutup, klip stok Pexels di tengah | Lebih hemat |
| **Gambar bergerak + B-roll** | Efek kamera zoom/geser + klip Pexels | Gratis |

AI Video butuh billing aktif di akun Gemini API (tidak ada kuota gratis untuk video).
Klip yang sudah dibuat disimpan selama sesi, jadi render ulang setelah mengedit narasi
tidak membayar lagi selama kolom "Gerakan AI Video" tidak diubah.

**Penting:** saat mengunggah ke YouTube, centang label konten sintetis/diubah ("altered or
synthetic content") karena videonya dibuat AI. Video Gemini juga berisi watermark SynthID.

## Struktur

```
app.py               UI Streamlit
core/prompts.py      template prompt per niche & format (tambah niche di sini)
core/llm.py          analisis gambar + naskah (Gemini / Claude)
core/tts.py          suara Bahasa Indonesia (edge-tts)
core/i2v.py          gambar/teks → video AI (Gemini Omni Flash)
core/nasa.py         cari & unduh video NASA
core/sources.py      cari sumber nyata (Gemini + Google Search)
core/cards.py        kartu sumber beranimasi
core/broll.py        cari & unduh video Pexels
core/renderer.py     render dengan FFmpeg (hemat RAM)
core/pipeline.py     menyatukan semua langkah
```

## API key yang dibutuhkan

| Key | Wajib? | Ambil di |
|---|---|---|
| `GEMINI_API_KEY` | Ya (atau Claude) | https://aistudio.google.com/apikey |
| `ANTHROPIC_API_KEY` | Opsional | https://console.anthropic.com |
| `PEXELS_API_KEY` | Opsional (untuk B-roll) | https://www.pexels.com/api/ |

## Jalankan di komputer

```bash
# butuh Python 3.10+ dan ffmpeg terpasang
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml   # lalu isi key
streamlit run app.py
```

## Deploy gratis (GitHub + Streamlit Community Cloud)

1. Buat repo baru di GitHub, upload semua file ini (**kecuali** `secrets.toml`).
2. Buka https://share.streamlit.io → **Create app** → pilih repo, branch, dan `app.py`.
3. Di **Advanced settings → Secrets**, tempel isi `secrets.toml.example` yang sudah diisi key.
4. Deploy. `packages.txt` otomatis memasang ffmpeg dan font.

## Catatan

- Resource Streamlit Cloud gratis kecil. Shorts 30–60 detik aman; long video mulailah dari 3 menit.
- Jika model AI default sudah tidak tersedia, ganti nama model di sidebar atau lewat `GEMINI_MODEL` / `CLAUDE_MODEL` di secrets.
- Musik latar: gunakan musik bebas royalti (misalnya YouTube Audio Library) agar aman dari klaim hak cipta.
- Kredit B-roll Pexels tidak wajib, tapi dianjurkan; aplikasi sudah menyiapkannya di teks caption.
- Ingin font sendiri? Taruh file `assets/font.ttf`.
