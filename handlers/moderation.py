"""
Модерация групповых чатов. Высший приоритет (group=0).
Удаляет сообщения с запрещёнными словами.
"""

import logging
from telegram import Update
from telegram.ext import ContextTypes, MessageHandler, filters

from config import config
from utils import contains_any_word

logger = logging.getLogger(__name__)


async def moderation_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик модерации. Работает только в группах."""
    if not update.message or not update.effective_chat:
        return
    
    # Только группы/каналы (фильтр уже применён, но оставим для надёжности)
    if update.effective_chat.type == "private":
        return
    
    # Проверяем, что это наш модерируемый чат
    if not config.is_moderation_chat(update.effective_chat.id):
        return
    
    # Получаем текст (сообщение или подпись)
    text = update.message.text or update.message.caption
    if not text:
        return
    
    # Проверка на запрещённые слова
    has_banned, banned_word = contains_any_word(text, config.banned_words)
    
    if has_banned:
        logger.info(f"🚫 Удаление сообщения от {update.message.from_user.id}: "
                   f"найдено '{banned_word}'")
        
        try:
            await update.message.delete()
            
            if config.send_delete_notification:
                await context.bot.send_message(
                    chat_id=update.effective_chat.id,
                    text=f"⚠️ Сообщение удалено: обнаружено запрещённое слово."
                )
            
            # Останавливаем обработку другими хендлерами
            return
            
        except Exception as e:
            logger.error(f"Ошибка удаления: {e}")


# Фильтр: все сообщения в группах (кроме команд)
moderation_handler_entry = MessageHandler(
    filters.ChatType.GROUPS & ~filters.COMMAND,
    moderation_handler,
    block=False
)