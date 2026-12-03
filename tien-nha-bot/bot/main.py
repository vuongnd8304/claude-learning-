import logging
from datetime import time
from warnings import filterwarnings

from telegram import Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, filters
from telegram.warnings import PTBUserWarning

from .chi import build_chi_handlers
from .chores import cmd_lich, job_chores
from .common import FLOW_BUTTON, owner_guard, stale_button
from .config import Config, load_config
from .dates import VN
from .db import Db
from .search import build_search_handlers
from .tra import build_tra_handlers
from .views import (cmd_baocao, cmd_id, cmd_join, cmd_nhatky, cmd_sodu, cmd_start, cmd_xoathang, job_backup,
                    on_admin_button)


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

    private = filters.ChatType.PRIVATE
    app.add_handler(CallbackQueryHandler(owner_guard, pattern=FLOW_BUTTON), group=-1)
    app.add_handlers([
        CommandHandler("id", cmd_id),
        CommandHandler("join", cmd_join, grp),
        # /sodu, /baocao: trả lời ngay ở nơi gõ (nhóm hoặc chat riêng).
        CommandHandler("sodu", cmd_sodu, grp | private),
        CommandHandler("baocao", cmd_baocao, grp | private),
        CommandHandler("xoathang", cmd_xoathang, grp | private),  # chỉ admin, kiểm tra trong hàm
        CommandHandler("nhatky", cmd_nhatky, grp | private),  # chỉ admin, kiểm tra trong hàm
        CommandHandler("lich", cmd_lich, grp | private),
        CallbackQueryHandler(on_admin_button, pattern=r"^adm:"),
        *build_chi_handlers(grp),
        *build_tra_handlers(grp),
        *build_search_handlers(grp),
        CommandHandler("start", cmd_start, private),  # sau các luồng: /start chi|tra|timkiem đã được nhận ở trên
        CallbackQueryHandler(stale_button, pattern=FLOW_BUTTON),  # phải đứng cuối group 0
    ])
    if cfg.admin_id:
        # PTB >= 20: days 0 = Chủ nhật
        app.job_queue.run_daily(job_backup, time=time(21, 0, tzinfo=VN), days=(0,))
    if cfg.chores_sheet_url and cfg.group_id:
        app.job_queue.run_daily(job_chores, time=time(6, 0, tzinfo=VN), data=0)  # sáng: lịch hôm nay
        app.job_queue.run_daily(job_chores, time=time(23, 0, tzinfo=VN), data=1)  # tối: lịch ngày mai
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
