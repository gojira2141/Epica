import os
from pathlib import Path
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QMenu, QPushButton, QMessageBox
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap, QAction

# ✅ ИСПРАВЛЕНИЕ: Определяем корневую директорию проекта относительно этого файла
# right_panel.py находится в папке ui/, поэтому parent.parent ведет в корень Epica_App
BASE_DIR = Path(__file__).resolve().parent.parent


class RightPanel(QWidget):
    character_selected = Signal(dict)
    group_chat_selected = Signal(dict)
    group_chat_delete_requested = Signal(int)
    new_group_chat_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)

        # Подключение к БД (берем у родителя MainWindow)
        if parent and hasattr(parent, 'db'):
            self.db = parent.db
        else:
            # Fallback, если запущено автономно (для тестов)
            from core.database import Database
            self.db = Database()

        self.setFixedWidth(250)
        self.setStyleSheet("background: #1e1e1e; border-left: 1px solid #333;")
        self._setup_ui()
        self.refresh()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(15)

        # --- Секция Персонажей ---
        layout.addWidget(self._create_header("  👤  Персонажи"))
        self.char_list = QListWidget()
        self.char_list.setStyleSheet(self._list_style())
        self.char_list.itemClicked.connect(self._on_char_clicked)
        layout.addWidget(self.char_list)

        # --- Секция Групповых чатов ---
        layout.addWidget(self._create_header("  💬  Групповые чаты"))
        self.group_list = QListWidget()
        self.group_list.setStyleSheet(self._list_style())
        self.group_list.itemClicked.connect(self._on_group_clicked)
        self.group_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.group_list.customContextMenuRequested.connect(self._show_group_menu)
        layout.addWidget(self.group_list)

        # Кнопка нового чата
        new_btn = QPushButton("  ➕  Новый групповой чат")
        new_btn.clicked.connect(self.new_group_chat_requested.emit)
        new_btn.setStyleSheet(
            "QPushButton { background: #0d47a1; color: white; border-radius: 4px; padding: 8px; font-weight: bold; }"
            "QPushButton:hover { background: #1565c0; }"
        )
        layout.addWidget(new_btn)
        layout.addStretch()

    def _create_header(self, text):
        lbl = QLabel(text)
        lbl.setStyleSheet("font-size: 13px; font-weight: bold; color: #aaa; margin-bottom: 4px;")
        return lbl

    def _list_style(self):
        return (
            "QListWidget { background: #252526; border: 1px solid #333; border-radius: 4px; font-size: 13px; } "
            "QListWidget::item { padding: 8px; border-bottom: 1px solid #2d2d2d; } "
            "QListWidget::item:selected { background: #0d47a1; } "
            "QListWidget::item:hover { background: #2d2d2d; }"
        )

    def _resolve_avatar_path(self, path_str):
        """Вспомогательный метод для корректного поиска пути к аватару"""
        if not path_str:
            return None

        path = Path(path_str)

        # 1. Если путь абсолютный и файл существует
        if path.is_absolute() and path.exists():
            return str(path)

        # 2. Если путь относительный (например, "assets/avatars/...")
        # Проверяем относительно корня проекта
        absolute_project_path = BASE_DIR / path
        if absolute_project_path.exists():
            return str(absolute_project_path)

        return None

    def refresh(self):
        try:
            self.char_list.clear()
            self.group_list.clear()
            self._load_characters()
            self._load_group_chats()
        except Exception as e:
            print(f"[RightPanel Refresh Error] {e}")

    def _load_characters(self):
        rows = self.db.get_characters()
        for row in rows:
            char = dict(row)
            item = QListWidgetItem()

            # Создаем кастомный виджет для элемента списка
            widget = QWidget()
            h_layout = QHBoxLayout(widget)
            h_layout.setContentsMargins(5, 5, 5, 5)

            # Аватар
            avatar = QLabel()
            avatar.setFixedSize(32, 32)
            avatar.setAlignment(Qt.AlignCenter)

            # ✅ ИСПРАВЛЕНИЕ: Используем безопасный поиск пути
            avatar_path_str = char.get("avatar_path", "")
            resolved_path = self._resolve_avatar_path(avatar_path_str)

            if resolved_path:
                pixmap = QPixmap(resolved_path)
                if not pixmap.isNull():
                    scaled = pixmap.scaled(32, 32, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                    avatar.setPixmap(scaled)
                    # Скругляем углы
                    avatar.setStyleSheet("border-radius: 16px;")
                else:
                    avatar.setText("👤")
                    avatar.setStyleSheet("background:#333; border-radius:16px; color:#888; font-size:16px;")
            else:
                avatar.setText("👤")
                avatar.setStyleSheet("background:#333; border-radius:16px; color:#888; font-size:16px;")

            h_layout.addWidget(avatar)

            # Имя
            name_label = QLabel(char["name"])
            name_label.setStyleSheet("color: #eee;")
            h_layout.addWidget(name_label)

            h_layout.addStretch()  # Растягиваем, чтобы текст был слева

            item.setSizeHint(widget.sizeHint())
            self.char_list.addItem(item)
            self.char_list.setItemWidget(item, widget)
            item.setData(Qt.UserRole, char)

    def _load_group_chats(self):
        rows = self.db.get_group_chats()
        for row in rows:
            chat = dict(row)
            item = QListWidgetItem(f"  💬  {chat['title']}")
            item.setToolTip(chat.get("scenario", "Нет описания"))
            item.setData(Qt.UserRole, chat)
            self.group_list.addItem(item)

    def _on_char_clicked(self, item):
        data = item.data(Qt.UserRole)
        if data:
            self.character_selected.emit(data)

    def _on_group_clicked(self, item):
        data = item.data(Qt.UserRole)
        if data:
            self.group_chat_selected.emit(data)

    def _show_group_menu(self, position):
        item = self.group_list.itemAt(position)
        if item:
            menu = QMenu()
            act = QAction("  🗑  Удалить чат", self)
            act.triggered.connect(lambda: self.group_chat_delete_requested.emit(item.data(Qt.UserRole)["id"]))
            menu.addAction(act)
            menu.exec(self.group_list.viewport().mapToGlobal(position))