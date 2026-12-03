import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Config:
    bot_token: str
    gemini_api_key: str
    group_id: int  # 0 = chưa đặt
    admin_id: int  # 0 = chưa đặt
    gemini_model: str
    data_dir: Path
    chores_sheet_url: str  # link Google Sheet lịch việc nhà; trống = tắt báo lịch


def load_config() -> Config:
    load_dotenv(ROOT / ".env")
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit("Thiếu BOT_TOKEN trong .env")
    data_dir = Path(os.getenv("DATA_DIR") or ROOT / "data")
    (data_dir / "photos").mkdir(parents=True, exist_ok=True)
    return Config(
        bot_token=token,
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        group_id=int(os.getenv("GROUP_ID") or 0),
        admin_id=int(os.getenv("ADMIN_ID") or 0),
        # Thử lần lượt; model đầu lỗi/quá tải thì dùng model sau. Xem tên model hợp lệ trong Google AI Studio.
        gemini_model=os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite,gemini-3.8-flash",
        data_dir=data_dir,
        chores_sheet_url=os.getenv("CHORES_SHEET_URL", "").strip(),
    )
