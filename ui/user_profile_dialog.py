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
from core.settings import SettingsManager

# Абсолютный путь
BASE_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = BASE_DIR / "assets" / "avatars"


class UserProfileDialog(QDialog):
    """Диалог для настройки профиля пользователя"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Профиль пользователя")
        self.setModal(True)
        self.resize(600, 650)

        self.settings_manager = SettingsManager()
        self.avatar_path = ""
        self.temp_avatar_path = ""

        self._setup_ui()
        self._load_profile()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        title = QLabel(" 👤 Ваш профиль")
        title.setStyleSheet("font-size: 20px; font-weight: bold; color: #4caf50; margin-bottom: 10px;")
        layout.addWidget(title)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        form_widget = QWidget()
        form_layout = QVBoxLayout(form_widget)

        # Аватар пользователя
        avatar_layout = QHBoxLayout()

        self.avatar_label = QLabel("Нет аватара")
        self.avatar_label.setFixedSize(120, 120)
        self.avatar_label.setAlignment(Qt.AlignCenter)

        # ✅ ИСПРАВЛЕНО: background: transparent;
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
        self.avatar_btn = QPushButton("  📷  Выбрать аватар")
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

        # Поля профиля
        form = QFormLayout()
        form.setSpacing(10)

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Ваше имя или никнейм")
        self.name_input.setStyleSheet("QLineEdit { padding: 8px; border-radius: 4px; }")
        form.addRow("Имя:", self.name_input)

        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("@username")
        self.username_input.setStyleSheet("QLineEdit { padding: 8px; border-radius: 4px; }")
        form.addRow("Имя пользователя:", self.username_input)

        self.bio_input = QTextEdit()
        self.bio_input.setPlaceholderText("Расскажите о себе или опишите своего персонажа...")
        self.bio_input.setMaximumHeight(120)
        self.bio_input.setStyleSheet("QTextEdit { padding: 8px; border-radius: 4px; }")
        form.addRow("О себе:", self.bio_input)

        self.character_desc_input = QTextEdit()
        self.character_desc_input.setPlaceholderText("Описание вашего персонажа для ИИ...")
        self.character_desc_input.setMaximumHeight(100)
        form.addRow("Характеристика персонажа:", self.character_desc_input)

        form_layout.addLayout(form)
        scroll.setWidget(form_widget)
        layout.addWidget(scroll)

        # Кнопки
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        cancel_btn = QPushButton("Отмена")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)

        self.save_btn = QPushButton("  💾  Сохранить")
        self.save_btn.clicked.connect(self.save_profile)
        self.save_btn.setDefault(True)
        self.save_btn.setStyleSheet(
            "QPushButton { background: #4caf50; color: white; padding: 8px 16px; border-radius: 4px; } QPushButton:hover { background: #45a049; }"
        )
        btn_layout.addWidget(self.save_btn)

        layout.addLayout(btn_layout)

    def select_avatar(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Выберите аватар", "",
            "Images (*.png *.jpg *.jpeg *.webp)"
        )
        if file_path:
            self.avatar_path = file_path
            self._display_avatar(file_path)
            self.crop_btn.setEnabled(True)

    def crop_avatar(self):
        if not self.avatar_path:
            return

        crop_dialog = AvatarCropDialog(self, self.avatar_path)
        if crop_dialog.exec() == QDialog.Accepted:
            temp_path = crop_dialog.get_circular_avatar()
            if temp_path and Path(temp_path).exists():
                self.avatar_path = temp_path
                self._display_avatar(temp_path)
                self.temp_avatar_path = temp_path

    def _display_avatar(self, path):
        pixmap = QPixmap(path)
        scaled = pixmap.scaled(120, 120, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.avatar_label.setPixmap(scaled)
        # ✅ ИСПРАВЛЕНО: background: transparent;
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

    def _load_profile(self):
        """Загружает сохраненный профиль"""
        settings = self.settings_manager.settings

        if hasattr(settings, 'user_name'):
            self.name_input.setText(settings.user_name)
        if hasattr(settings, 'user_username'):
            self.username_input.setText(settings.user_username)
        if hasattr(settings, 'user_bio'):
            self.bio_input.setPlainText(settings.user_bio)
        if hasattr(settings, 'user_character_desc'):
            self.character_desc_input.setPlainText(settings.user_character_desc)

        if hasattr(settings, 'user_avatar_path') and settings.user_avatar_path:
            self.avatar_path = settings.user_avatar_path
            if Path(self.avatar_path).exists():
                self._display_avatar(self.avatar_path)
                self.crop_btn.setEnabled(True)

    def save_profile(self):
        """Сохраняет профиль пользователя"""
        name = self.name_input.text().strip()
        username = self.username_input.text().strip()

        if not name:
            QMessageBox.warning(self, "Ошибка", "Имя обязательно!")
            return

        final_avatar_path = ""
        if self.avatar_path:
            ASSETS_DIR.mkdir(parents=True, exist_ok=True)

            safe_name = "".join(c for c in username if c.isalnum() or c in "-_") or "user"
            dest_path = ASSETS_DIR / f"{safe_name}_avatar.png"

            try:
                # ✅ Сохраняем через QPixmap для надежности
                img = QPixmap(self.avatar_path)
                if not img.isNull():
                    img.save(str(dest_path), "PNG", quality=95)
                    final_avatar_path = str(dest_path)
                else:
                    raise ValueError("Ошибка чтения изображения")
            except Exception as e:
                QMessageBox.warning(self, "Ошибка", f"Не удалось сохранить аватар: {e}")
                return
        elif hasattr(self.settings_manager.settings, 'user_avatar_path'):
            final_avatar_path = self.settings_manager.settings.user_avatar_path

        # Обновляем настройки
        s = self.settings_manager.settings
        s.user_name = name
        s.user_username = username
        s.user_bio = self.bio_input.toPlainText()
        s.user_character_desc = self.character_desc_input.toPlainText()
        s.user_avatar_path = final_avatar_path

        self.settings_manager.save()
        QMessageBox.information(self, "Успех", "Профиль сохранен!")
        self.accept()