import asyncio
import logging
import signal
from datetime import time
from warnings import filterwarnings

from telegram import BotCommand, BotCommandScopeChat, Update
from telegram.error import TelegramError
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

log = logging.getLogger(__name__)

# Gợi ý hiện khi gõ "/" (gõ /ti -> /timkiem). Thêm lệnh mới thì thêm vào đây.
COMMANDS = [
    ("chi", "Ghi khoản chi · nhanh: /chi 160k an @a @b"),
    ("tra", "Ghi trả nợ"),
    ("sodu", "Xem số dư tháng (vd: /sodu 11)"),
    ("baocao", "Xuất file Excel tháng"),
    ("xoa", "Chọn khoản để xoá"),
    ("timkiem", "Xem các khoản đã ghi (vd: /timkiem 11 chi)"),
    ("lich", "Lịch việc nhà hôm nay (/lich mai: ngày mai)"),
    ("join", "Đăng ký vào sổ (gõ trong nhóm)"),
    ("huy", "Huỷ thao tác đang làm"),
]
ADMIN_COMMANDS = [
    ("xoathang", "Admin: xoá hết một tháng"),
    ("nhatky", "Admin: nhật ký hoạt động"),
]


async def set_commands(app: Application) -> None:
    """Cài gợi ý lệnh mỗi lần khởi động; admin thấy thêm lệnh quản trị trong chat riêng."""
    cfg = app.bot_data["cfg"]
    try:
        await app.bot.set_my_commands([BotCommand(c, d) for c, d in COMMANDS])
        if cfg.admin_id:
            await app.bot.set_my_commands([BotCommand(c, d) for c, d in COMMANDS + ADMIN_COMMANDS],
                                          scope=BotCommandScopeChat(cfg.admin_id))
    except TelegramError:
        log.warning("Không cài được gợi ý lệnh, bot vẫn chạy bình thường", exc_info=True)


def group_filter(cfg: Config) -> filters.BaseFilter:
    # GROUP_ID chưa đặt (0) -> không khớp chat nào, chỉ /id chạy để lấy id.
    return filters.Chat(chat_id=cfg.group_id or None)


def main() -> None:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)  # không log từng lượt polling
    cfg = load_config()
    app = Application.builder().token(cfg.bot_token).post_init(set_commands).build()
    app.bot_data.update(cfg=cfg, db=Db(cfg.db_target))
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
    if cfg.webhook_url:
        asyncio.run(run_webhook(app, cfg))  # Render: Telegram gửi tin tới địa chỉ web của bot
    else:
        app.run_polling(allowed_updates=Update.ALL_TYPES)  # trên máy: bot tự hỏi Telegram (tự huỷ webhook cũ)


async def run_webhook(app: Application, cfg: Config) -> None:
    """Máy chủ web nhỏ: POST /telegram nhận tin từ Telegram; GET / trả "ok" cho cron-job.org ping giữ bot thức."""
    import json

    from tornado.httpserver import HTTPServer
    from tornado.web import Application as WebApp, RequestHandler

    class Health(RequestHandler):
        def get(self) -> None:
            self.write("ok")

        def head(self) -> None:
            pass

    class Hook(RequestHandler):
        async def post(self) -> None:
            if self.request.headers.get("X-Telegram-Bot-Api-Secret-Token") != cfg.webhook_secret:
                self.set_status(403)
                return
            await app.update_queue.put(Update.de_json(json.loads(self.request.body), app.bot))

    server = HTTPServer(WebApp([(r"/", Health), (r"/telegram", Hook)]))
    server.listen(cfg.port, address="0.0.0.0")  # mở cổng ngay để Render thấy dịch vụ đã chạy
    stop = asyncio.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):  # Render gửi SIGTERM khi dừng/triển khai lại
        try:
            asyncio.get_running_loop().add_signal_handler(sig, stop.set)
        except NotImplementedError:
            pass  # Windows không hỗ trợ; chỉ chạy webhook trên Linux
    async with app:
        await set_commands(app)
        await app.bot.set_webhook(f"{cfg.webhook_url}/telegram", secret_token=cfg.webhook_secret,
                                  allowed_updates=Update.ALL_TYPES)
        await app.start()  # chạy cả các việc hẹn giờ (6h, 23h, sao lưu Chủ nhật)
        log.info("Bot chạy kiểu webhook tại %s (cổng %s)", cfg.webhook_url, cfg.port)
        await stop.wait()
        await app.stop()
    server.stop()


if __name__ == "__main__":
    main()
