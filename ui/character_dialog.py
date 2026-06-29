import uuid
from pathlib import Path
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QTextEdit, QPushButton, QFileDialog,
    QScrollArea, QWidget, QFormLayout, QMessageBox
)
from PySide6.QtGui import QPixmap
from PySide6.QtCore import Qt
from ui.avatar_crop_dialog import AvatarCropDialog

# Абсолютный путь к корню проекта
BASE_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = BASE_DIR / "assets" / "avatars"


class CharacterDialog(QDialog):
    def __init__(self, parent=None, character_data=None):
        super().__init__(parent)
        self.character_data = character_data or {}
        self.avatar_path = ""
        self.temp_avatar_path = ""
        self.is_editing = bool(character_data)
        self.result_data = None

        title = "Редактировать персонажа" if self.is_editing else "Новый персонаж"
        self.setWindowTitle(title)
        self.resize(600, 650)
        self.setModal(True)

        self._setup_ui()
        if self.is_editing:
            self._fill_data()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        form_widget = QWidget()
        form_layout = QVBoxLayout(form_widget)

        # --- Аватар ---
        avatar_layout = QHBoxLayout()
        self.avatar_label = QLabel("Нет аватара")
        self.avatar_label.setFixedSize(120, 120)
        self.avatar_label.setAlignment(Qt.AlignCenter)

        # ✅ ИСПРАВЛЕНО: background: transparent; убрана серая подложка
        self.avatar_label.setStyleSheet("""
            QLabel {
                background: transparent;
                border: 3px dashed #555;
                border-radius: 60px;
                color: #888;
            }
        """)
        avatar_layout.addWidget(self.avatar_label)

        avatar_btn_layout = QVBoxLayout()
        self.avatar_btn = QPushButton("  📁  Выбрать")
        self.avatar_btn.clicked.connect(self.select_avatar)
        avatar_btn_layout.addWidget(self.avatar_btn)

        self.crop_btn = QPushButton("  ✂️  Обрезать")
        self.crop_btn.setEnabled(False)
        self.crop_btn.clicked.connect(self.crop_avatar)
        avatar_btn_layout.addWidget(self.crop_btn)

        self.clear_avatar_btn = QPushButton("  ❌  Удалить")
        self.clear_avatar_btn.clicked.connect(self.clear_avatar)
        avatar_btn_layout.addWidget(self.clear_avatar_btn)
        avatar_btn_layout.addStretch()

        avatar_layout.addLayout(avatar_btn_layout)
        avatar_layout.addStretch()
        form_layout.addLayout(avatar_layout)

        # --- Поля ---
        form = QFormLayout()
        form.setSpacing(10)

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Имя персонажа")
        form.addRow("Имя:", self.name_input)

        self.description_input = QTextEdit()
        self.description_input.setPlaceholderText("Краткое описание...")
        self.description_input.setMaximumHeight(80)
        form.addRow("Описание:", self.description_input)

        self.personality_input = QTextEdit()
        self.personality_input.setPlaceholderText("Характер, привычки...")
        self.personality_input.setMaximumHeight(100)
        form.addRow("Личность:", self.personality_input)

        self.first_message_input = QTextEdit()
        self.first_message_input.setPlaceholderText("Приветственное сообщение...")
        self.first_message_input.setMaximumHeight(100)
        form.addRow("Первое сообщение:", self.first_message_input)

        form_layout.addLayout(form)
        scroll.setWidget(form_widget)
        layout.addWidget(scroll)

        # --- Кнопки ---
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        cancel_btn = QPushButton("Отмена")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)

        self.save_btn = QPushButton("  💾  Сохранить")
        self.save_btn.clicked.connect(self.save_character)
        self.save_btn.setDefault(True)
        self.save_btn.setStyleSheet(
            "QPushButton { background: #4caf50; color: white; padding: 8px 16px; border-radius: 4px; }"
            "QPushButton:hover { background: #45a049; }"
        )
        btn_layout.addWidget(self.save_btn)
        layout.addLayout(btn_layout)

    def select_avatar(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Выберите аватар", "",
            "Images (*.png *.jpg *.jpeg *.webp *.bmp)"
        )
        if file_path:
            self.avatar_path = file_path
            self.temp_avatar_path = ""
            self._display_avatar(file_path)
            self.crop_btn.setEnabled(True)

    def crop_avatar(self):
        if not self.avatar_path:
            return

        crop_dialog = AvatarCropDialog(self, self.avatar_path)
        if crop_dialog.exec() == QDialog.Accepted:
            cropped_path = crop_dialog.get_circular_avatar()

            if cropped_path and Path(cropped_path).exists():
                self.temp_avatar_path = cropped_path
                self.avatar_path = cropped_path
                self._display_avatar(cropped_path)
            else:
                QMessageBox.warning(self, "Ошибка", "Не удалось получить обрезанный аватар.")

    def _display_avatar(self, path):
        pixmap = QPixmap(path)
        if pixmap.isNull():
            return
        scaled = pixmap.scaled(120, 120, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.avatar_label.setPixmap(scaled)
        # ✅ ИСПРАВЛЕНО: background: transparent; чтобы не было фона за картинкой
        self.avatar_label.setStyleSheet("""
            QLabel {
                border: 3px solid #4caf50;
                border-radius: 60px;
                background: transparent;
            }
        """)

    def clear_avatar(self):
        self.avatar_path = ""
        self.temp_avatar_path = ""
        self.avatar_label.clear()
        self.avatar_label.setText("Нет аватара")
        # ✅ ИСПРАВЛЕНО: возврат к прозрачному фону
        self.avatar_label.setStyleSheet("""
            QLabel {
                background: transparent;
                border: 3px dashed #555;
                border-radius: 60px;
                color: #888;
            }
        """)
        self.crop_btn.setEnabled(False)

    def _fill_data(self):
        self.name_input.setText(self.character_data.get("name", ""))
        self.description_input.setPlainText(self.character_data.get("description", ""))
        self.personality_input.setPlainText(self.character_data.get("personality", ""))
        self.first_message_input.setPlainText(self.character_data.get("first_message", ""))

        existing_avatar = self.character_data.get("avatar_path", "")
        if existing_avatar and Path(existing_avatar).exists():
            self.avatar_path = existing_avatar
            self._display_avatar(existing_avatar)
            self.crop_btn.setEnabled(True)

    def save_character(self):
        name = self.name_input.text().strip()
        if not name:
            QMessageBox.warning(self, "Ошибка", "Имя персонажа обязательно!")
            return

        final_avatar_path = ""

        if self.avatar_path:
            ASSETS_DIR.mkdir(parents=True, exist_ok=True)

            safe_name = "".join(c for c in name if c.isalnum() or c in "-_")
            if not safe_name:
                safe_name = "character"
            unique_id = uuid.uuid4().hex[:6]
            dest_path = ASSETS_DIR / f"{safe_name}_{unique_id}.png"

            try:
                # Надежное сохранение через QPixmap
                img = QPixmap(self.avatar_path)
                if not img.isNull():
                    img.save(str(dest_path), "PNG", quality=95)
                    final_avatar_path = str(dest_path)
                else:
                    raise ValueError("Недопустимый формат изображения")
            except Exception as e:
                QMessageBox.critical(self, "Ошибка сохранения", f"Не удалось сохранить аватар:\n{e}")
                return
        elif self.is_editing and self.character_data.get("avatar_path"):
            final_avatar_path = self.character_data["avatar_path"]

        self.result_data = {
            "id": self.character_data.get("id") if self.is_editing else None,
            "name": name,
            "description": self.description_input.toPlainText(),
            "personality": self.personality_input.toPlainText(),
            "first_message": self.first_message_input.toPlainText(),
            "avatar_path": final_avatar_path
        }
        self.accept()

    def get_data(self):
        return self.result_data