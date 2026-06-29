import random
import re
import base64
from ui.image_viewer_dialog import ImageViewerDialog
from core.voice_input import VoiceWorker
from pathlib import Path
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTextEdit,
    QPushButton, QLabel, QScrollArea, QFrame,
    QMessageBox, QCheckBox, QSplitter, QComboBox, QFileDialog
)
from PySide6.QtCore import Qt, QThread, Signal, QEvent, QBuffer, QIODevice, QByteArray, QTimer
from PySide6.QtGui import QPixmap, QPainter, QBrush
from PySide6.QtWidgets import QApplication
from core.api_client import LLMClient
from core.settings import SettingsManager
from core.database import Database
from core.image_generator import ImageGenWorker, build_chat_context
from core.comfyui_client import ComfyUIClient

class ChatWorker(QThread):
    token_generated = Signal(str)
    generation_finished = Signal()
    generation_error = Signal(str)

    def __init__(self, client, messages: list, **kwargs):
        super().__init__()
        self.client = client
        self.messages = messages
        self.kwargs = kwargs
        self.is_running = True
        self.voice_worker = None
        self.is_listening = False
        # --- 🎨 Генерация изображений ---
        self.image_gen_worker = None

    def run(self):
        try:
            for token in self.client.chat_completion(self.messages, stream=True, **self.kwargs):
                if not self.is_running:
                    break
                self.token_generated.emit(token)
            if self.is_running:
                self.generation_finished.emit()
        except Exception as e:
            import traceback
            traceback.print_exc()
            self.generation_error.emit(f"Ошибка генерации: {str(e)}")

    def stop(self):
        self.is_running = False


