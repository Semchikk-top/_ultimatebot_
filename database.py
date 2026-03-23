"""
База данных архива. Сохранена совместимость с исходной структурой.
Добавлена таблица для хранения настроек бота.
"""

import aiosqlite
import os
from pathlib import Path
from config import config


class Database:
    def __init__(self):
        self.db_path = config.db_path
        self.files_dir = config.files_dir

    async def init(self):
        """Инициализация всех таблиц."""
        async with aiosqlite.connect(self.db_path) as db:
            # Темы (категории файлов)
            await db.execute('''
                CREATE TABLE IF NOT EXISTS topics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    display_name TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # Файлы
            await db.execute('''
                CREATE TABLE IF NOT EXISTS files (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    topic_id INTEGER,
                    file_name TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    file_type TEXT,
                    telegram_file_id TEXT,
                    uploaded_by INTEGER,
                    uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (topic_id) REFERENCES topics(id) ON DELETE CASCADE
                )
            ''')
            
            # Администраторы (синхронизируются с config.ADMIN_IDS)
            await db.execute('''
                CREATE TABLE IF NOT EXISTS admins (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # Настройки (приветствие и др.)
            await db.execute('''
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT
                )
            ''')
            
            await db.commit()
            
            # Добавляем админов из env
            for admin_id in config.admin_ids:
                await db.execute(
                    "INSERT OR IGNORE INTO admins (user_id) VALUES (?)",
                    (admin_id,)
                )
            await db.commit()

    # === Темы ===
    async def add_topic(self, name: str, display_name: str = None):
        display_name = display_name or name
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "INSERT INTO topics (name, display_name) VALUES (?, ?)",
                (name, display_name)
            )
            await db.commit()
            topic_id = cursor.lastrowid
            
        # Создаём папку (вне async with, используем обычный open)
        topic_dir = Path(self.files_dir) / f"topic_{topic_id}"
        topic_dir.mkdir(parents=True, exist_ok=True)
            
        return topic_id

    async def get_all_topics(self):
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM topics ORDER BY created_at"
            )
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def get_topic(self, topic_id: int):
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM topics WHERE id = ?", (topic_id,)
            )
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def delete_topic(self, topic_id: int):
        async with aiosqlite.connect(self.db_path) as db:
            # Удаляем файлы с диска
            cursor = await db.execute(
                "SELECT file_path FROM files WHERE topic_id = ?", (topic_id,)
            )
            files = await cursor.fetchall()
            for (file_path,) in files:
                if os.path.exists(file_path):
                    os.remove(file_path)
            
            # Удаляем папку темы
            topic_dir = Path(self.files_dir) / f"topic_{topic_id}"
            if topic_dir.exists():
                import shutil
                shutil.rmtree(topic_dir, ignore_errors=True)
            
            await db.execute("DELETE FROM topics WHERE id = ?", (topic_id,))
            await db.commit()

    # === Файлы ===
    async def add_file(self, topic_id: int, file_name: str, file_path: str,
                      file_type: str, telegram_file_id: str, uploaded_by: int):
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                """INSERT INTO files 
                   (topic_id, file_name, file_path, file_type, telegram_file_id, uploaded_by) 
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (topic_id, file_name, file_path, file_type, telegram_file_id, uploaded_by)
            )
            await db.commit()
            return cursor.lastrowid

    async def get_files_by_topic(self, topic_id: int):
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM files WHERE topic_id = ? ORDER BY uploaded_at",
                (topic_id,)
            )
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def get_file(self, file_id: int):
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM files WHERE id = ?", (file_id,)
            )
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def delete_file(self, file_id: int):
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT file_path FROM files WHERE id = ?", (file_id,)
            )
            row = await cursor.fetchone()
            if row and os.path.exists(row[0]):
                os.remove(row[0])
            
            await db.execute("DELETE FROM files WHERE id = ?", (file_id,))
            await db.commit()

    # === Админы ===
    async def is_admin(self, user_id: int) -> bool:
        # Проверяем и в БД, и в config
        if config.is_admin(user_id):
            return True
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT 1 FROM admins WHERE user_id = ?", (user_id,)
            )
            return await cursor.fetchone() is not None

    async def add_admin(self, user_id: int, username: str = None):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "INSERT OR IGNORE INTO admins (user_id, username) VALUES (?, ?)",
                (user_id, username)
            )
            await db.commit()

    async def get_admins(self):
        """Возвращает список всех администраторов."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM admins ORDER BY added_at"
            )
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def remove_admin(self, user_id: int):
        """Удаляет администратора из БД."""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "DELETE FROM admins WHERE user_id = ?", (user_id,)
            )
            await db.commit()

    # === Настройки ===
    async def get_setting(self, key: str, default=None):
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT value FROM settings WHERE key = ?", (key,)
            )
            row = await cursor.fetchone()
            return row[0] if row else default

    async def set_setting(self, key: str, value: str):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                (key, value)
            )
            await db.commit()

    # Добавьте эти методы в класс Database в database.py

    async def get_total_files(self):
        """Получить общее количество файлов"""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT COUNT(*) FROM files")
            count = await cursor.fetchone()
            return count[0] if count else 0

    async def get_total_topics(self):
        """Получить общее количество тем"""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT COUNT(*) FROM topics")
            count = await cursor.fetchone()
            return count[0] if count else 0


db = Database()
