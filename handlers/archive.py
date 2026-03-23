"""
Архив файлов. Работает в личных сообщениях и группах (group=2).
"""

import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, CommandHandler, CallbackQueryHandler

from config import config
from database import db

logger = logging.getLogger(__name__)


# === Вспомогательные функции ===

def main_menu_keyboard(is_admin: bool = False):
    buttons = [[InlineKeyboardButton("📁 Каталог файлов", callback_data="catalog")]]
    if is_admin:
        buttons.append([InlineKeyboardButton("⚙️ Админ-панель", callback_data="admin_panel")])
    return InlineKeyboardMarkup(buttons)


def topics_keyboard(topics: list):
    buttons = []
    for topic in topics:
        buttons.append([InlineKeyboardButton(f"📂 {topic['display_name']}", callback_data=f"topic_{topic['id']}")])
    buttons.append([InlineKeyboardButton("🔙 Назад", callback_data="main_menu")])
    return InlineKeyboardMarkup(buttons)


def files_keyboard(files: list, topic_id: int):
    buttons = []
    for file in files:
        emoji = "📄" if file['file_type'] == 'document' else "🖼" if file['file_type'] == 'photo' else "🎥"
        buttons.append([InlineKeyboardButton(f"{emoji} {file['file_name']}", callback_data=f"file_{file['id']}")])
    buttons.append([InlineKeyboardButton("🔙 К темам", callback_data="catalog")])
    return InlineKeyboardMarkup(buttons)


# === Обработчики ===

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда /start — точка входа."""
    is_admin = await db.is_admin(update.effective_user.id)
    
    welcome = await db.get_setting(
        "welcome_message",
        "👋 Добро пожаловать в архив Supremus!\n\nЗдесь вы можете найти и скачать материалы."
    )
    
    await update.message.reply_text(welcome, reply_markup=main_menu_keyboard(is_admin))


async def main_menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Главное меню."""
    query = update.callback_query
    await query.answer()
    
    is_admin = await db.is_admin(update.effective_user.id)
    await query.edit_message_text(
        "🏠 Главное меню\nВыберите действие:",
        reply_markup=main_menu_keyboard(is_admin)
    )


async def catalog_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показать каталог тем."""
    query = update.callback_query
    await query.answer()
    
    topics = await db.get_all_topics()
    
    if not topics:
        await query.edit_message_text(
            "📂 Каталог пока пуст.\nАдминистратор скоро добавит материалы.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Назад", callback_data="main_menu")]])
        )
    else:
        await query.edit_message_text(
            "📁 Выберите тему:",
            reply_markup=topics_keyboard(topics)
        )


async def topic_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показать файлы темы."""
    query = update.callback_query
    await query.answer()
    
    topic_id = int(query.data.split("_")[1])
    topic = await db.get_topic(topic_id)
    files = await db.get_files_by_topic(topic_id)
    
    if not topic:
        await query.edit_message_text("❌ Тема не найдена")
        return
    
    if not files:
        await query.edit_message_text(
            f"📂 Тема: {topic['display_name']}\n\nВ этой теме пока нет файлов.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 К темам", callback_data="catalog")]])
        )
    else:
        await query.edit_message_text(
            f"📂 Тема: {topic['display_name']}\n📄 Файлов: {len(files)}\n\nВыберите файл:",
            reply_markup=files_keyboard(files, topic_id)
        )


async def file_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отправить файл пользователю."""
    query = update.callback_query
    await query.answer()
    
    file_id = int(query.data.split("_")[1])
    file_data = await db.get_file(file_id)
    
    if not file_data:
        await query.answer("❌ Файл не найден", show_alert=True)
        return
    
    try:
        if file_data['file_type'] == 'photo':
            await update.effective_chat.send_photo(
                photo=file_data['telegram_file_id'],
                caption=f"📷 {file_data['file_name']}"
            )
        elif file_data['file_type'] == 'video':
            await update.effective_chat.send_video(
                video=file_data['telegram_file_id'],
                caption=f"🎥 {file_data['file_name']}"
            )
        else:
            await update.effective_chat.send_document(
                document=file_data['telegram_file_id'],
                caption=f"📄 {file_data['file_name']}"
            )
        
        await query.answer("✅ Файл отправлен!")
        
    except Exception as e:
        logger.error(f"Ошибка отправки файла: {e}")
        await query.answer("❌ Ошибка при отправке файла", show_alert=True)


# === Команда /get для групп ===

async def cmd_get(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда /get <file_id> — получить файл по ID в группе."""
    if not context.args:
        await update.message.reply_text("Использование: /get <id_файла>")
        return
    
    try:
        file_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ ID файла должен быть числом")
        return
    
    file_data = await db.get_file(file_id)
    
    if not file_data:
        await update.message.reply_text("❌ Файл не найден")
        return
    
    try:
        if file_data['file_type'] == 'photo':
            await update.message.reply_photo(photo=file_data['telegram_file_id'])
        elif file_data['file_type'] == 'video':
            await update.message.reply_video(video=file_data['telegram_file_id'])
        else:
            await update.message.reply_document(document=file_data['telegram_file_id'])
    except Exception as e:
        logger.error(f"Ошибка: {e}")
        await update.message.reply_text("❌ Не удалось отправить файл")


# === Регистрация обработчиков ===

def get_archive_handlers():
    """Возвращает все обработчики архива."""
    return [
        CommandHandler("start", cmd_start),
        CallbackQueryHandler(main_menu_callback, pattern="^main_menu$"),
        CallbackQueryHandler(catalog_callback, pattern="^catalog$"),
        CallbackQueryHandler(topic_callback, pattern="^topic_\\d+$"),
        CallbackQueryHandler(file_callback, pattern="^file_\\d+$"),
        CommandHandler("get", cmd_get),
    ]