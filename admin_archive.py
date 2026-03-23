"""
Админ-панель управления архивом. Работает только в личных сообщениях.
"""

import logging
import os
from pathlib import Path
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ContextTypes, CommandHandler, CallbackQueryHandler,
    MessageHandler, filters, ConversationHandler
)

from config import config
from database import db

logger = logging.getLogger(__name__)

# Состояния ConversationHandler
WAITING_TOPIC_NAME = 1
WAITING_FILE = 2
WAITING_ADMIN_ID = 3
WAITING_WELCOME_MESSAGE = 4   # отдельное состояние для приветствия


# === Вспомогательные функции для клавиатур ===

def admin_panel_keyboard():
    buttons = [
        [InlineKeyboardButton("📁 Управление каталогом", callback_data="admin_catalog")],
        [InlineKeyboardButton("👥 Управление админами", callback_data="manage_admins")],
        [InlineKeyboardButton("📝 Приветственное сообщение", callback_data="edit_welcome")],
        [InlineKeyboardButton("📊 Статистика", callback_data="statistics")],
        [InlineKeyboardButton("🔙 Главное меню", callback_data="main_menu")],
    ]
    return InlineKeyboardMarkup(buttons)


def admin_topics_keyboard(topics: list):
    buttons = []
    for topic in topics:
        buttons.append([InlineKeyboardButton(f"📂 {topic['display_name']}", callback_data=f"admin_topic_{topic['id']}")])
    buttons.append([InlineKeyboardButton("➕ Добавить тему", callback_data="add_topic")])
    buttons.append([InlineKeyboardButton("🔙 Назад", callback_data="admin_panel")])
    return InlineKeyboardMarkup(buttons)


def admin_files_keyboard(files: list, topic_id: int):
    buttons = []
    for file in files:
        emoji = "📄" if file['file_type'] == 'document' else "🖼" if file['file_type'] == 'photo' else "🎥"
        buttons.append([InlineKeyboardButton(f"{emoji} {file['file_name']}", callback_data=f"admin_file_{file['id']}")])
    
    buttons.append([InlineKeyboardButton("➕ Добавить файл", callback_data=f"upload_file_{topic_id}")])
    buttons.append([InlineKeyboardButton("🗑 Удалить тему", callback_data=f"delete_topic_{topic_id}")])
    buttons.append([InlineKeyboardButton("🔙 К темам", callback_data="admin_catalog")])
    return InlineKeyboardMarkup(buttons)


def back_button(callback_data: str):
    return InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Назад", callback_data=callback_data)]])


def get_admins_keyboard(admins: list):
    """Формирует клавиатуру со списком администраторов."""
    buttons = []
    for admin in admins:
        user_id = admin['user_id']
        username = admin.get('username', '')
        label = f"👤 {user_id}" + (f" (@{username})" if username else "")
        buttons.append([InlineKeyboardButton(f"{label} ❌", callback_data=f"remove_admin_{user_id}")])
    buttons.append([InlineKeyboardButton("➕ Добавить админа", callback_data="add_admin")])
    buttons.append([InlineKeyboardButton("🔙 Назад", callback_data="admin_panel")])
    return InlineKeyboardMarkup(buttons)


# === Проверка админа ===

async def is_admin_check(update: Update) -> bool:
    """Проверка прав администратора."""
    user_id = update.effective_user.id
    is_admin = await db.is_admin(user_id)
    if not is_admin:
        if update.callback_query:
            await update.callback_query.answer("❌ Нет доступа", show_alert=True)
        else:
            await update.message.reply_text("❌ У вас нет доступа к панели администратора.")
    return is_admin


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отмена текущего диалога."""
    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.edit_message_text(
            "❌ Действие отменено",
            reply_markup=back_button("admin_panel")
        )
    else:
        await update.message.reply_text(
            "❌ Действие отменено",
            reply_markup=back_button("admin_panel")
        )
    return ConversationHandler.END


# === Обработчики ===

async def cmd_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда /admin."""
    if not await is_admin_check(update):
        return
    
    await update.message.reply_text(
        "⚙️ Панель администратора\n\nВыберите раздел:",
        reply_markup=admin_panel_keyboard()
    )


