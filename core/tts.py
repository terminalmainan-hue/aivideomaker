"""Text-to-speech Bahasa Indonesia dengan edge-tts (gratis, tanpa API key)."""
import asyncio
import subprocess

VOICES = {
    "Gadis (perempuan)": "id-ID-GadisNeural",
    "Ardi (laki-laki)": "id-ID-ArdiNeural",
}


async def _save(text: str, voice: str, out_path: str, rate: str):
    import edge_tts

    await edge_tts.Communicate(text, voice, rate=rate).save(out_path)


def synthesize(text: str, voice: str, out_path: str, rate: str = "+5%") -> str:
    asyncio.run(_save(text, voice, out_path, rate))
    return out_path


def media_duration(path: str) -> float:
    out = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=nw=1:nk=1", path,
        ],
        capture_output=True, text=True, check=True,
    )
    return float(out.stdout.strip())
