from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QPushButton,
    QMessageBox
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from pathlib import Path
from ui.character_dialog import CharacterDialog

class CharacterPanel(QWidget):
    character_selected = Signal(dict)
    chat_requested = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        # ✅ Берем БД у родителя (MainWindow), без создания новой
        if parent and hasattr(parent, 'db'):
            self.db = parent.db
        else:
            from core.database import Database
            self.db = Database() # Fallback только если запущено автономно

        self.characters = []
        self._setup_ui()
        self.refresh_characters()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        # Toolbar
        toolbar = QHBoxLayout()
        add_btn = QPushButton(" ➕ Новый")
        add_btn.clicked.connect(self.add_character)
        toolbar.addWidget(add_btn)

        refresh_btn = QPushButton(" 🔄 Обновить")
        refresh_btn.clicked.connect(self.refresh_characters)
        toolbar.addWidget(refresh_btn)
        toolbar.addStretch()
        layout.addLayout(toolbar)

        # List
        self.character_list = QListWidget()
        self.character_list.setStyleSheet("""
            QListWidget { background: #1e1e1e; border: 1px solid #333; border-radius: 4px; font-size: 13px; }
            QListWidget::item { padding: 10px; border-bottom: 1px solid #2d2d2d; }
            QListWidget::item:selected { background: #0d47a1; }
            QListWidget::item:hover { background: #2d2d2d; }
        """)
        self.character_list.itemClicked.connect(self.on_character_clicked)
        self.character_list.itemDoubleClicked.connect(self.request_chat)
        layout.addWidget(self.character_list)

        # Buttons
        btn_layout = QHBoxLayout()
        self.edit_btn = QPushButton(" ✏️ Редактировать")
        self.edit_btn.clicked.connect(self.edit_selected)
        self.edit_btn.setEnabled(False)
        btn_layout.addWidget(self.edit_btn)

        self.delete_btn = QPushButton("️ Удалить")
        self.delete_btn.clicked.connect(self.delete_selected)
        self.delete_btn.setEnabled(False)
        self.delete_btn.setStyleSheet("QPushButton { color: #f44336; }")
        btn_layout.addWidget(self.delete_btn)
        layout.addLayout(btn_layout)

    def request_chat(self, item):
        data = item.data(Qt.UserRole)
        if data:
            self.chat_requested.emit(data)

    def refresh_characters(self):
        self.character_list.clear()
        self.characters = self.db.get_characters()

        for char in self.characters:
            char_dict = {key: char[key] for key in char.keys()}
            item = QListWidgetItem()
            widget = QWidget()
            layout = QHBoxLayout(widget)
            layout.setContentsMargins(8, 8, 8, 8)

            # Avatar
            avatar_label = QLabel()
            avatar_label.setFixedSize(64, 64)
            avatar_label.setAlignment(Qt.AlignCenter)
            avatar_path = char_dict.get("avatar_path", "")
            if avatar_path and Path(avatar_path).exists():
                pixmap = QPixmap(avatar_path)
                if not pixmap.isNull():
                    scaled = pixmap.scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                    avatar_label.setPixmap(scaled)
                else:
                    avatar_label.setText("👤")
                    avatar_label.setStyleSheet("background: #333; border-radius: 4px; color: #888; font-size: 24px;")
            else:
                avatar_label.setText("")
                avatar_label.setStyleSheet("background: #333; border-radius: 4px; color: #888; font-size: 24px;")
            layout.addWidget(avatar_label)

            # Info
            info_layout = QVBoxLayout()
            info_layout.setSpacing(2)
            name_label = QLabel(f"<b>{char_dict['name']}</b>")
            name_label.setStyleSheet("font-size: 14px; color: #fff;")
            info_layout.addWidget(name_label)

            desc_raw = char_dict.get("description", "")
            desc = (desc_raw if desc_raw else "")[:60]
            desc_label = QLabel(desc if desc else "<i>Нет описания</i>")
            desc_label.setStyleSheet("font-size: 12px; color: #888;")
            info_layout.addWidget(desc_label)
            info_layout.addStretch()
            layout.addLayout(info_layout)

            item.setSizeHint(widget.sizeHint())
            self.character_list.addItem(item)
            self.character_list.setItemWidget(item, widget)
            item.setData(Qt.UserRole, char_dict)

    def on_character_clicked(self, item):
        data = item.data(Qt.UserRole)
        if data:
            self.edit_btn.setEnabled(True)
            self.delete_btn.setEnabled(True)
            self.character_selected.emit(data)

    def add_character(self):
        dlg = CharacterDialog(self)
        if dlg.exec():
            try:
                self.db.add_character(
                    name=dlg.result_data["name"],
                    description=dlg.result_data["description"],
                    personality=dlg.result_data["personality"],
                    first_message=dlg.result_data["first_message"],
                    avatar_path=dlg.result_data["avatar_path"]
                )
                self.refresh_characters()

                # ✅ ИСПРАВЛЕНО: Ищем через parent, а не window()
                parent = self.parent()
                while parent:
                    if hasattr(parent, 'right_panel'):
                        parent.right_panel.refresh()
                        break
                    parent = parent.parent()

                QMessageBox.information(self, "Успех", f"Персонаж '{dlg.result_data['name']}' создан!")
            except Exception as e:
                QMessageBox.critical(self, "Ошибка", str(e))

    def edit_selected(self):
        current = self.character_list.currentItem()
        if current:
            self.edit_character(current)

    def edit_character(self, item):
        data = item.data(Qt.UserRole)
        if not data:
            return

        dlg = CharacterDialog(self, character_data=data)
        if dlg.exec():
            try:
                with self.db.conn:
                    self.db.conn.execute("""
                        UPDATE characters
                        SET name=?, description=?, personality=?, first_message=?, avatar_path=?
                        WHERE id=?
                    """, (
                        dlg.result_data["name"],
                        dlg.result_data["description"],
                        dlg.result_data["personality"],
                        dlg.result_data["first_message"],
                        dlg.result_data["avatar_path"],
                        data["id"]
                    ))
                self.refresh_characters()
                QMessageBox.information(self, "Успех", "Персонаж обновлён!")
            except Exception as e:
                QMessageBox.critical(self, "Ошибка", str(e))

    def delete_selected(self):
        current = self.character_list.currentItem()
        if not current:
            return

        data = current.data(Qt.UserRole)
        reply = QMessageBox.question(
            self, "Подтверждение",
            f"Удалить персонажа '{data['name']}'?",
            QMessageBox.Yes | QMessageBox.No
        )

        if reply == QMessageBox.Yes:
            try:
                with self.db.conn:
                    self.db.conn.execute("DELETE FROM characters WHERE id=?", (data["id"],))
                self.refresh_characters()

                # ✅ ИСПРАВЛЕНО: Обновляем правую панель
                parent = self.parent()
                while parent:
                    if hasattr(parent, 'right_panel'):
                        parent.right_panel.refresh()
                        break
                    parent = parent.parent()

                self.edit_btn.setEnabled(False)
                self.delete_btn.setEnabled(False)
            except Exception as e:
                QMessageBox.critical(self, "Ошибка", str(e))