class ChatWidget(QWidget):
    def __init__(self, parent=None, chat_id=None, character_data=None, db=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.db = db if db is not None else Database()
        self.settings = SettingsManager()
        self.client = None
        self.worker = None
        # --- 🎨 Генерация изображений ---
        self.image_gen_worker = None

        # --- Состояния чата ---
        self.next_speaker_id = None
        self.msg_frames = []
        self.is_generating = False
        self.current_assistant_msg = None
        self.participants = []
        self.is_group = False
        self.scenario = " "
        self.chat_title = " "
        self.character_data = character_data

        # --- Флаг активности ---
        self._is_active = True

        # --- 🎤 Голосовой ввод ---
        self.voice_worker = None
        self.is_listening = False

        # --- 🖼 Состояние для Vision API ---
        self.pending_image_b64 = None

        # --- Состояние для выбора мира/сеттинга ---
        self.current_world_data = None
        self.worlds_cache = []

        # --- Инициализация чата ---
        if chat_id:
            self.chat_id = chat_id
            chat_info = self.db.get_chat_info(chat_id)
            if not chat_info:
                raise ValueError(f"Чат #{chat_id} не найден в БД")

            info_dict = dict(chat_info)
            self.is_group = info_dict["type"] == "group"
            self.participants = [dict(p) for p in self.db.get_chat_participants(chat_id)]
            self.chat_title = info_dict["title"] or "Групповой чат"
            self.scenario = info_dict.get("scenario", " ")

            world_id = info_dict.get("world_id")
            if world_id:
                world_row = self.db.get_world_by_id(world_id)
                if world_row:
                    self.current_world_data = dict(world_row)

        elif character_data:
            self.is_group = False
            self.participants = [dict(character_data)]
            self.chat_title = f"Чат с {character_data['name']}"
            self.scenario = " "

            with self.db.conn:
                cur = self.db.conn.execute(
                    "INSERT INTO chats (type, title) VALUES ('single', ?)",
                    (self.chat_title,)
                )
                self.chat_id = cur.lastrowid
                self.db.conn.execute(
                    "INSERT INTO chat_participants (chat_id, character_id) VALUES (?, ?)",
                    (self.chat_id, character_data["id"])
                )
                if character_data.get("first_message"):
                    self.db.conn.execute(
                        "INSERT INTO messages (chat_id, branch_id, parent_id, role, sender_id, content) VALUES (?, 0, NULL, 'char', ?, ?)",
                        (self.chat_id, character_data["id"], character_data["first_message"])
                    )
        else:
            raise ValueError("Не указан ни chat_id, ни character_data")

        self._setup_ui()
        self.load_messages()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Шапка
        header = QFrame()
        header.setStyleSheet("QFrame { background: #1a1a1a; border-bottom: 1px solid #333; padding: 8px; }")
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(10, 5, 10, 5)

        self.title_label = QLabel(self.chat_title)
        self.title_label.setStyleSheet("font-size: 16px; font-weight: bold; color: #fff;")
        h_layout.addWidget(self.title_label)

        # Выбор мира
        h_layout.addSpacing(15)
        self.world_label = QLabel("Мир: ")
        self.world_label.setStyleSheet("color: #aaa; font-size: 13px;")
        h_layout.addWidget(self.world_label)

        self.world_combo = QComboBox()
        self.world_combo.setFixedWidth(180)
        self.world_combo.addItem("Без мира", None)

        try:
            self.worlds_cache = self.db.get_worlds_list()
            for w in self.worlds_cache:
                self.world_combo.addItem(w['name'], w['id'])
            if self.current_world_data:
                idx = self.world_combo.findData(self.current_world_data['id'])
                if idx != -1:
                    self.world_combo.setCurrentIndex(idx)
        except Exception:
            pass

        self.world_combo.currentIndexChanged.connect(self._on_world_changed)
        h_layout.addWidget(self.world_combo)
        h_layout.addStretch()

        # Контролы для группового чата
        if self.is_group:
            self.speaker_label = QLabel("Говорит: ")
            self.speaker_label.setStyleSheet("color: #aaa;")
            self.speaker_combo = QComboBox()
            self.speaker_combo.setFixedWidth(150)

            for p in self.participants:
                self.speaker_combo.addItem(p["name"], p["id"])
            self.speaker_combo.addItem("   🎲 Случайный", -1)
            h_layout.addWidget(self.speaker_label)
            h_layout.addWidget(self.speaker_combo)
            h_layout.addSpacing(15)

            self.dialogue_checkbox = QCheckBox("Диалог ИИ")
            self.dialogue_checkbox.setToolTip("Персонажи будут общаться между собой")
            self.dialogue_checkbox.setStyleSheet("""
                QCheckBox { 
                    color: #aaa; 
                    font-weight: bold; 
                    padding: 6px 10px; 
                    border: 2px solid #444; 
                    border-radius: 6px;
                    background: #2d2d2d;
                }
                QCheckBox:hover { color: #fff; border-color: #666; }
                QCheckBox:checked { 
                    color: #fff; 
                    background: #2e7d32; 
                    border-color: #4caf50; 
                }
                QCheckBox::indicator { width: 0px; height: 0px; }
            """)
            h_layout.addWidget(self.dialogue_checkbox)

        layout.addWidget(header)

        # Область чата
        self.chat_splitter = QSplitter(Qt.Vertical)
        self.chat_scroll = QScrollArea()
        self.chat_scroll.setWidgetResizable(True)
        self.chat_scroll.setStyleSheet("QScrollArea { background: #121212; border: none; }")

        self.messages_widget = QWidget()
        self.messages_layout = QVBoxLayout(self.messages_widget)
        self.messages_layout.setAlignment(Qt.AlignTop)
        self.messages_layout.setSpacing(10)
        self.messages_layout.setContentsMargins(20, 20, 20, 20)
        self.messages_layout.addStretch()

        self.chat_scroll.setWidget(self.messages_widget)
        self.chat_splitter.addWidget(self.chat_scroll)

        # Область ввода
        input_frame = QFrame()
        input_frame.setStyleSheet("QFrame { background: #1e1e1e; border-top: 1px solid #333; padding: 10px; }")
        input_layout = QVBoxLayout(input_frame)
        input_layout.setContentsMargins(10, 10, 10, 10)
        input_layout.setSpacing(8)

        # 🖼 Превью изображения
        self.image_preview_label = QLabel()
        self.image_preview_label.setFixedHeight(100)
        self.image_preview_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.image_preview_label.setStyleSheet(
            "QLabel { background: #2d2d2d; border: 1px solid #444; border-radius: 4px; padding: 5px; }"
        )
        self.image_preview_label.hide()
        input_layout.addWidget(self.image_preview_label)

        self.input_field = QTextEdit()
        self.input_field.setPlaceholderText("Напишите сообщение... (Ctrl+V для картинки)")
        self.input_field.setMaximumHeight(300)
        self.input_field.setMinimumHeight(35)
        self.input_field.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        self.input_field.setStyleSheet(
            "QTextEdit { background: #2d2d2d; border: 1px solid #444; border-radius: 8px; padding: 8px; color: #eee; font-size: 14px; }"
        )
        self.input_field.installEventFilter(self)
        input_layout.addWidget(self.input_field)

        # Панель кнопок
        btn_bar_layout = QHBoxLayout()

        # 🎨 Кнопка генерации изображения
        self.image_gen_btn = QPushButton("🎨 Сцена")
        self.image_gen_btn.setFixedHeight(30)
        self.image_gen_btn.setToolTip(
            "Визуализировать текущую сцену\n"
            "LLM составит промпт и отправит его в ComfyUI"
        )
        self.image_gen_btn.clicked.connect(self.visualize_scene)
        self.image_gen_btn.setStyleSheet("""
                QPushButton {
                    background: #6a1b9a;
                    border-radius: 4px;
                    color: white;
                    font-weight: bold;
                    padding: 0 10px;
                }
                QPushButton:hover { background: #8e24aa; }
                QPushButton:disabled { background: #555; color: #888; }
            """)
        btn_bar_layout.addWidget(self.image_gen_btn)

        # 🆕 Применяем видимость кнопки согласно настройкам
        self.update_image_gen_visibility()

        # 🎤 Кнопка голосового ввода
        self.mic_btn = QPushButton("🎤")
        self.mic_btn.setFixedSize(30, 30)
        self.mic_btn.setToolTip("Голосовой ввод")
        self.mic_btn.setCheckable(True)
        self.mic_btn.clicked.connect(self.toggle_voice_input)  # ← ЭТА СТРОКА ОБЯЗАТЕЛЬНА
        self.mic_btn.setStyleSheet("""
            QPushButton { background: #444; border-radius: 4px; color: #ccc; }
            QPushButton:hover { background: #555; }
            QPushButton:checked { background: #d32f2f; color: white; }
        """)
        btn_bar_layout.addWidget(self.mic_btn)

        self.attach_btn = QPushButton("🖼️")
        self.attach_btn.setFixedSize(30, 30)
        self.attach_btn.setToolTip("Прикрепить изображение")
        self.attach_btn.clicked.connect(self.attach_image)
        self.attach_btn.setStyleSheet(
            "QPushButton { background: #444; border-radius: 4px; color: #ccc; } QPushButton:hover { background: #555; }"
        )
        btn_bar_layout.addWidget(self.attach_btn)
        btn_bar_layout.addStretch()

        self.clear_btn = QPushButton("Очистить")
        self.clear_btn.setFixedSize(80, 30)
        self.clear_btn.clicked.connect(self.clear_chat)
        self.clear_btn.setStyleSheet(
            "QPushButton { background: #444; border-radius: 4px; color: #ccc; } QPushButton:hover { background: #666; }"
        )
        btn_bar_layout.addWidget(self.clear_btn)

        self.stop_btn = QPushButton("Стоп")
        self.stop_btn.setFixedSize(80, 30)
        self.stop_btn.clicked.connect(self.stop_generation)
        self.stop_btn.setEnabled(False)
        self.stop_btn.setStyleSheet(
            "QPushButton { background: #d32f2f; border-radius: 4px; color: white; } QPushButton:disabled { background: #555; color: #888; }"
        )
        btn_bar_layout.addWidget(self.stop_btn)

        self.send_btn = QPushButton("Отправить")
        self.send_btn.setFixedSize(90, 30)
        self.send_btn.clicked.connect(self.send_message)
        self.send_btn.setStyleSheet(
            "QPushButton { background: #2196f3; border-radius: 4px; color: white; font-weight: bold; } QPushButton:disabled { background: #555; color: #888; }"
        )
        btn_bar_layout.addWidget(self.send_btn)

        input_layout.addLayout(btn_bar_layout)
        self.chat_splitter.addWidget(input_frame)

        # ✅ ПРОПОРЦИИ И НАЧАЛЬНЫЙ РАЗМЕР
        self.chat_splitter.setStretchFactor(0, 5)
        self.chat_splitter.setStretchFactor(1, 1)
        self.chat_splitter.setSizes([650, 120])

        layout.addWidget(self.chat_splitter)

        # --- 🖼️ Уведомление для Drag & Drop ---
        self.drag_overlay = QLabel("Отпустите, чтобы добавить изображение в чат", self)
        self.drag_overlay.setAlignment(Qt.AlignCenter)
        self.drag_overlay.setStyleSheet("""
            QLabel {
                background: rgba(0, 0, 0, 0.85);
                color: #fff;
                font-size: 20px;
                font-weight: bold;
                border-radius: 10px;
                padding: 15px 30px;
            }
        """)
        self.drag_overlay.hide()
        self.drag_overlay.setAttribute(Qt.WA_TransparentForMouseEvents)

    def eventFilter(self, obj, event):
        if obj == self.input_field:
            if event.type() == QEvent.KeyPress:
                if event.key() == Qt.Key_Return and not event.modifiers() & Qt.ShiftModifier:
                    if not self.is_generating:
                        self.send_message()
                    return True
                if event.key() == Qt.Key_V and event.modifiers() & Qt.ControlModifier:
                    if self._handle_paste():
                        return True
            elif event.type() == QEvent.DragEnter:
                self.dragEnterEvent(event)
                return True
            elif event.type() == QEvent.DragMove:
                self.dragMoveEvent(event)
                return True
            elif event.type() == QEvent.DragLeave:
                self.dragLeaveEvent(event)
                return True
            elif event.type() == QEvent.Drop:
                self.dropEvent(event)
                return True
        return super().eventFilter(obj, event)

    # --- Методы работы с изображениями ---
    def attach_image(self):
        path, _ = QFileDialog.getOpenFileName(self, "Выберите изображение", "", "Images (*.png *.jpg *.jpeg *.webp)")
        if path:
            self._process_image(QPixmap(path))

    def _handle_paste(self):
        clipboard = QApplication.clipboard()
        mime = clipboard.mimeData()
        if mime.hasImage():
            img = clipboard.image()
            if not img.isNull():
                self._process_image(QPixmap.fromImage(img))
                return True
        return False



    def _process_image(self, pixmap):
        if pixmap.isNull():
            return

        ba = QByteArray()
        buffer = QBuffer(ba)
        buffer.open(QIODevice.WriteOnly)
        pixmap.save(buffer, "PNG")
        self.pending_image_b64 = bytes(ba.toBase64()).decode('utf-8')

        scaled = pixmap.scaled(150, 100, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.image_preview_label.setPixmap(scaled)
        self.image_preview_label.show()

    def load_messages(self):
        self.msg_frames.clear()
        while self.messages_layout.count() > 1:
            item = self.messages_layout.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()

        try:
            messages = self.db.get_messages(self.chat_id, 0)
            for msg in messages:
                msg_dict = dict(msg)
                self.append_message(
                    msg_dict["role"],
                    msg_dict["content"],
                    msg_dict.get("sender_id"),
                    msg_id=msg_dict["id"],
                    image_b64=msg_dict.get("image_b64")
                )
        except Exception as e:
            QMessageBox.warning(self, "Ошибка", f"Не удалось загрузить историю:\n{e}")

        self.scroll_to_bottom()

    def append_message(self, role: str, text: str, sender_id=None, msg_id=None, is_streaming=False, image_b64=None):
        frame = QFrame()
        frame.setFrameShape(QFrame.NoFrame)
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(0, 8, 0, 8)
        layout.setSpacing(12)

        if role == "user":
            layout.addStretch()
            content_layout = QVBoxLayout()
            content_layout.setSpacing(5)

            if text:
                lbl = QLabel(text)
                lbl.setWordWrap(True)
                lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
                lbl.setMaximumWidth(600)
                lbl.setStyleSheet(
                    "QLabel { background: #1e88e5; color: #fff; padding: 10px 14px; border-radius: 16px; font-size: 14px; }"
                )
                content_layout.addWidget(lbl)

            # ✅ ВАЖНО: Обработка изображения для пользователя
            if image_b64:
                img_lbl = QLabel()
                ba = QByteArray(base64.b64decode(image_b64))
                pix = QPixmap()
                pix.loadFromData(ba)
                if not pix.isNull():
                    pix_scaled = pix.scaled(200, 150, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                    img_lbl.setPixmap(pix_scaled)
                    img_lbl.setStyleSheet("""
                        QLabel {
                            border-radius: 8px;
                            cursor: pointer;
                        }
                        QLabel:hover {
                            border: 2px solid #2196f3;
                        }
                    """)
                    img_lbl.setToolTip("Нажмите для просмотра")
                    img_lbl.setCursor(Qt.PointingHandCursor)

                    # Сохраняем base64 для передачи в диалог
                    img_lbl.setProperty("image_b64", image_b64)
                    img_lbl.mousePressEvent = lambda event, b64=image_b64: self._open_image_viewer(b64)

                    content_layout.addWidget(img_lbl)

            content_widget = QWidget()
            content_widget.setLayout(content_layout)
            layout.addWidget(content_widget)

            avatar = QLabel()
            avatar.setFixedSize(40, 40)
            avatar.setAlignment(Qt.AlignCenter)

            user_settings = self.settings.settings
            user_avatar_path = getattr(user_settings, 'user_avatar_path', '')
            if user_avatar_path and Path(user_avatar_path).exists():
                pix = QPixmap(user_avatar_path)
                avatar.setPixmap(self._make_circular_avatar(pix, 40))
                avatar.setStyleSheet("border-radius: 20px; background: transparent;")
            else:
                avatar.setText("👤")
                avatar.setStyleSheet(
                    "background: #1565c0; border-radius: 20px; color: white; font-size: 20px; border: 2px solid #1565c0;"
                )
            layout.addWidget(avatar)


        else:

            avatar = QLabel()

            avatar.setFixedSize(56, 56)

            avatar.setAlignment(Qt.AlignCenter)

            sender = next((p for p in self.participants if p["id"] == sender_id), None) if sender_id else None

            if sender:

                # Обычный персонаж

                avatar_path = sender.get("avatar_path", "")

                if avatar_path and Path(avatar_path).exists():

                    pix = QPixmap(avatar_path)

                    avatar.setPixmap(self._make_circular_avatar(pix, 56))

                    avatar.setStyleSheet("border-radius: 28px; background: transparent;")

                else:

                    avatar.setText("🤖")

                    avatar.setStyleSheet(

                        "background: #333; border-radius: 28px; color: #ccc; font-size: 28px; border: 2px solid #555;"

                    )

            else:

                # Narrator - особый стиль

                avatar.setText("")

                avatar.setStyleSheet(

                    "background: #4a148c; border-radius: 28px; color: #fff; font-size: 28px; border: 2px solid #7b1fa2;"

                )

            layout.addWidget(avatar)

            content_layout = QVBoxLayout()

            content_layout.setSpacing(4)

            if sender:

                name_lbl = QLabel(sender["name"])

                name_lbl.setStyleSheet("color: #4caf50; font-size: 13px; font-weight: bold;")

                content_layout.addWidget(name_lbl)

            else:

                # Подпись для Narrator

                name_lbl = QLabel("Рассказчик")

                name_lbl.setStyleSheet("color: #ce93d8; font-size: 13px; font-weight: bold; font-style: italic;")

                content_layout.addWidget(name_lbl)

            safe_text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            pattern = r'(\*\*(.*?)\*\*)|(\*(.*?)\*)'

            def replace_action(match):
                if match.group(2):
                    return f'<span style="color:#d4af37; font-style:italic;">{match.group(2)}</span>'
                if match.group(4):
                    return f'<span style="color:#d4af37; font-style:italic;">{match.group(4)}</span>'
                return match.group(0)

            html_content = re.sub(pattern, replace_action, safe_text)
            html_content = html_content.replace("\n", "<br>")

            lbl = QLabel(html_content)
            lbl.setWordWrap(True)
            lbl.setTextFormat(Qt.RichText)
            lbl.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse)
            lbl.setMaximumWidth(700)

            html_content = re.sub(pattern, replace_action, safe_text)
            html_content = html_content.replace("\n", "<br>")

            lbl = QLabel(html_content)
            lbl.setWordWrap(True)
            lbl.setTextFormat(Qt.RichText)
            lbl.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse)
            lbl.setMaximumWidth(700)

            s = self.settings.settings
            font_color = s.bot_text_color if hasattr(s, 'bot_text_color') else "#e0e0e0"
            font_size = s.bot_font_size if hasattr(s, 'bot_font_size') else 15
            font_family = s.bot_font_family if hasattr(s, 'bot_font_family') else "Segoe UI"

            lbl.setStyleSheet(f"""
                QLabel {{
                    background: #2d2d2d;
                    color: {font_color};
                    padding: 12px 16px;
                    border-radius: 12px;
                    font-size: {font_size}px;
                    font-family: '{font_family}';
                }}
            """)
            content_layout.addWidget(lbl)

            # ✅ ВАЖНО: Обработка изображения для бота/персонажа
            if image_b64:
                img_lbl = QLabel()
                ba = QByteArray(base64.b64decode(image_b64))
                pix = QPixmap()
                pix.loadFromData(ba)
                if not pix.isNull():
                    pix_scaled = pix.scaled(400, 300, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                    img_lbl.setPixmap(pix_scaled)
                    img_lbl.setStyleSheet("""
                        QLabel {
                            border-radius: 8px;
                            margin-top: 5px;
                            cursor: pointer;
                        }
                        QLabel:hover {
                            border: 2px solid #2196f3;
                        }
                    """)
                    img_lbl.setToolTip("Нажмите для просмотра")
                    img_lbl.setCursor(Qt.PointingHandCursor)

                    # Сохраняем base64 для передачи в диалог
                    img_lbl.setProperty("image_b64", image_b64)
                    img_lbl.mousePressEvent = lambda event, b64=image_b64: self._open_image_viewer(b64)

                    content_layout.addWidget(img_lbl)

            content_widget = QWidget()
            content_widget.setLayout(content_layout)
            layout.addWidget(content_widget)
            layout.addStretch()

        frame.setVisible(True)
        self.messages_layout.insertWidget(self.messages_layout.count() - 1, frame)
        self.msg_frames.append(frame)

        # Вызываем безопасную прокрутку после добавления любого сообщения
        self.scroll_to_bottom()
        return lbl

    def send_message(self):
        text = self.input_field.toPlainText().strip()
        if not text and not self.pending_image_b64:
            return
        if self.is_generating:
            return

        self.input_field.clear()

        # 1. Добавляем сообщение пользователя (внутри уже вызывается scroll_to_bottom)
        self.append_message("user", text, None, image_b64=self.pending_image_b64)

        try:
            self.db.add_message(self.chat_id, "user", text, branch_id=0, image_b64=self.pending_image_b64)
        except Exception:
            self.db.add_message(self.chat_id, "user", text, branch_id=0)

        self.pending_image_b64 = None
        self.image_preview_label.hide()
        self.image_preview_label.clear()

        # 2. Явно форсируем прокрутку к сообщению пользователя
        # (QTimer гарантирует, что макет уже пересчитал высоту нового блока)
        QTimer.singleShot(0, self.scroll_to_bottom)

        # 3. Запускаем генерацию (она создаст пустой блок ИИ и тоже вызовет прокрутку к нему)
        self.generate_response()

    # --- Drag & Drop ---
    def dragEnterEvent(self, event):
        if event.mimeData().hasImage() or event.mimeData().hasUrls():
            event.acceptProposedAction()
            self._show_drag_overlay()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasImage() or event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self._hide_drag_overlay()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self._hide_drag_overlay()
        event.acceptProposedAction()
        self._handle_dropped_data(event.mimeData())

    @staticmethod
    def _has_image_urls(mime_data):
        if mime_data.hasUrls():
            for url in mime_data.urls():
                path = url.toLocalFile().lower()
                if path.endswith(('.png', '.jpg', '.jpeg', '.webp', '.bmp', '.gif')):
                    return True
        return False

    def _handle_dropped_data(self, mime_data):
        if mime_data.hasImage():
            img = mime_data.imageData()
            if not img.isNull():
                self._process_image(QPixmap(img))
        elif mime_data.hasUrls():
            path = mime_data.urls()[0].toLocalFile()
            if path.lower().endswith(('.png', '.jpg', '.jpeg', '.webp', '.bmp', '.gif')):
                self._process_image(QPixmap(path))

    def _show_drag_overlay(self):
        if self.drag_overlay.isHidden():
            w, h = 400, 80
            self.drag_overlay.move((self.width() - w) // 2, (self.height() - h) // 2)
            self.drag_overlay.resize(w, h)
            self.drag_overlay.show()
            self.drag_overlay.raise_()

    def _hide_drag_overlay(self):
        if self.drag_overlay.isVisible():
            self.drag_overlay.hide()

    def generate_response(self):
        self.is_generating = True
        self.send_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.input_field.setReadOnly(True)

        try:
            settings = self.settings.settings
            if not self.participants:
                raise ValueError("В чате нет активных персонажей.")

            last_msg = self.db.conn.execute("SELECT image_b64 FROM messages WHERE chat_id=? ORDER BY id DESC LIMIT 1",
                                            (self.chat_id,)).fetchone()
            last_img = last_msg[0] if last_msg else None

            if self.is_group:
                if hasattr(self, 'dialogue_checkbox') and self.dialogue_checkbox.isChecked():
                    self.next_speaker_id = None
                    # Создаём пустой блок для ИИ (внутри вызывается scroll_to_bottom)
                    self.current_assistant_msg = self.append_message("char", "", None, is_streaming=True)
                    messages = self.build_group_dialogue_prompt(last_image_b64=last_img)
                else:
                    selected_id = self.speaker_combo.currentData()
                    if selected_id == -1:
                        selected_id = random.choice([p["id"] for p in self.participants])
                    speaker = next(p for p in self.participants if p["id"] == selected_id)
                    self.next_speaker_id = speaker["id"]
                    self.current_assistant_msg = self.append_message("char", "", speaker["id"], is_streaming=True)
                    messages = self.build_single_speaker_prompt(speaker, last_image_b64=last_img)
            else:
                speaker = self.participants[0]
                self.next_speaker_id = speaker["id"]
                self.current_assistant_msg = self.append_message("char", "", speaker["id"], is_streaming=True)
                messages = self.build_single_speaker_prompt(speaker, last_image_b64=last_img)

            # Дополнительная гарантия прокрутки именно к блоку генерации перед стартом
            QTimer.singleShot(0, self.scroll_to_bottom)

            self.client = LLMClient(settings.base_url, settings.api_key, settings.model)

            self.worker = ChatWorker(
                self.client, messages,
                temperature=settings.temperature,
                max_tokens=settings.max_tokens,
                top_p=settings.top_p,
                repetition_penalty=1.1,
                top_k=40
            )
            self.worker.token_generated.connect(self.update_streaming_message)
            self.worker.generation_finished.connect(self.finish_generation)
            self.worker.generation_error.connect(self.on_generation_error)
            self.worker.start()

        except Exception as e:
            self.on_generation_error(str(e))

    def _make_circular_avatar(self, pixmap, size=36):
        if pixmap.isNull():
            return QPixmap()
        scaled = pixmap.scaled(size, size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        target = QPixmap(size, size)
        target.fill(Qt.transparent)
        painter = QPainter(target)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QBrush(scaled))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(0, 0, size, size)
        painter.end()
        return target

    # --- 🧠 Построение промптов ---
    def build_single_speaker_prompt(self, speaker, last_image_b64=None):
        char = dict(speaker)
        system_msg = f"[System: Roleplay mode. You are {char['name']}. "
        if char.get("description"): system_msg += f" Description: {char['description']}"
        if char.get("personality"): system_msg += f" Personality: {char['personality']}"
        if self.scenario: system_msg += f"\nCurrent Situation: {self.scenario}"

        user_settings = self.settings.settings
        user_name = getattr(user_settings, 'user_name', 'User')
        user_desc = getattr(user_settings, 'user_character_desc', '')
        if user_name: system_msg += f"\nYou are interacting with {user_name}."
        if user_desc: system_msg += f"\nUser Character Profile: {user_desc}"

        if self.current_world_data:
            world_row = self.db.get_world_by_id(self.current_world_data['id'])
            if world_row:
                w = dict(world_row)
                system_msg += f"\n\n### WORLD SETTING: {w['name']} ###\n"
                if w.get('description'): system_msg += f"Description: {w['description']}\n"
                if w.get('lore_json'): system_msg += f"Lore: {w['lore_json']}\n"
                system_msg += "### END WORLD SETTING ###\n"

        system_msg += " Respond ONLY as this character.]"

        messages = [{"role": "system", "content": system_msg}]
        history = self.db.get_messages(self.chat_id, 0)

        for i, msg in enumerate(history):
            msg_dict = dict(msg)
            is_last = (i == len(history) - 1)

            if msg_dict["role"] == "user":
                content_parts = [{"type": "text", "text": msg_dict["content"]}]
                if is_last and last_image_b64:
                    content_parts.append({
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{last_image_b64}"}
                    })
                messages.append({"role": "user", "content": content_parts})
            else:
                sender_id = msg_dict.get("sender_id")
                sender_name = next((p["name"] for p in self.participants if p["id"] == sender_id), "Unknown")
                messages.append({"role": "assistant", "content": f"{sender_name}: {msg_dict['content']}"})

        return messages

    def build_group_dialogue_prompt(self, last_image_b64=None):
        participants_info = "\n".join([
            f"- {p['name']}: {p.get('description', '')} {p.get('personality', '')}"
            for p in self.participants
        ])

        system_msg = f"[System: Group Roleplay. Characters: {participants_info}. "
        system_msg += f"Scenario: {self.scenario}. "
        system_msg += "You control ALL characters. "
        system_msg += "RULES:\n"
        system_msg += "1. Each character speaks and acts in third person.\n"
        system_msg += "2. Format: CharacterName: \"Dialogue\" *action description*\n"
        system_msg += "3. Example:\n"
        system_msg += "   Anna: \"Hello!\" *waves her hand*\n"
        system_msg += "   John: \"Hi there\" *smiles and approaches*\n"
        system_msg += "4. Actions should be in asterisks (*action*).\n"
        system_msg += "5. If a character doesn't act or speak, skip them.\n]"

        if self.current_world_data:
            world_row = self.db.get_world_by_id(self.current_world_data['id'])
            if world_row:
                w = dict(world_row)
                system_msg += f"\n\n### WORLD SETTING: {w['name']} ###\n"
                if w.get('description'):
                    system_msg += f"Description: {w['description']}\n"
                if w.get('lore_json'):
                    system_msg += f"Lore: {w['lore_json']}\n"
                system_msg += "### END WORLD SETTING ###\n"

        messages = [{"role": "system", "content": system_msg}]
        history = self.db.get_messages(self.chat_id, 0)

        for i, msg in enumerate(history):
            msg_dict = dict(msg)
            is_last = (i == len(history) - 1)

            if msg_dict["role"] == "user":
                content_parts = [{"type": "text", "text": msg_dict["content"]}]
                if is_last and last_image_b64:
                    content_parts.append({
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{last_image_b64}"}
                    })
                messages.append({"role": "user", "content": content_parts})
            else:
                sender_id = msg_dict.get("sender_id")
                if sender_id:
                    sender_name = next((p["name"] for p in self.participants if p["id"] == sender_id), "Unknown")
                    messages.append({"role": "assistant", "content": f"{sender_name}: \"{msg_dict['content']}\""})
                else:
                    messages.append({"role": "assistant", "content": msg_dict["content"]})

        return messages

    def update_streaming_message(self, token: str):
        if not self._is_active or not self.current_assistant_msg:
            return

        current_text = self.current_assistant_msg.text()
        self.current_assistant_msg.setText(current_text + token)

        # Проверяем, находится ли пользователь внизу чата (с допуском 50 пикселей)
        scrollbar = self.chat_scroll.verticalScrollBar()
        is_at_bottom = scrollbar.value() >= scrollbar.maximum() - 50

        # Если пользователь внизу, плавно скроллим за новым текстом.
        if is_at_bottom:
            QTimer.singleShot(0, self._do_scroll_to_bottom)

    def finish_generation(self):
        if not self._is_active:
            return

        self.is_generating = False
        self.send_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.input_field.setReadOnly(False)
        self.input_field.setFocus()

        if self.current_assistant_msg:
            final_text = self.current_assistant_msg.text().strip()
            self.current_assistant_msg = None

            if final_text:
                try:
                    if self.is_group and hasattr(self, 'dialogue_checkbox') and self.dialogue_checkbox.isChecked():
                        # Групповой чат с диалогом
                        parts = self.parse_group_response(final_text)
                        for char_data, msg_content in parts:
                            if msg_content and char_data:
                                self.db.add_message(
                                    self.chat_id,
                                    "char",
                                    msg_content,
                                    sender_id=char_data["id"],
                                    branch_id=0
                                )
                    else:
                        # Одиночный режим или групповой без диалога
                        sid = self.next_speaker_id
                        if sid is None and self.participants:
                            sid = self.participants[0]["id"]
                        if sid:
                            self.db.add_message(
                                self.chat_id,
                                "char",
                                final_text,
                                sender_id=sid,
                                branch_id=0
                            )
                except Exception as e:
                    print(f"[ChatWidget] Error saving message: {e}")
                    import traceback
                    traceback.print_exc()

        QTimer.singleShot(0, self.load_messages)

        if self.current_assistant_msg:
            final_text = self.current_assistant_msg.text().strip()
            self.current_assistant_msg = None

            if final_text:
                try:
                    # 🆕 ВСЕГДА пытаемся распарсить групповой чат, если чекбокс включен
                    if self.is_group and hasattr(self, 'dialogue_checkbox') and self.dialogue_checkbox.isChecked():
                        parts = self.parse_group_response(final_text)

                        if parts:
                            # Сохраняем каждую часть от имени конкретного персонажа
                            for char_data, msg_content in parts:
                                if msg_content:
                                    sender_id = char_data['id'] if char_data else None
                                    self.db.add_message(self.chat_id, "char", msg_content, sender_id=sender_id,
                                                        branch_id=0)
                        else:
                            # Если парсинг не удался, сохраняем как есть (под Narrator или случайным)
                            sid = self.next_speaker_id if self.next_speaker_id else (
                                self.participants[0]['id'] if self.participants else None)
                            self.db.add_message(self.chat_id, "char", final_text, sender_id=sid, branch_id=0)
                    else:
                        # Обычный режим (один персонаж)
                        sid = self.next_speaker_id if self.next_speaker_id else (
                            self.participants[0]['id'] if self.participants else None)
                        self.db.add_message(self.chat_id, "char", final_text, sender_id=sid, branch_id=0)

                except Exception as e:
                    print(f"[ChatWidget] Error saving message: {e}")
                    import traceback
                    traceback.print_exc()

            QTimer.singleShot(0, self.load_messages)


    def on_generation_error(self, msg):
        if not self._is_active:
            return

        # Гарантированно разблокируем UI
        self.is_generating = False
        self.send_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.input_field.setReadOnly(False)
        self.input_field.setFocus()
        self.current_assistant_msg = None

        if "vision" in msg.lower() or "image" in msg.lower() or "400" in msg:
            QMessageBox.warning(self, "Vision недоступен", "Эта модель не поддерживает анализ изображений.")
        else:
            QMessageBox.critical(self, "Ошибка генерации", msg)

    def parse_group_response(self, text: str):
        """
        Парсит текст ответа LLM для группового чата.
        Возвращает список кортежей (char_data, message_content).
        """
        if not text.strip() or not self.participants:
            return []

        parts = []
        current_char = None
        current_msg_lines = []

        # Паттерн для поиска имен: [Имя]: или Имя:
        names = [p["name"] for p in self.participants]
        escaped_names = [re.escape(name) for name in names]
        name_pattern = '|'.join(escaped_names)

        # Поддерживаем: [Name]:, Name:, Name :
        pattern = re.compile(
            r"^\s*(?:\[(" + name_pattern + r")\]|(" + name_pattern + r"))\s*:\s*(.*)$",
            re.IGNORECASE
        )

        for line in text.split('\n'):
            line_stripped = line.strip()
            if not line_stripped:
                if current_msg_lines:
                    current_msg_lines.append('')
                continue

            match = pattern.match(line_stripped)
            if match:
                char_name = (match.group(1) or match.group(2)).strip()
                content = match.group(3).strip()

                # Ищем персонажа по имени
                found_char = next(
                    (p for p in self.participants if p["name"].lower() == char_name.lower()),
                    None
                )

                # Сохраняем предыдущий блок
                if current_char and current_msg_lines:
                    full_msg = '\n'.join(current_msg_lines).strip()
                    if full_msg:
                        parts.append((current_char, full_msg))

                current_char = found_char
                current_msg_lines = [content] if content else []
            else:
                # Продолжение предыдущего блока
                if current_char and line_stripped:
                    current_msg_lines.append(line_stripped)

        # Сохраняем последний блок
        if current_char and current_msg_lines:
            full_msg = '\n'.join(current_msg_lines).strip()
            if full_msg:
                parts.append((current_char, full_msg))

        # Если вообще ничего не распарсили - весь текст как первый персонаж
        if not parts and text.strip() and self.participants:
            parts.append((self.participants[0], text.strip()))

        return parts

    def _on_world_changed(self, index):
        world_id = self.world_combo.itemData(index)
        if world_id is None:
            self.current_world_data = None
            with self.db.conn:
                self.db.conn.execute("UPDATE chats SET world_id = NULL WHERE id = ?", (self.chat_id,))
            return

        world_row = next((w for w in self.worlds_cache if w['id'] == world_id), None)
        if world_row:
            self.current_world_data = dict(world_row)
            with self.db.conn:
                self.db.conn.execute("UPDATE chats SET world_id = ? WHERE id = ?", (world_id, self.chat_id))

    def clear_chat(self):
        if not self.chat_id:
            return
        if QMessageBox.question(self, "Очистить", "Удалить историю чата?") == QMessageBox.Yes:
            with self.db.conn:
                self.db.conn.execute("DELETE FROM messages WHERE chat_id=?", (self.chat_id,))
            self.load_messages()

    # ✅ ИСПРАВЛЕННАЯ ПРОКРУТКА (БЕЗ processEvents)
    def scroll_to_bottom(self):
        """Отложенная прокрутка вниз, чтобы макет успел корректно обновить размеры"""
        if self.chat_scroll:
            # 0 мс означает "выполнить в следующей итерации цикла событий",
            # когда Qt уже гарантированно пересчитал высоту всех виджетов
            QTimer.singleShot(0, self._do_scroll_to_bottom)

    def _do_scroll_to_bottom(self):
        """Непосредственное выполнение прокрутки"""
        if self.chat_scroll:
            scrollbar = self.chat_scroll.verticalScrollBar()
            scrollbar.setValue(scrollbar.maximum())

    def stop_generation(self):
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            if not self.worker.wait(2000):
                print("[ChatWidget] Worker thread timeout during stop")

        self._is_active = False
        self.is_generating = False
        self.send_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.input_field.setReadOnly(False)
        self.input_field.setFocus()
        self.current_assistant_msg = None

    def update_image_gen_visibility(self):
        """Показывает/скрывает кнопку генерации сцены в зависимости от настроек"""
        try:
            # Перечитываем настройки напрямую из файла
            settings = SettingsManager().settings
            enabled = getattr(settings, 'comfyui_enabled', False)
            self.image_gen_btn.setVisible(enabled)
            print(f"[ChatWidget] Кнопка сцены: {'видима' if enabled else 'скрыта'}")
        except Exception as e:
            print(f"[ChatWidget] Ошибка обновления видимости кнопки сцены: {e}")
            self.image_gen_btn.setVisible(False)

    def visualize_scene(self):
        """Запуск генерации изображения текущей сцены"""
        if self.image_gen_worker and self.image_gen_worker.isRunning():
            QMessageBox.information(self, "Генерация", "Идёт генерация изображения...")
            return

        settings = self.settings.settings

        # 🔍 ОТЛАДКА: смотрим, что в настройках
        print(f"[ImageGen] comfyui_url: {settings.comfyui_url}")
        print(f"[ImageGen] comfyui_checkpoint: '{settings.comfyui_checkpoint}'")
        print(f"[ImageGen] все comfyui-поля: "
              f"url={getattr(settings, 'comfyui_url', 'НЕТ')}, "
              f"ckpt={getattr(settings, 'comfyui_checkpoint', 'НЕТ')}")

        # Проверяем настройки ComfyUI
        checkpoint = getattr(settings, 'comfyui_checkpoint', '')
        if not checkpoint:
            QMessageBox.warning(
                self, "Настройки",
                "Не выбрана модель для генерации.\n\n"
                "Откройте Настройки →  Изображения → "
                "выберите модель (checkpoint) и нажмите 'Сохранить'."
            )
            return

        # ... остальной код без изменений

        # Проверяем, что ComfyUI доступен
        client = ComfyUIClient(settings.comfyui_url)
        if not client.is_available():
            QMessageBox.warning(
                self, "ComfyUI недоступен",
                f"Не удалось подключиться к ComfyUI по адресу:\n"
                f"{settings.comfyui_url}\n\n"
                "Убедитесь, что ComfyUI запущен."
            )
            return

        # Собираем контекст чата
        messages = self.db.get_messages(self.chat_id, 0)
        if not messages:
            QMessageBox.warning(self, "Пустой чат", "В чате нет сообщений для визуализации.")
            return

        # Формируем контекст с именами отправителей
        context_messages = []
        for msg in messages[-10:]:
            msg_dict = dict(msg)
            if msg_dict["role"] == "user":
                context_messages.append({
                    "role": "user",
                    "content": msg_dict["content"]
                })
            else:
                sender_id = msg_dict.get("sender_id")
                sender = next(
                    (p for p in self.participants if p["id"] == sender_id),
                    None
                )
                sender_name = sender["name"] if sender else "Character"
                context_messages.append({
                    "role": "char",
                    "sender_name": sender_name,
                    "content": msg_dict["content"]
                })

        chat_context = build_chat_context(context_messages, max_messages=10)

        # Создаём LLM клиент
        llm_client = LLMClient(
            settings.base_url,
            settings.api_key,
            settings.model
        )

        # Запускаем worker
        self.image_gen_worker = ImageGenWorker(
            chat_context=chat_context,
            comfyui_url=settings.comfyui_url,
            checkpoint=settings.comfyui_checkpoint,
            lora_path=getattr(settings, 'comfyui_lora_path', ''),
            lora_strength=getattr(settings, 'comfyui_lora_strength', 1),
            width=settings.comfyui_width,
            height=settings.comfyui_height,
            steps=settings.comfyui_steps,
            cfg=settings.comfyui_cfg,
            sampler=settings.comfyui_sampler,
            scheduler=settings.comfyui_scheduler,
            default_negative=settings.comfyui_negative_prompt,
            user_positive=getattr(settings, 'comfyui_positive_prompt', ''),
            llm_client=llm_client,
            llm_settings={
                "temperature": 0.8,
                "max_tokens": 600,
                "top_p": 0.95
            }
        )
        self.image_gen_worker.stage_changed.connect(self._on_image_stage)
        self.image_gen_worker.progress.connect(self._on_image_progress)
        self.image_gen_worker.prompt_ready.connect(self._on_prompt_ready)
        self.image_gen_worker.image_ready.connect(self._on_image_ready)
        self.image_gen_worker.error_occurred.connect(self._on_image_error)

        # Блокируем UI
        self.image_gen_btn.setEnabled(False)
        self.image_gen_btn.setText("⏳ Генерация...")
        self.send_btn.setEnabled(False)

        self.image_gen_worker.start()

    def _on_image_stage(self, stage: str):
        """Обновление этапа генерации"""
        self.image_gen_btn.setText(f"⏳ {stage}")
        self.statusBar().showMessage(stage) if hasattr(self, 'statusBar') else None
        print(f"[ImageGen] Этап: {stage}")

    def _on_image_progress(self, current: int, total: int):
        """Обновление прогресса генерации"""
        self.image_gen_btn.setText(f"⏳ Генерация: {current}/{total}")

    def _on_prompt_ready(self, positive: str, negative: str):
        """Промпт готов — логируем"""
        print(f"[ImageGen] Positive: {positive[:100]}...")
        print(f"[ImageGen] Negative: {negative[:100]}...")

    def _on_image_ready(self, image_b64: str, saved_path: str):
        """Изображение готово — вставляем в чат"""
        print(f"[ImageGen] ✅ Готово: {saved_path}")
        print(f"[ImageGen] 📊 Размер base64: {len(image_b64) if image_b64 else 0} символов")
        print(f"[ImageGen] 📝 Первые 100 символов: {image_b64[:100] if image_b64 else 'None'}")

        # Проверяем, что image_b64 не пустой
        if not image_b64:
            print("[ImageGen] ❌ image_b64 пустой!")
            QMessageBox.warning(self, "Ошибка", "Изображение не было получено от ComfyUI")
            self._reset_image_gen_ui()
            return

        # Вставляем как сообщение от системы (роль "char", sender_id=None)
        self.append_message(
            role="char",
            text="🎨 *Сцена визуализирована*",
            sender_id=None,
            image_b64=image_b64
        )

        # Сохраняем в БД
        try:
            self.db.add_message(
                self.chat_id,
                "char",
                "🎨 Сцена визуализирована",
                sender_id=None,
                branch_id=0,
                image_b64=image_b64
            )
            print("[ImageGen] 💾 Сообщение сохранено в БД")
        except Exception as e:
            print(f"[ImageGen] ❌ Ошибка сохранения в БД: {e}")

        self._reset_image_gen_ui()

    def _on_image_error(self, msg: str):
        """Ошибка генерации"""
        print(f"[ImageGen] ❌ Ошибка: {msg}")
        QMessageBox.critical(self, "Ошибка генерации", msg)
        self._reset_image_gen_ui()

    def _reset_image_gen_ui(self):
        """Возврат кнопки в исходное состояние"""
        self.image_gen_btn.setEnabled(True)
        self.image_gen_btn.setText("🎨 Сцена")
        self.send_btn.setEnabled(True)

    def _open_image_viewer(self, image_b64: str):
        """Открывает диалог просмотра изображения"""
        if not image_b64:
            return

        viewer = ImageViewerDialog(self, image_b64=image_b64)
        viewer.exec()


    def cleanup_before_close(self):
        # Останавливаем голосовой ввод
        if self.voice_worker and self.voice_worker.isRunning():
            self.voice_worker.stop()
            self.voice_worker.wait(2000)
            self.voice_worker = None
        self._is_active = False
        # В cleanup_before_close() не отключаются все сигналы
        if self.worker:
            self.worker.stop()


        # Останавливаем генерацию изображений
        if self.image_gen_worker and self.image_gen_worker.isRunning():
            self.image_gen_worker.stop()
            self.image_gen_worker.wait(2000)
            self.image_gen_worker = None

        if self.worker and self.worker.isRunning():
            self.worker.stop()
            self.worker.wait(3000)
            try:
                self.worker.token_generated.disconnect()
                self.worker.generation_finished.disconnect()
                self.worker.generation_error.disconnect()
            except TypeError:
                pass
        self.current_assistant_msg = None



    # --- 🎤 Методы голосового ввода ---
    def toggle_voice_input(self):
        print(f"[Voice] toggle_voice_input: is_listening={self.is_listening}")
        if self.is_listening:
            self.stop_voice_input()
        else:
            self.start_voice_input()

    def start_voice_input(self):
        print("[Voice] start_voice_input: запускаем worker...")
        if self.voice_worker and self.voice_worker.isRunning():
            return

        self.input_field.setReadOnly(True)
        self.send_btn.setEnabled(False)

        self.voice_worker = VoiceWorker()
        self.voice_worker.text_ready.connect(self.on_voice_text_ready)
        self.voice_worker.error_occurred.connect(self.on_voice_error)
        self.voice_worker.listening_started.connect(self.on_listening_started)
        self.voice_worker.listening_stopped.connect(self.on_listening_stopped)
        self.voice_worker.status_update.connect(self.on_voice_status)
        self.voice_worker.start()
        print("[Voice] worker.start() вызван")



    def stop_voice_input(self):
        """Останавливает worker голосового ввода"""
        if self.voice_worker:
            self.voice_worker.stop()
            if not self.voice_worker.wait(2000):
                print("[ChatWidget] Voice worker timeout during stop")
            self.voice_worker = None

    def on_voice_text_ready(self, text: str):
        """Текст распознан — вставляем в поле ввода"""
        current = self.input_field.toPlainText().strip()
        if current:
            new_text = f"{current} {text}"
        else:
            new_text = text

        self.input_field.setPlainText(new_text)
        self.input_field.setFocus()

        # Если включён режим "отправить автоматически после фразы" — раскомментируйте:
        # QTimer.singleShot(100, self.send_message)

    def on_voice_error(self, msg: str):
        """Обработка ошибки голосового ввода"""
        print(f"[Voice] Ошибка: {msg}")

        # Показываем ошибку пользователю
        QMessageBox.warning(
            self,
            "Ошибка голосового ввода",
            f"Не удалось распознать речь:\n\n{msg}"
        )

        self.stop_voice_input()

    def on_voice_status(self, status: str):
        """Обновление статуса в tooltip кнопки"""
        if self.mic_btn:
            self.mic_btn.setToolTip(status)

    def on_listening_started(self):
        self.is_listening = True
        if self.mic_btn:
            self.mic_btn.setChecked(True)
            self.mic_btn.setToolTip(" Слушаю... (нажмите для остановки)")

    def on_listening_stopped(self):
        self.is_listening = False
        if self.mic_btn:
            self.mic_btn.setChecked(False)
            self.mic_btn.setToolTip("🎤 Голосовой ввод")
        # Разблокируем интерфейс
        self.input_field.setReadOnly(False)
        self.send_btn.setEnabled(True)