import logging
from datetime import time
from warnings import filterwarnings

from telegram import Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, filters
from telegram.warnings import PTBUserWarning

from .chi import build_chi_handlers
from .common import FLOW_BUTTON, owner_guard, stale_button
from .config import Config, load_config
from .dates import VN
from .db import Db
from .tra import build_tra_handler
from .views import cmd_baocao, cmd_id, cmd_join, cmd_sodu, cmd_start, job_backup


def group_filter(cfg: Config) -> filters.BaseFilter:
    # GROUP_ID chưa đặt (0) -> không khớp chat nào, chỉ /id chạy để lấy id.
    return filters.Chat(chat_id=cfg.group_id or None)


def main() -> None:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)  # không log từng lượt polling
    cfg = load_config()
    app = Application.builder().token(cfg.bot_token).build()
    app.bot_data.update(cfg=cfg, db=Db(cfg.data_dir / "bot.db"))
    grp = group_filter(cfg)
    # Luồng theo dõi theo từng người (per_user), không theo từng tin: cố ý, bỏ cảnh báo per_message.
    filterwarnings("ignore", message=".*per_message.*", category=PTBUserWarning)

    app.add_handler(CallbackQueryHandler(owner_guard, pattern=FLOW_BUTTON), group=-1)
    app.add_handlers([
        CommandHandler("id", cmd_id),
        CommandHandler("start", cmd_start, filters.ChatType.PRIVATE & filters.User(user_id=cfg.admin_id or None)),
        CommandHandler("join", cmd_join, grp),
        CommandHandler("sodu", cmd_sodu, grp),
        CommandHandler("baocao", cmd_baocao, grp),
        *build_chi_handlers(grp),
        build_tra_handler(grp),
        CallbackQueryHandler(stale_button, pattern=FLOW_BUTTON),  # phải đứng cuối group 0
    ])
    if cfg.admin_id:
        # PTB >= 20: days 0 = Chủ nhật
        app.job_queue.run_daily(job_backup, time=time(21, 0, tzinfo=VN), days=(0,))
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