async def admin_panel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Главная админ-панель."""
    query = update.callback_query
    if not await is_admin_check(update):
        return
    
    await query.answer()
    await query.edit_message_text(
        "⚙️ Панель администратора\n\nВыберите раздел:",
        reply_markup=admin_panel_keyboard()
    )


async def admin_catalog(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Управление каталогом."""
    query = update.callback_query
    if not await is_admin_check(update):
        return
    
    await query.answer()
    topics = await db.get_all_topics()
    
    await query.edit_message_text(
        "📁 Управление каталогом\nВыберите тему или создайте новую:",
        reply_markup=admin_topics_keyboard(topics)
    )


async def add_topic_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начало добавления темы."""
    query = update.callback_query
    if not await is_admin_check(update):
        return
    
    await query.answer()
    await query.edit_message_text(
        "➕ Введите название новой темы:",
        reply_markup=back_button("admin_catalog")
    )
    return WAITING_TOPIC_NAME


async def add_topic_finish(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Завершение добавления темы."""
    name = update.message.text.strip()
    topic_id = await db.add_topic(name, name)
    
    await update.message.reply_text(
        f"✅ Тема '{name}' создана (ID: {topic_id})",
        reply_markup=back_button("admin_catalog")
    )
    return ConversationHandler.END


async def admin_topic_files(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Просмотр файлов темы."""
    query = update.callback_query
    if not await is_admin_check(update):
        return
    
    await query.answer()
    topic_id = int(query.data.split("_")[2])
    topic = await db.get_topic(topic_id)
    files = await db.get_files_by_topic(topic_id)
    
    await query.edit_message_text(
        f"📂 Тема: {topic['display_name']}\n📄 Файлов: {len(files)}",
        reply_markup=admin_files_keyboard(files, topic_id)
    )


async def upload_file_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начало загрузки файла."""
    query = update.callback_query
    if not await is_admin_check(update):
        return
    
    await query.answer()
    topic_id = int(query.data.split("_")[2])
    context.user_data['upload_topic_id'] = topic_id
    
    await query.edit_message_text(
        "📤 Отправьте файл (документ, фото или видео):",
        reply_markup=back_button(f"admin_topic_{topic_id}")
    )
    return WAITING_FILE


async def upload_file_finish(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Завершение загрузки файла."""
    topic_id = context.user_data.get('upload_topic_id')
    if not topic_id:
        await update.message.reply_text("❌ Ошибка: не указана тема")
        return ConversationHandler.END
    
    # Определяем тип файла
    if update.message.document:
        file_obj = update.message.document
        file_type = 'document'
        file_name = file_obj.file_name
        file_id = file_obj.file_id
    elif update.message.photo:
        file_obj = update.message.photo[-1]
        file_type = 'photo'
        file_name = f"photo_{file_obj.file_id}.jpg"
        file_id = file_obj.file_id
    elif update.message.video:
        file_obj = update.message.video
        file_type = 'video'
        file_name = file_obj.file_name or f"video_{file_obj.file_id}.mp4"
        file_id = file_obj.file_id
    else:
        await update.message.reply_text("❌ Пожалуйста, отправьте файл, фото или видео.")
        return WAITING_FILE
    
    # Скачиваем файл
    file = await context.bot.get_file(file_id)
    file_path = f"{config.files_dir}/topic_{topic_id}/{file_name}"
    
    await file.download_to_drive(file_path)
    
    # Сохраняем в БД
    await db.add_file(topic_id, file_name, file_path, file_type, file_id, update.effective_user.id)
    
    await update.message.reply_text(
        f"✅ Файл '{file_name}' загружен!",
        reply_markup=back_button(f"admin_topic_{topic_id}")
    )
    return ConversationHandler.END


async def delete_topic_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Подтверждение удаления темы."""
    query = update.callback_query
    if not await is_admin_check(update):
        return
    
    await query.answer()
    topic_id = int(query.data.split("_")[2])
    context.user_data['delete_topic_id'] = topic_id
    
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ Да, удалить", callback_data=f"confirm_delete_topic_{topic_id}")],
        [InlineKeyboardButton("❌ Нет", callback_data=f"admin_topic_{topic_id}")]
    ])
    
    await query.edit_message_text(
        "⚠️ Удалить тему и ВСЕ её файлы?\nДействие необратимо!",
        reply_markup=keyboard
    )


