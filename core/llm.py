"""Analisis gambar + pembuatan naskah lewat Gemini atau Claude."""
import base64
import io
import json
import re

from PIL import Image

DEFAULT_MODELS = {
    "Gemini": "gemini-flash-latest",
    "Claude": "claude-sonnet-5-5",
}


def prepare_image(raw: bytes, max_side: int = 1600) -> bytes:
    """Ubah gambar apa pun (png/webp/jpg) jadi JPEG kecil agar hemat token."""
    img = Image.open(io.BytesIO(raw))
    img = img.convert("RGB")
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    return buf.getvalue()


def _parse_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("AI tidak mengembalikan JSON. Coba lagi.")
    data = json.loads(text[start : end + 1])
    if not data.get("scenes"):
        raise ValueError("Naskah dari AI tidak berisi scene. Coba lagi.")
    return data


def _call_gemini(image_jpg, prompt: str, api_key: str, model: str) -> str:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    contents = [prompt]
    if image_jpg:
        contents.insert(0, types.Part.from_bytes(data=image_jpg, mime_type="image/jpeg"))
    resp = client.models.generate_content(
        model=model,
        contents=contents,
        config=types.GenerateContentConfig(
            response_mime_type="application/json", temperature=0.8
        ),
    )
    return resp.text


def _call_claude(image_jpg, prompt: str, api_key: str, model: str) -> str:
    import anthropic

    client = anthropic.Anthropic(api_key=api_key)
    content = [{"type": "text", "text": prompt}]
    if image_jpg:
        content.insert(0, {
            "type": "image",
            "source": {"type": "base64", "media_type": "image/jpeg",
                       "data": base64.b64encode(image_jpg).decode()},
        })
    msg = client.messages.create(
        model=model, max_tokens=4096, messages=[{"role": "user", "content": content}]
    )
    return "".join(b.text for b in msg.content if b.type == "text")


def generate_script(image_raw: bytes, prompt: str, provider: str, api_key: str, model: str) -> dict:
    image_jpg = prepare_image(image_raw) if image_raw else None  # None = Mode Topik
    model = model or DEFAULT_MODELS[provider]
    if provider == "Gemini":
        text = _call_gemini(image_jpg, prompt, api_key, model)
    else:
        text = _call_claude(image_jpg, prompt, api_key, model)
    return _parse_json(text)
