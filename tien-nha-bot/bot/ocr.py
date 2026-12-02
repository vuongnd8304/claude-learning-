import asyncio
import json
import logging

from google import genai
from google.genai import types

from .money import parse_amount

log = logging.getLogger(__name__)

PROMPT = (
    'Đây là ảnh hoá đơn hoặc biên lai. Trả về JSON dạng {"total": N}, trong đó N là số tiền '
    "phải trả cuối cùng tính bằng đồng Việt Nam, viết dạng số nguyên (không dấu chấm, không đơn vị). "
    'Nếu ảnh không phải hoá đơn hoặc không đọc được tổng tiền thì trả {"total": null}.'
)
TIMEOUT_PER_MODEL = 20  # giây


async def read_total(image: bytes, api_key: str, models: str) -> int | None:
    """Tổng tiền đọc từ ảnh hoá đơn; mọi lỗi (mạng, hết lượt, ảnh lạ) -> None để người dùng tự gõ.

    `models`: một hoặc nhiều tên model cách nhau bởi dấu phẩy; model lỗi/quá tải thì thử model kế tiếp."""
    if not api_key:
        return None
    client = genai.Client(api_key=api_key)
    for model in [m.strip() for m in models.split(",") if m.strip()]:
        try:
            resp = await asyncio.wait_for(
                client.aio.models.generate_content(
                    model=model,
                    contents=[types.Part.from_bytes(data=image, mime_type="image/jpeg"), PROMPT],
                    config=types.GenerateContentConfig(response_mime_type="application/json"),
                ),
                timeout=TIMEOUT_PER_MODEL,
            )
            total = json.loads(resp.text).get("total")
        except Exception as e:
            log.warning("Gemini %s lỗi: %s: %s", model, type(e).__name__, str(e)[:300])
            continue
        if isinstance(total, str):  # phòng khi model trả "160.000"
            total = parse_amount(total)
        if isinstance(total, bool) or not isinstance(total, (int, float)) or total <= 0:
            log.info("Gemini %s không thấy tổng tiền trong ảnh: %r", model, resp.text[:200])
            return None  # ảnh không phải hoá đơn: model khác cũng vậy, khỏi thử tiếp
        return int(total)
    return None
