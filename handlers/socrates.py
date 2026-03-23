"""
Функция Сократа. Средний приоритет (group=1).
Отвечает на упоминания о "силе".
"""

import logging
from telegram import Update
from telegram.ext import ContextTypes, MessageHandler, filters

from config import config
from utils import contains_any_word, extract_strength_phrase, get_socrates_response

logger = logging.getLogger(__name__)


async def socrates_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик философских ответов."""
    if not update.message or not update.effective_chat:
        return
    
    # Только группы и только если включено
    if update.effective_chat.type == "private":
        return
    
    if not config.socrates_enabled:
        return
    
    if not config.is_moderation_chat(update.effective_chat.id):
        return
    
    text = update.message.text or update.message.caption
    if not text:
        return
    
    # Проверка триггеров силы
    has_trigger, trigger_word = contains_any_word(text, config.strength_triggers)
    
    if has_trigger:
        phrase = extract_strength_phrase(text, trigger_word)
        response = get_socrates_response(phrase)
        
        logger.info(f"🧠 Сократ отвечает {update.message.from_user.id}: "
                   f"триггер '{trigger_word}'")
        
        try:
            await update.message.reply_text(response)
        except Exception as e:
            logger.error(f"Ошибка отправки: {e}")


socrates_handler_entry = MessageHandler(
    filters.ChatType.GROUPS & ~filters.COMMAND,
    socrates_handler,
    block=False
)