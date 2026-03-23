"""
Ultimate Supremus Guard — веб-хук версия для Render.
"""

import asyncio
import json
import logging
import os
import sys
from flask import Flask, request, jsonify

from telegram import Update
from telegram.ext import Application, CommandHandler, ConversationHandler

from config import config
from database import db
from handlers import moderation_handler_entry, socrates_handler_entry, get_archive_handlers
from admin_archive import get_admin_handlers

# Настройка логирования
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("bot.log", encoding="utf-8"),
    ]
)
logger = logging.getLogger(__name__)

# Flask приложение
app = Flask(__name__)

# Глобальная переменная для Application
application = None

# Получение порта из переменной окружения (Render задаёт PORT)
PORT = int(os.environ.get("PORT", 5000))
# Внешний URL сервиса (Render подставляет RENDER_EXTERNAL_URL)
RENDER_EXTERNAL_URL = os.environ.get("RENDER_EXTERNAL_URL", "http://localhost:5000")
WEBHOOK_URL = f"{RENDER_EXTERNAL_URL}/webhook"


async def post_init(app: Application):
    """Инициализация базы данных при старте."""
    logger.info("🚀 Инициализация Ultimate Supremus Guard...")
    await db.init()
    logger.info("✅ База данных готова")
    logger.info(f"👥 Администраторы: {config.admin_ids}")
    logger.info(f"🛡️ Модерация чатов: {config.moderation_chat_ids or 'все группы'}")
    logger.info(f"🧠 Сократ: {'вкл' if config.socrates_enabled else 'выкл'}")


async def cmd_reload(update, context):
    """Перезагрузка конфигурации."""
    if not await db.is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ Только для администраторов")
        return
    
    if config.reload_moderation_words():
        await update.message.reply_text(
            f"✅ Конфигурация перезагружена!\n"
            f"• Запрещённых слов: {len(config.banned_words)}\n"
            f"• Триггеров силы: {len(config.strength_triggers)}"
        )
    else:
        await update.message.reply_text("❌ Ошибка перезагрузки")


async def cmd_status(update, context):
    """Статус бота."""
    if not await db.is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ Только для администраторов")
        return
    
    topics = await db.get_all_topics()
    total_files = await db.get_total_files()
    
    text = (
        f"📊 <b>Статус Ultimate Supremus Guard</b>\n\n"
        f"<b>Модерация:</b>\n"
        f"• Запрещённых слов: {len(config.banned_words)}\n"
        f"• Уведомления: {'✅' if config.send_delete_notification else '❌'}\n"
        f"• Чаты: {', '.join(map(str, config.moderation_chat_ids)) or 'все'}\n\n"
        f"<b>Сократ:</b>\n"
        f"• Статус: {'✅' if config.socrates_enabled else '❌'}\n"
        f"• Триггеров: {len(config.strength_triggers)}\n\n"
        f"<b>Архив:</b>\n"
        f"• Тем: {len(topics)}\n"
        f"• Файлов: {total_files}\n"
        f"• Админов: {len(config.admin_ids)}"
    )
    
    await update.message.reply_text(text, parse_mode="HTML")


def setup_application():
    """Настройка и возврат Application."""
    # Создаём приложение
    app_instance = Application.builder().token(config.bot_token).post_init(post_init).build()
    
    # Группа 0: Модерация
    app_instance.add_handler(moderation_handler_entry, group=0)
    
    # Группа 1: Сократ
    app_instance.add_handler(socrates_handler_entry, group=1)
    
    # Группа 2: Архив (обычные обработчики)
    for handler in get_archive_handlers():
        app_instance.add_handler(handler, group=2)
    
    # Админские обработчики
    admin_handlers = get_admin_handlers()
    for handler in admin_handlers:
        if isinstance(handler, ConversationHandler):
            app_instance.add_handler(handler)
        else:
            app_instance.add_handler(handler, group=2)
    
    # Глобальные команды
    app_instance.add_handler(CommandHandler("reload", cmd_reload), group=2)
    app_instance.add_handler(CommandHandler("status", cmd_status), group=2)
    
    return app_instance


# === Flask эндпоинты ===

@app.route("/", methods=["GET"])
def health():
    """Healthcheck для UptimeRobot."""
    return jsonify({"status": "ok"}), 200


@app.route("/webhook", methods=["POST"])
async def webhook():
    """Эндпоинт для получения обновлений от Telegram."""
    global application
    if application is None:
        logger.error("Application not initialized")
        return jsonify({"error": "Application not ready"}), 500
    
    # Получаем JSON из запроса
    data = request.get_json(force=True)
    if not data:
        return jsonify({"error": "No JSON"}), 400
    
    try:
        # Создаём объект Update
        update = Update.de_json(data, application.bot)
        # Обрабатываем обновление асинхронно
        await application.process_update(update)
        return jsonify({"ok": True}), 200
    except Exception as e:
        logger.error(f"Ошибка обработки обновления: {e}", exc_info=True)
        return jsonify({"error": "Internal error"}), 500


async def set_webhook():
    """Установка веб-хука при старте."""
    global application
    await application.initialize()
    await application.bot.set_webhook(WEBHOOK_URL)
    logger.info(f"✅ Веб-хук установлен: {WEBHOOK_URL}")


def run():
    """Запуск приложения."""
    global application
    application = setup_application()
    
    # Создаём event loop для асинхронных операций
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    
    # Инициализируем и устанавливаем веб-хук
    loop.run_until_complete(set_webhook())
    
    # Запускаем Flask сервер
    logger.info(f"🚀 Запуск Flask сервера на порту {PORT}")
    app.run(host="0.0.0.0", port=PORT)


if __name__ == "__main__":
    run()