async def delete_topic_finish(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Удаление темы."""
    query = update.callback_query
    if not await is_admin_check(update):
        return
    
    await query.answer()
    topic_id = int(query.data.split("_")[3])
    await db.delete_topic(topic_id)
    
    await query.edit_message_text(
        "✅ Тема удалена",
        reply_markup=back_button("admin_catalog")
    )


async def delete_file(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Удаление файла."""
    query = update.callback_query
    if not await is_admin_check(update):
        return
    
    await query.answer()
    file_id = int(query.data.split("_")[2])
    
    # Получаем topic_id для возврата
    file_data = await db.get_file(file_id)
    topic_id = file_data['topic_id'] if file_data else None
    
    await db.delete_file(file_id)
    
    await query.edit_message_text(
        "✅ Файл удалён",
        reply_markup=back_button(f"admin_topic_{topic_id}" if topic_id else "admin_catalog")
    )


async def manage_admins(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Управление администраторами."""
    # Может быть вызван как из callback, так и из сообщения (после добавления)
    if update.callback_query:
        query = update.callback_query
        await query.answer()
        chat_id = query.message.chat_id
        message_id = query.message.message_id
        edit = True
    else:
        # Вызвано из текстового сообщения (например, после добавления админа)
        chat_id = update.message.chat_id
        message_id = None
        edit = False

    if not await is_admin_check(update):
        return

    admins = await db.get_admins()
    keyboard = get_admins_keyboard(admins)

    text = f"👥 Управление администраторами\n\nВсего: {len(admins)}"

    if edit:
        await update.callback_query.edit_message_text(text, reply_markup=keyboard)
    else:
        await update.message.reply_text(text, reply_markup=keyboard)


async def add_admin_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начало добавления админа."""
    query = update.callback_query
    if not await is_admin_check(update):
        return
    
    await query.answer()
    await query.edit_message_text(
        "➕ Введите ID пользователя для добавления в админы:",
        reply_markup=back_button("manage_admins")
    )
    return WAITING_ADMIN_ID


async def add_admin_finish(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Завершение добавления админа."""
    try:
        new_admin_id = int(update.message.text.strip())
        await db.add_admin(new_admin_id)
        # После добавления обновляем интерфейс управления админами
        # Вызываем manage_admins как функцию, передав update с message
        await manage_admins(update, context)
    except ValueError:
        await update.message.reply_text("❌ Введите корректный числовой ID")
        return WAITING_ADMIN_ID
    
    return ConversationHandler.END


async def remove_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Удаление админа."""
    query = update.callback_query
    if not await is_admin_check(update):
        return
    
    await query.answer()
    admin_id = int(query.data.split("_")[2])
    
    # Проверяем, не последний ли админ
    admins = await db.get_admins()
    if len(admins) <= 1:
        await query.answer("❌ Нельзя удалить последнего админа!", show_alert=True)
        return
    
    # Удаляем
    await db.remove_admin(admin_id)
    await query.answer("✅ Администратор удалён")
    # Обновляем интерфейс
    await manage_admins(update, context)


async def edit_welcome_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Редактирование приветствия."""
    query = update.callback_query
    if not await is_admin_check(update):
        return
    
    await query.answer()
    current = await db.get_setting("welcome_message", "👋 Добро пожаловать!")
    
    await query.edit_message_text(
        f"📝 Текущее приветствие:\n{current}\n\nВведите новое:",
        reply_markup=back_button("admin_panel")
    )
    return WAITING_WELCOME_MESSAGE


async def edit_welcome_finish(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Сохранение приветствия."""
    text = update.message.text
    await db.set_setting("welcome_message", text)
    
    await update.message.reply_text(
        "✅ Приветственное сообщение обновлено!",
        reply_markup=back_button("admin_panel")
    )
    return ConversationHandler.END

async def statistics(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Статистика."""
    logger.info("📊 Вызвана функция статистики")
    
    query = update.callback_query
    if not query:
        logger.error("❌ Нет callback_query")
        return
    
    if not await is_admin_check(update):
        logger.warning("⛔ Статистика: пользователь не админ")
        return
    
    try:
        await query.answer()
        logger.info("✅ Админ подтверждён")
        
        # Получаем данные
        total_topics = await db.get_total_topics()
        total_files = await db.get_total_files()
        admins = await db.get_admins()
        
        logger.info(f"📁 Тем: {total_topics}, 📄 Файлов: {total_files}, 👥 Админов: {len(admins)}")
        
        # Формируем текст (без HTML тегов, если они не нужны)
        text = (
            f"📊 Статистика бота\n\n"
            f"📁 Тем: {total_topics}\n"
            f"📄 Файлов: {total_files}\n"
            f"👥 Администраторов: {len(admins)}\n"
        )
        
        # Добавляем список админов если их немного
        if len(admins) <= 10:
            text += "\nСписок администраторов:\n"
            for admin in admins:
                username = admin.get('username', '')
                if username:
                    text += f"• @{username} (ID: {admin['user_id']})\n"
                else:
                    text += f"• ID: {admin['user_id']}\n"
        
        # Пытаемся отредактировать сообщение
        try:
            await query.edit_message_text(
                text,
                reply_markup=back_button("admin_panel")
            )
            logger.info("✅ Статистика успешно отображена")
        except Exception as edit_error:
            # Если не удалось отредактировать (сообщение могло быть удалено или изменено)
            logger.warning(f"⚠️ Не удалось отредактировать сообщение: {edit_error}")
            # Отправляем новое сообщение
            await query.message.reply_text(
                text,
                reply_markup=back_button("admin_panel")
            )
        
    except Exception as e:
        logger.error(f"❌ Ошибка в статистике: {e}", exc_info=True)
        try:
            await query.edit_message_text(
                f"❌ Ошибка при получении статистики: {str(e)}",
                reply_markup=back_button("admin_panel")
            )
        except:
            # Если не можем отредактировать, отправляем новое
            await query.message.reply_text(
                f"❌ Ошибка при получении статистики: {str(e)}",
                reply_markup=back_button("admin_panel")
            )

# === Conversation Handlers ===

topic_conv = ConversationHandler(
    entry_points=[CallbackQueryHandler(add_topic_start, pattern="^add_topic$")],
    states={
        WAITING_TOPIC_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_topic_finish)],
    },
    fallbacks=[CommandHandler("cancel", cancel), CallbackQueryHandler(admin_catalog, pattern="^admin_catalog$")],
)

file_conv = ConversationHandler(
    entry_points=[CallbackQueryHandler(upload_file_start, pattern="^upload_file_\\d+$")],
    states={
        WAITING_FILE: [MessageHandler(
            filters.Document.ALL | filters.PHOTO | filters.VIDEO,
            upload_file_finish
        )],
    },
    fallbacks=[CommandHandler("cancel", cancel), CallbackQueryHandler(admin_topic_files, pattern="^admin_topic_\\d+$")],
)

admin_conv = ConversationHandler(
    entry_points=[CallbackQueryHandler(add_admin_start, pattern="^add_admin$")],
    states={
        WAITING_ADMIN_ID: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_admin_finish)],
    },
    fallbacks=[CommandHandler("cancel", cancel), CallbackQueryHandler(manage_admins, pattern="^manage_admins$")],
)

welcome_conv = ConversationHandler(
    entry_points=[CallbackQueryHandler(edit_welcome_start, pattern="^edit_welcome$")],
    states={
        WAITING_WELCOME_MESSAGE: [MessageHandler(filters.TEXT & ~filters.COMMAND, edit_welcome_finish)],
    },
    fallbacks=[CommandHandler("cancel", cancel), CallbackQueryHandler(admin_panel_callback, pattern="^admin_panel$")],
)


# === Регистрация ===

def get_admin_handlers():
    """Возвращает все обработчики админ-панели."""
    return [
        CommandHandler("admin", cmd_admin),
        CommandHandler("cancel", cancel),  # глобальная отмена
        CallbackQueryHandler(admin_panel_callback, pattern="^admin_panel$"),
        CallbackQueryHandler(admin_catalog, pattern="^admin_catalog$"),
        CallbackQueryHandler(admin_topic_files, pattern="^admin_topic_\\d+$"),
        CallbackQueryHandler(delete_topic_confirm, pattern="^delete_topic_\\d+$"),
        CallbackQueryHandler(delete_topic_finish, pattern="^confirm_delete_topic_\\d+$"),
        CallbackQueryHandler(delete_file, pattern="^admin_file_\\d+$"),
        CallbackQueryHandler(manage_admins, pattern="^manage_admins$"),
        CallbackQueryHandler(remove_admin, pattern="^remove_admin_\\d+$"),
        CallbackQueryHandler(statistics, pattern="^statistics$"),
        topic_conv,
        file_conv,
        admin_conv,
        welcome_conv,
    ]
