import sqlite3
from typing import List, Optional

# ✅ Импорт корня проекта из констант
from core.constants import PROJECT_ROOT

DB_PATH = PROJECT_ROOT / "rp_app.db"

class Database:
    def __init__(self):
        self.conn = sqlite3.connect(DB_PATH, timeout=30.0)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self._init_tables()

    def _init_tables(self):
        with self.conn:
            self.conn.executescript("""
                CREATE TABLE IF NOT EXISTS characters (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    description TEXT,
                    personality TEXT,
                    first_message TEXT,
                    avatar_path TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS worlds (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    description TEXT,
                    lore_json TEXT DEFAULT '{}',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS chats (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    type TEXT CHECK(type IN ('single', 'group')) DEFAULT 'single',
                    title TEXT,
                    scenario TEXT DEFAULT '',
                    world_id INTEGER,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(world_id) REFERENCES worlds(id)
                );

                CREATE TABLE IF NOT EXISTS chat_participants (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER NOT NULL,
                    character_id INTEGER NOT NULL,
                    FOREIGN KEY(chat_id) REFERENCES chats(id),
                    FOREIGN KEY(character_id) REFERENCES characters(id),
                    UNIQUE(chat_id, character_id)
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER NOT NULL,
                    branch_id INTEGER DEFAULT 0,
                    parent_id INTEGER,
                    role TEXT CHECK(role IN ('user', 'char')) NOT NULL,
                    sender_id INTEGER,
                    content TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(chat_id) REFERENCES chats(id),
                    FOREIGN KEY(sender_id) REFERENCES characters(id)
                );
            """)
        # Миграция для поддержки изображений
        try:
            self.conn.execute("ALTER TABLE messages ADD COLUMN image_b64 TEXT")
        except sqlite3.OperationalError:
            pass  # Колонка уже существует


    # --- Worlds ---
    def add_world(self, name, description="", lore_json="{}"):
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO worlds (name, description, lore_json) VALUES (?, ?, ?)",
                (name, description, lore_json)
            )
            return cur.lastrowid

    def update_world(self, world_id, name, description, lore_json="{}"):
        with self.conn:
            self.conn.execute(
                "UPDATE worlds SET name=?, description=?, lore_json=? WHERE id=?",
                (name, description, lore_json, world_id)
            )

    def delete_world(self, world_id):
        with self.conn:
            # Не удаляем мир, если он привязан к чатам (или удаляем связи, если нужно)
            # Для простоты просто удаляем запись мира
            self.conn.execute("UPDATE chats SET world_id = NULL WHERE world_id = ?", (world_id,))
            self.conn.execute("DELETE FROM worlds WHERE id = ?", (world_id,))

    def get_world_by_id(self, world_id):
        return self.conn.execute("SELECT * FROM worlds WHERE id = ?", (world_id,)).fetchone()

    def get_worlds_list(self):
        # Возвращает список всех миров для выпадающего списка
        return self.conn.execute("SELECT id, name FROM worlds ORDER BY created_at DESC").fetchall()

    # --- Characters ---
    def add_character(self, name, description="", personality="", first_message="", avatar_path=""):
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO characters (name, description, personality, first_message, avatar_path) VALUES (?, ?, ?, ?, ?)",
                (name, description, personality, first_message, avatar_path)
            )
            return cur.lastrowid

    def get_characters(self):
        return self.conn.execute("SELECT * FROM characters ORDER BY created_at DESC").fetchall()

    # --- Worlds ---
    def get_worlds(self):
        return self.conn.execute("SELECT * FROM worlds ORDER BY created_at DESC").fetchall()

    # --- Chats & Groups ---
    def create_group_chat(self, title: str, scenario: str, character_ids: List[int], world_id: int = None):
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO chats (type, title, scenario, world_id) VALUES ('group', ?, ?, ?)",
                (title, scenario, world_id)
            )
            chat_id = cur.lastrowid
            for cid in character_ids:
                self.conn.execute(
                    "INSERT OR IGNORE INTO chat_participants (chat_id, character_id) VALUES (?, ?)",
                    (chat_id, cid)
                )
            return chat_id

    # ✅ НОВЫЙ МЕТОД: создание одиночного чата (используется в ChatWidget)
    def create_single_chat(self, title: str, character_id: int, first_message: str = ""):
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO chats (type, title) VALUES ('single', ?)",
                (title,)
            )
            chat_id = cur.lastrowid

            self.conn.execute(
                "INSERT OR IGNORE INTO chat_participants (chat_id, character_id) VALUES (?, ?)",
                (chat_id, character_id)
            )

            if first_message:
                self.conn.execute(
                    "INSERT INTO messages (chat_id, branch_id, parent_id, role, sender_id, content) VALUES (?, 0, NULL, 'char', ?, ?)",
                    (chat_id, character_id, first_message)
                )
            return chat_id

    def get_chat_participants(self, chat_id: int):
        return self.conn.execute("""
            SELECT c.id, c.name, c.avatar_path, c.description, c.personality, c.first_message
            FROM characters c
            JOIN chat_participants cp ON c.id = cp.character_id
            WHERE cp.chat_id = ?
        """, (chat_id,)).fetchall()

    def get_group_chats(self):
        return self.conn.execute("SELECT * FROM chats WHERE type='group' ORDER BY created_at DESC").fetchall()

    def get_all_chats(self):
        return self.conn.execute("SELECT * FROM chats ORDER BY created_at DESC").fetchall()

    def get_chat_info(self, chat_id: int):
        return self.conn.execute("SELECT * FROM chats WHERE id=?", (chat_id,)).fetchone()

    def delete_chat(self, chat_id: int):
        with self.conn:
            self.conn.execute("DELETE FROM messages WHERE chat_id=?", (chat_id,))
            self.conn.execute("DELETE FROM chat_participants WHERE chat_id=?", (chat_id,))
            self.conn.execute("DELETE FROM chats WHERE id=?", (chat_id,))

    # --- Messages & Branching ---
    def get_messages(self, chat_id: int, branch_id: int = 0):
        return self.conn.execute(
            "SELECT * FROM messages WHERE chat_id=? AND branch_id=? ORDER BY id ASC",
            (chat_id, branch_id)
        ).fetchall()

    def add_message(self, chat_id, role, content, sender_id=None, branch_id=0, parent_id=None, image_b64=None):
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO messages (chat_id, branch_id, parent_id, role, sender_id, content, image_b64) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (chat_id, branch_id, parent_id, role, sender_id, content, image_b64)
            )
            return cur.lastrowid

    def fork_branch(self, chat_id: int, from_message_id: int) -> int:
        with self.conn:
            max_branch = self.conn.execute(
                "SELECT MAX(branch_id) FROM messages WHERE chat_id=?", (chat_id,)
            ).fetchone()[0] or 0
            new_branch = max_branch + 1
            messages = self.conn.execute(
                "SELECT * FROM messages WHERE chat_id=? AND branch_id=0 AND id <= ?",
                (chat_id, from_message_id)
            ).fetchall()
            for msg in messages:
                self.conn.execute(
                    "INSERT INTO messages (chat_id, branch_id, parent_id, role, sender_id, content, image_b64) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (chat_id, new_branch, msg["parent_id"], msg["role"], msg["sender_id"], msg["content"],
                     msg.get("image_b64"))
                )
            return new_branch

    def close(self):
        if self.conn:
            self.conn.close()