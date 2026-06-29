from PySide6.QtWidgets import (
    QMainWindow, QSplitter, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QStackedWidget, QListWidget, QToolBar, QStatusBar,
    QFrame, QPushButton, QSizePolicy, QMessageBox
)
from PySide6.QtCore import Qt, QTimer
from ui.character_panel import CharacterPanel
from ui.world_panel import WorldPanel
from ui.right_panel import RightPanel


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Epica")
        self.current_character = None
        self.chat_widget = None

        # Инициализация БД
        try:
            from core.database import Database
            self.db = Database()
        except Exception as e:
            QMessageBox.critical(self, "Ошибка БД", f"Не удалось подключить базу данных:\n{e}")
            raise SystemExit(1)

        try:
            self._setup_ui()
            self._setup_toolbar()
            self._setup_statusbar()
        except Exception as e:
            QMessageBox.critical(self, "Ошибка UI", f"Критическая ошибка при создании интерфейса:\n{e}")
            raise SystemExit(1)

    def _setup_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)

        # 1. Левая панель
        self.sidebar = QListWidget()
        self.sidebar.setFixedWidth(220)
        self.sidebar.setStyleSheet("""
            QListWidget { font-size: 14px; padding: 8px; background: #1e1e1e; color: #ddd; border-right: 1px solid #333; }
            QListWidget::item:selected { background: #0d47a1; }
        """)
        self.sidebar.addItems(["  Персонажи", " 🌍 Миры и локации", " 💬 Чаты"])

        # 2. Центральная область
        self.stack = QStackedWidget()
        self.stack.setStyleSheet("background: #121212;")

        self.character_panel = CharacterPanel(self)
        self.character_panel.character_selected.connect(self.on_character_selected)
        self.stack.addWidget(self.character_panel)

        self.world_panel = WorldPanel(self)
        self.stack.addWidget(self.world_panel)

        self.chat_placeholder = self._create_placeholder(" 💬 Выберите чат или персонажа")
        self.stack.addWidget(self.chat_placeholder)

        # 3. Правая панель
        self.right_panel = RightPanel(self)
        self.right_panel.character_selected.connect(self.on_right_panel_char_selected)
        self.right_panel.group_chat_selected.connect(self.on_group_chat_selected)
        self.right_panel.group_chat_delete_requested.connect(self.delete_group_chat)
        self.right_panel.new_group_chat_requested.connect(self.create_group_chat)

        # Сборка Layout
        content_splitter = QSplitter(Qt.Horizontal)
        content_splitter.addWidget(self.stack)
        content_splitter.addWidget(self.right_panel)
        content_splitter.setSizes([800, 250])

        main_splitter = QSplitter(Qt.Horizontal)
        main_splitter.addWidget(self.sidebar)
        main_splitter.addWidget(content_splitter)
        main_splitter.setSizes([220, 1050])

        main_layout.addWidget(main_splitter)
        self.sidebar.currentRowChanged.connect(self.on_sidebar_change)

        self.character_panel = CharacterPanel(self)
        self.character_panel.character_selected.connect(self.on_character_selected)
        self.character_panel.chat_requested.connect(self.on_character_chat_requested)  # ✅ ПОДКЛЮЧИТЬ СИГНАЛ
        self.stack.addWidget(self.character_panel)

    def on_character_chat_requested(self, character_data):
        """Обработка двойного клика по персонажу -> переход в чат"""
        # 1. Обновляем текущего персонажа и тулбар
        self.current_character = character_data
        self._update_toolbar_info(character_data.get('name', 'Неизвестный'))

        # 2. Принудительно переключаем на вкладку "Чаты" (индекс 2)
        if self.sidebar.currentRow() != 2:
            self.sidebar.setCurrentRow(2)

        # 3. Открываем или создаем чат
        self._switch_to_single_chat(character_data)

    def _create_placeholder(self, text):
        frame = QFrame()
        layout = QVBoxLayout(frame)
        layout.setAlignment(Qt.AlignCenter)
        lbl = QLabel(text)
        lbl.setStyleSheet("font-size: 24px; color: #888;")
        layout.addWidget(lbl)
        return frame

    def _setup_toolbar(self):
        tb = self.addToolBar("Main")
        tb.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        tb.setMovable(False)
        tb.setStyleSheet("QToolBar { background: #2d2d2d; border-bottom: 1px solid #444; padding: 4px; }")

        settings_btn = QPushButton(" ⚙️ Настройки")
        settings_btn.setFixedWidth(140)
        settings_btn.clicked.connect(self.open_settings)
        tb.addWidget(settings_btn)

        profile_btn = QPushButton(" 👤 Профиль")
        profile_btn.setFixedWidth(100)
        profile_btn.clicked.connect(self.open_user_profile)
        tb.addWidget(profile_btn)

        tb.addSeparator()

        self.section_title_label = QLabel("Главная")
        self.section_title_label.setStyleSheet("font-size: 16px; font-weight: bold; color: #fff; padding: 0 10px;")
        tb.addWidget(self.section_title_label)

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        tb.addWidget(spacer)

        self.char_label = QLabel("Персонаж: не выбран")
        self.char_label.setStyleSheet("color: #888; font-style: italic;")
        tb.addWidget(self.char_label)

    def open_user_profile(self):
        from ui.user_profile_dialog import UserProfileDialog
        dlg = UserProfileDialog(self)
        if dlg.exec():
            self.status.showMessage(" ✅ Профиль сохранен!", 3000)

    def _setup_statusbar(self):
        self.status = QStatusBar()
        self.setStatusBar(self.status)

    # --- Event Handlers ---
    def on_character_selected(self, character_data):
        self.current_character = character_data
        name = character_data.get('name', 'Без имени')
        self._update_toolbar_info(name)

    def on_right_panel_char_selected(self, character_data):
        self.current_character = character_data
        self._update_toolbar_info(character_data.get('name', 'Неизвестный'))
        # Если мы на вкладке Чатов -> открываем/создаём одиночный чат
        if self.sidebar.currentRow() == 2:
            self._switch_to_single_chat(character_data)

    def on_group_chat_selected(self, chat_data):
        title = chat_data.get('title', 'Группа')
        self.char_label.setText(f"Группа: {title}")
        self.char_label.setStyleSheet("color: #ff9800; font-weight: bold;")

        # Сбрасываем текущего персонажа, чтобы не срабатывала логика одиночных чатов
        self.current_character = None

        if self.sidebar.currentRow() != 2:
            self.sidebar.setCurrentRow(2)

        self._open_chat_by_id(chat_data.get("id"))

    def create_group_chat(self):
        from ui.group_chat_dialog import GroupChatDialog
        dlg = GroupChatDialog(self)
        if dlg.exec():
            title, scenario, char_ids, world_id = dlg.get_data()
            if not char_ids:
                QMessageBox.warning(self, "Ошибка", "Выберите хотя бы одного персонажа")
                return

            chat_id = self.db.create_group_chat(title, scenario, char_ids, world_id)
            self.sidebar.setCurrentRow(2)
            self.right_panel.refresh()
            self._open_chat_by_id(chat_id)

    def delete_group_chat(self, chat_id):
        reply = QMessageBox.question(
            self, "Удаление", "Удалить этот групповой чат и всю историю?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.db.delete_chat(chat_id)
            self.right_panel.refresh()

            if self.chat_widget and self.chat_widget.chat_id == chat_id:
                self.chat_widget.cleanup_before_close()
                self.stack.removeWidget(self.chat_widget)
                self.chat_widget.deleteLater()
                self.chat_widget = None
                self.stack.setCurrentWidget(self.chat_placeholder)

    # --- ✅ ИСПРАВЛЕННАЯ НАВИГАЦИЯ ---
    def _switch_to_single_chat(self, character_data):
        from ui.chat_widget import ChatWidget
        character_id = character_data["id"]

        # Ищем существующий одиночный чат
        existing_chat = self.db.conn.execute("""
            SELECT c.id FROM chats c 
            JOIN chat_participants cp ON c.id = cp.chat_id 
            WHERE c.type = 'single' AND cp.character_id = ? 
            ORDER BY c.created_at DESC LIMIT 1 
        """, (character_id,)).fetchone()

        chat_id = existing_chat["id"] if existing_chat else None

        # Безопасная очистка старого виджета
        if self.chat_widget:
            self.chat_widget.cleanup_before_close()
            self.stack.removeWidget(self.chat_widget)
            self.chat_widget.deleteLater()
            self.chat_widget = None

        # Убираем placeholder если он есть
        if self.stack.indexOf(self.chat_placeholder) != -1:
            self.stack.removeWidget(self.chat_placeholder)

        # Создаём новый виджет
        if chat_id:
            self.chat_widget = ChatWidget(db=self.db, chat_id=chat_id)
        else:
            self.chat_widget = ChatWidget(db=self.db, character_data=character_data)

        # ✅ ЯВНОЕ УПРАВЛЕНИЕ СТЕКОМ
        self.stack.addWidget(self.chat_widget)
        self.stack.setCurrentIndex(2)
        self.stack.setCurrentWidget(self.chat_widget)
        self._update_toolbar_info(character_data['name'])

    def _open_chat_by_id(self, chat_id):
        if chat_id is None: return
        from ui.chat_widget import ChatWidget

        # Если уже открыт этот чат - просто переключаемся
        if self.chat_widget and self.chat_widget.chat_id == chat_id:
            self.stack.setCurrentIndex(2)
            self.stack.setCurrentWidget(self.chat_widget)
            return

        # Очистка
        if self.chat_widget:
            self.chat_widget.cleanup_before_close()
            self.stack.removeWidget(self.chat_widget)
            self.chat_widget.deleteLater()
            self.chat_widget = None

        if self.stack.indexOf(self.chat_placeholder) != -1:
            self.stack.removeWidget(self.chat_placeholder)

        # Создаём виджет
        self.chat_widget = ChatWidget(db=self.db, chat_id=chat_id)
        self.stack.addWidget(self.chat_widget)

        # ✅ ПРИНУДИТЕЛЬНОЕ ПЕРЕКЛЮЧЕНИЕ И ОБНОВЛЕНИЕ
        self.stack.setCurrentIndex(2)
        self.stack.setCurrentWidget(self.chat_widget)

        # Обновляем тулбар в зависимости от типа чата
        info = self.db.get_chat_info(chat_id)
        if info:
            info_dict = dict(info)
            if info_dict['type'] == 'group':
                self.char_label.setText(f"Группа: {info_dict.get('title', 'Чат')}")
                self.char_label.setStyleSheet("color: #ff9800; font-weight: bold;")
            else:
                self._update_toolbar_info(info_dict.get('title', 'Чат'))

    def _update_toolbar_info(self, name):
        self.char_label.setText(f"Персонаж: {name}")
        self.char_label.setStyleSheet("color: #4caf50; font-weight: bold;")

    def on_sidebar_change(self, index):
        section_names = ["Персонажи", "Миры и локации", "Чаты"]
        self.section_title_label.setText(section_names[index] if index < len(section_names) else "")
        self.stack.setCurrentIndex(index)

        if index == 2:  # Вкладка Чаты
            if self.chat_widget:
                # Чат уже открыт -> просто показываем его
                self.stack.setCurrentWidget(self.chat_widget)
            elif self.current_character:
                # Нет открытого чата, но выбран персонаж -> открываем одиночный
                self._switch_to_single_chat(self.current_character)
            else:
                # Нет чата и персонажа -> показываем заглушку
                if self.stack.indexOf(self.chat_placeholder) == -1:
                    self.stack.addWidget(self.chat_placeholder)
                self.stack.setCurrentWidget(self.chat_placeholder)

    def open_settings(self):
        from ui.settings_dialog import SettingsDialog
        dlg = SettingsDialog(self)
        if dlg.exec():
            self.status.showMessage(" ✅ Настройки сохранены!", 3000)
            # 🆕 Обновляем видимость кнопки генерации в открытом чате
            if self.chat_widget:
                try:
                    self.chat_widget.update_image_gen_visibility()
                except Exception as e:
                    print(f"[MainWindow] Ошибка обновления кнопки сцены: {e}")