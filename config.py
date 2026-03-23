"""
Унифицированная конфигурация для Ultimate Supremus Guard.
Объединяет настройки модерации и архива.
"""

import json
import logging
import os
from pathlib import Path
from typing import List, Optional, Set

from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)


class Config:
    """Единый класс конфигурации."""
    
    def __init__(self):
        # === Основное ===
        self.bot_token: str = self._get_env("BOT_TOKEN", required=True)
        self.admin_ids: Set[int] = self._parse_ids("ADMIN_IDS")
        
        # === Модерация ===
        self.moderation_chat_ids: Set[int] = self._parse_ids("MODERATION_CHAT_IDS")
        self.send_delete_notification: bool = self._parse_bool("SEND_DELETE_NOTIFICATION", False)
        self.socrates_enabled: bool = self._parse_bool("SOCRATES_ENABLED", True)
        
        # === Архив ===
        self.files_dir: str = os.getenv("FILES_DIR", "files")
        self.db_path: str = os.getenv("DB_PATH", "bot_database.db")
        
        # === Пути к данным ===
        self.data_dir = Path("data")
        self.banned_words_file = self.data_dir / "banned_words.json"
        self.strength_triggers_file = self.data_dir / "strength_triggers.json"
        
        # === Загрузка списков ===
        self.banned_words: List[str] = []
        self.strength_triggers: List[str] = []
        self._load_moderation_words()
        
        # === Создание директорий ===
        self.data_dir.mkdir(exist_ok=True)
        Path(self.files_dir).mkdir(exist_ok=True)
    
    def _get_env(self, key: str, required: bool = False) -> Optional[str]:
        value = os.getenv(key)
        if required and not value:
            raise ValueError(f"Обязательная переменная {key} не установлена")
        return value
    
    def _parse_ids(self, key: str) -> Set[int]:
        ids_str = self._get_env(key, "")
        if not ids_str:
            return set()
        try:
            return set(int(x.strip()) for x in ids_str.split(","))
        except ValueError:
            logger.error(f"Неверный формат {key}")
            return set()
    
    def _parse_bool(self, key: str, default: bool = False) -> bool:
        value = self._get_env(key, "")
        return value.lower() in ("true", "1", "yes", "on") if value else default
    
    def _load_json(self, file_path: Path, default: list) -> List[str]:
        if not file_path.exists():
            file_path.write_text(json.dumps(default, ensure_ascii=False, indent=2))
            return default
        try:
            data = json.loads(file_path.read_text(encoding="utf-8"))
            return [str(x).lower() for x in data] if isinstance(data, list) else []
        except Exception as e:
            logger.error(f"Ошибка загрузки {file_path}: {e}")
            return default
    
    def _load_moderation_words(self) -> None:
        self.banned_words = self._load_json(self.banned_words_file, [
            "спам", "реклама", "scam", "мошенничество"
        ])
        self.strength_triggers = self._load_json(self.strength_triggers_file, [
            "моя сила", "я силён", "мощь", "я могу", "моя власть"
        ])
        logger.info(f"Загружено: {len(self.banned_words)} запрещённых, "
                   f"{len(self.strength_triggers)} триггеров")
    
    def reload_moderation_words(self) -> bool:
        try:
            self._load_moderation_words()
            return True
        except Exception as e:
            logger.error(f"Ошибка перезагрузки: {e}")
            return False
    
    def is_admin(self, user_id: int) -> bool:
        return user_id in self.admin_ids
    
    def is_moderation_chat(self, chat_id: int) -> bool:
        if not self.moderation_chat_ids:
            return True  # Если не указано — модерируем везде где админ
        return chat_id in self.moderation_chat_ids
    
    def is_private_chat(self, chat_type: str) -> bool:
        return chat_type == "private"


config = Config()