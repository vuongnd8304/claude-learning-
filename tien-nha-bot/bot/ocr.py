import asyncio
import json
import logging

from google import genai
from google.genai import types

log = logging.getLogger(__name__)

PROMPT = (
    'Đây là ảnh hoá đơn hoặc biên lai. Trả về JSON dạng {"total": N}, trong đó N là số tiền '
    "phải trả cuối cùng tính bằng đồng Việt Nam, viết dạng số nguyên (không dấu chấm, không đơn vị). "
    'Nếu ảnh không phải hoá đơn hoặc không đọc được tổng tiền thì trả {"total": null}.'
)


async def read_total(image: bytes, api_key: str, model: str) -> int | None:
    """Tổng tiền đọc từ ảnh hoá đơn; mọi lỗi (mạng, hết lượt, ảnh lạ) -> None để người dùng tự gõ."""
    if not api_key:
        return None
    try:
        client = genai.Client(api_key=api_key)
        resp = await asyncio.wait_for(
            client.aio.models.generate_content(
                model=model,
                contents=[types.Part.from_bytes(data=image, mime_type="image/jpeg"), PROMPT],
                config=types.GenerateContentConfig(response_mime_type="application/json"),
            ),
            timeout=30,
        )
        total = json.loads(resp.text)["total"]
    except Exception:
        log.warning("Gemini không đọc được hoá đơn", exc_info=True)
        return None
    if isinstance(total, bool) or not isinstance(total, (int, float)) or total <= 0:
        return None
    return int(total)
