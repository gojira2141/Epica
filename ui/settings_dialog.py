from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QDoubleSpinBox, QSpinBox, QPushButton,
    QComboBox, QFormLayout, QMessageBox, QGroupBox,
    QTabWidget, QWidget, QColorDialog, QCheckBox, QTextEdit
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase, QColor
from core.settings import SettingsManager
from core.api_client import LLMClient


class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Настройки")
        self.setModal(True)
        self.resize(600, 600)
        self.settings_manager = SettingsManager()
        self._setup_ui()
        self._load_settings()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # Вкладки
        tabs = QTabWidget()

        # --- Вкладка 1: API ---
        api_tab = QWidget()
        api_layout = QVBoxLayout(api_tab)

        api_group = QGroupBox("API Сервер")
        api_form = QFormLayout()

        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("http://localhost:1234")
        api_form.addRow("URL:", self.url_input)

        self.key_input = QLineEdit()
        self.key_input.setEchoMode(QLineEdit.Password)
        self.key_input.setPlaceholderText("Оставьте пустым для LM Studio")
        api_form.addRow("API Ключ:", self.key_input)

        self.model_input = QLineEdit()
        self.model_input.setPlaceholderText("Например: llama-3")
        api_form.addRow("Модель:", self.model_input)

        api_group.setLayout(api_form)
        api_layout.addWidget(api_group)
        api_layout.addStretch()

        tabs.addTab(api_tab, " API")

        # --- Вкладка 2: Генерация ---
        gen_tab = QWidget()
        gen_layout = QVBoxLayout(gen_tab)

        gen_group = QGroupBox("Параметры генерации")
        gen_form = QFormLayout()

        self.temp_spin = QDoubleSpinBox()
        self.temp_spin.setRange(0.0, 2.0)
        self.temp_spin.setSingleStep(0.1)
        gen_form.addRow("Temperature:", self.temp_spin)

        self.top_p_spin = QDoubleSpinBox()
        self.top_p_spin.setRange(0.0, 1.0)
        self.top_p_spin.setSingleStep(0.1)
        gen_form.addRow("Top P:", self.top_p_spin)

        self.max_tokens_spin = QSpinBox()
        self.max_tokens_spin.setRange(1, 4096)
        gen_form.addRow("Max Tokens:", self.max_tokens_spin)

        gen_group.setLayout(gen_form)
        gen_layout.addWidget(gen_group)
        gen_layout.addStretch()

        tabs.addTab(gen_tab, "⚙️ Генерация")

        # --- Вкладка 3: Шрифты и Текст ---
        font_tab = QWidget()
        font_layout = QVBoxLayout(font_tab)

        ui_group = QGroupBox("Интерфейс приложения")
        ui_form = QFormLayout()

        self.app_font_combo = QComboBox()
        self.app_font_combo.addItems(QFontDatabase.families())
        ui_form.addRow("Шрифт интерфейса:", self.app_font_combo)

        self.app_font_size_spin = QSpinBox()
        self.app_font_size_spin.setRange(8, 24)
        ui_form.addRow("Размер:", self.app_font_size_spin)

        ui_group.setLayout(ui_form)
        font_layout.addWidget(ui_group)

        bot_group = QGroupBox("Текст ответов бота")
        bot_form = QFormLayout()

        self.bot_font_combo = QComboBox()
        self.bot_font_combo.addItems(QFontDatabase.families())
        bot_form.addRow("Шрифт ответов:", self.bot_font_combo)

        self.bot_font_size_spin = QSpinBox()
        self.bot_font_size_spin.setRange(8, 24)
        bot_form.addRow("Размер:", self.bot_font_size_spin)

        color_layout = QHBoxLayout()
        self.bot_color_btn = QPushButton("Выбрать цвет...")
        self.bot_color_btn.setFixedWidth(120)
        self.bot_color_btn.clicked.connect(self._select_bot_color)
        self.bot_color_preview = QLabel("Пример")
        self.bot_color_preview.setFixedSize(30, 30)
        self.bot_color_preview.setStyleSheet("border: 1px solid #555; border-radius: 4px;")
        color_layout.addWidget(self.bot_color_btn)
        color_layout.addWidget(self.bot_color_preview)
        bot_form.addRow("Цвет текста:", color_layout)

        bot_group.setLayout(bot_form)
        font_layout.addWidget(bot_group)
        font_layout.addStretch()

        tabs.addTab(font_tab, "🎨 Шрифты и Текст")

        # --- Вкладка 4: 🎨 Изображения (ComfyUI) ---
        img_tab = QWidget()
        img_layout = QVBoxLayout(img_tab)

        # 🆕 Главный переключатель генерации сцен
        self.comfy_enabled_checkbox = QCheckBox("Включить генерацию сцен")
        self.comfy_enabled_checkbox.setToolTip(
            "Если включено, в чате появится кнопка '🎨 Сцена' для визуализации.\n"
            "Требует запущенный ComfyUI сервер."
        )
        self.comfy_enabled_checkbox.setStyleSheet("""
            QCheckBox {
                color: #fff;
                font-size: 14px;
                font-weight: bold;
                padding: 8px 10px;
                background: #2d2d2d;
                border: 1px solid #444;
                border-radius: 6px;
                margin-bottom: 10px;
                
            }
            QCheckBox:hover { background: #3a3a3a; border-color: #666; }
            QCheckBox::indicator {
                width: 18px; height: 18px; border-radius: 3px;
                border: 2px solid #666; background: #1e1e1e;
            }
            QCheckBox::indicator:checked { background: #4caf50; border-color: #4caf50; }
        """)
        img_layout.addWidget(self.comfy_enabled_checkbox)

        comfy_group = QGroupBox("ComfyUI сервер")
        comfy_form = QFormLayout()

        self.comfy_url_input = QLineEdit()
        self.comfy_url_input.setPlaceholderText("http://127.0.0.1:8188")
        comfy_form.addRow("URL ComfyUI:", self.comfy_url_input)

        self.comfy_test_btn = QPushButton("🔍 Проверить соединение")
        self.comfy_test_btn.setFixedWidth(180)
        self.comfy_test_btn.clicked.connect(self._test_comfyui)
        comfy_form.addRow("", self.comfy_test_btn)

        comfy_group.setLayout(comfy_form)
        img_layout.addWidget(comfy_group)

        gen_group = QGroupBox("Параметры генерации")
        gen_form = QFormLayout()

        self.comfy_checkpoint_combo = QComboBox()
        self.comfy_checkpoint_combo.setEditable(True)
        self.comfy_checkpoint_combo.setMinimumWidth(250)
        gen_form.addRow("Модель (checkpoint):", self.comfy_checkpoint_combo)

        self.comfy_refresh_btn = QPushButton("🔄 Обновить список")
        self.comfy_refresh_btn.setFixedWidth(150)
        self.comfy_refresh_btn.clicked.connect(self._refresh_comfyui_checkpoints)
        gen_form.addRow("", self.comfy_refresh_btn)

        # 🆕 LoRA секция
        lora_group = QGroupBox("LoRA (опционально)")
        lora_form = QFormLayout()

        self.comfy_lora_combo = QComboBox()
        self.comfy_lora_combo.setEditable(True)
        self.comfy_lora_combo.setMinimumWidth(250)
        self.comfy_lora_combo.addItem("Без LoRA", "")
        lora_form.addRow("LoRA модель:", self.comfy_lora_combo)

        self.comfy_lora_refresh_btn = QPushButton("🔄 Обновить список")
        self.comfy_lora_refresh_btn.setFixedWidth(150)
        self.comfy_lora_refresh_btn.clicked.connect(self._refresh_comfyui_loras)
        lora_form.addRow("", self.comfy_lora_refresh_btn)

        self.comfy_lora_strength_spin = QDoubleSpinBox()
        self.comfy_lora_strength_spin.setRange(0.0, 10.0)
        self.comfy_lora_strength_spin.setSingleStep(0.05)
        self.comfy_lora_strength_spin.setValue(0.7)
        self.comfy_lora_strength_spin.setToolTip("Сила воздействия LoRA (0.0 - 10)")
        lora_form.addRow("Сила LoRA:", self.comfy_lora_strength_spin)

        lora_group.setLayout(lora_form)
        gen_form.addRow(lora_group)

        # Разрешение
        res_layout = QHBoxLayout()
        self.comfy_width_spin = QSpinBox()
        self.comfy_width_spin.setRange(512, 2048)
        self.comfy_width_spin.setSingleStep(64)
        res_layout.addWidget(QLabel("Ширина:"))
        res_layout.addWidget(self.comfy_width_spin)
        res_layout.addSpacing(10)
        self.comfy_height_spin = QSpinBox()
        self.comfy_height_spin.setRange(512, 2048)
        self.comfy_height_spin.setSingleStep(64)
        res_layout.addWidget(QLabel("Высота:"))
        res_layout.addWidget(self.comfy_height_spin)
        res_layout.addStretch()
        gen_form.addRow("Разрешение:", res_layout)

        self.comfy_steps_spin = QSpinBox()
        self.comfy_steps_spin.setRange(1, 100)
        gen_form.addRow("Шаги (steps):", self.comfy_steps_spin)

        self.comfy_cfg_spin = QDoubleSpinBox()
        self.comfy_cfg_spin.setRange(1.0, 30.0)
        self.comfy_cfg_spin.setSingleStep(0.5)
        gen_form.addRow("CFG Scale:", self.comfy_cfg_spin)

        self.comfy_sampler_combo = QComboBox()
        self.comfy_sampler_combo.addItems([
            "euler", "euler_ancestral", "dpmpp_2m", "dpmpp_2m_sde",
            "dpmpp_sde", "dpmpp_3m_sde", "uni_pc", "lms", "heun"
        ])
        gen_form.addRow("Сэмплер:", self.comfy_sampler_combo)

        self.comfy_scheduler_combo = QComboBox()
        self.comfy_scheduler_combo.addItems([
            "normal", "karras", "exponential", "sgm_uniform", "simple", "ddim_uniform"
        ])
        gen_form.addRow("Планировщик:", self.comfy_scheduler_combo)

        gen_group.setLayout(gen_form)
        img_layout.addWidget(gen_group)

        # 🆕 Позитивный промпт
        pos_group = QGroupBox("Позитивный промпт (всегда добавляется в начало)")
        pos_layout = QVBoxLayout()
        self.comfy_positive_input = QTextEdit()
        self.comfy_positive_input.setPlaceholderText(
            "masterpiece, best quality, highly detailed, 8k, photorealistic, ..."
        )
        self.comfy_positive_input.setMaximumHeight(80)
        self.comfy_positive_input.setToolTip(
            "Эти теги будут добавлены в начало промпта, который составляет LLM.\n"
            "Используйте для фиксации стиля, качества или обязательных элементов."
        )
        pos_layout.addWidget(self.comfy_positive_input)
        pos_group.setLayout(pos_layout)
        img_layout.addWidget(pos_group)

        # Негативный промпт
        neg_group = QGroupBox("Negative prompt по умолчанию")
        neg_layout = QVBoxLayout()
        self.comfy_negative_input = QTextEdit()
        self.comfy_negative_input.setPlaceholderText("3d, worst quality, low quality, ...")
        self.comfy_negative_input.setMaximumHeight(80)
        neg_layout.addWidget(self.comfy_negative_input)
        neg_group.setLayout(neg_layout)
        img_layout.addWidget(neg_group)

        img_layout.addStretch()
        tabs.addTab(img_tab, "🎨 Изображения")

        layout.addWidget(tabs)

        # --- Кнопки ---
        btn_layout = QHBoxLayout()

        self.test_btn = QPushButton("🔍 Тест API")
        self.test_btn.clicked.connect(self.test_connection)
        btn_layout.addWidget(self.test_btn)

        btn_layout.addStretch()

        self.save_btn = QPushButton("💾 Сохранить")
        self.save_btn.clicked.connect(self.accept)
        self.save_btn.setDefault(True)
        btn_layout.addWidget(self.save_btn)

        cancel_btn = QPushButton("Отмена")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)

        layout.addLayout(btn_layout)

        self.status_label = QLabel()
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setStyleSheet("color: #888; font-style: italic;")
        layout.addWidget(self.status_label)

    def _select_bot_color(self):
        color = QColorDialog.getColor()
        if color.isValid():
            self.bot_text_color = color.name()
            self.bot_color_preview.setStyleSheet(
                f"background: {color.name()}; border: 1px solid #555; border-radius: 4px;"
            )

    def _load_settings(self):
        s = self.settings_manager.settings

        # API
        self.url_input.setText(s.base_url)
        self.key_input.setText(s.api_key)
        self.model_input.setText(s.model)

        # Generation
        self.temp_spin.setValue(s.temperature)
        self.top_p_spin.setValue(s.top_p)
        self.max_tokens_spin.setValue(s.max_tokens)

        # UI Fonts
        idx = self.app_font_combo.findText(s.font_family)
        if idx >= 0: self.app_font_combo.setCurrentIndex(idx)
        self.app_font_size_spin.setValue(s.font_size)

        # Bot Fonts
        idx = self.bot_font_combo.findText(s.bot_font_family)
        if idx >= 0: self.bot_font_combo.setCurrentIndex(idx)
        self.bot_font_size_spin.setValue(s.bot_font_size)

        # Bot Color
        self.bot_text_color = s.bot_text_color
        self.bot_color_preview.setStyleSheet(
            f"background: {s.bot_text_color}; border: 1px solid #555; border-radius: 4px;"
        )

        # Загрузка состояния переключателя генерации
        self.comfy_enabled_checkbox.setChecked(getattr(s, 'comfyui_enabled', False))

        # ComfyUI
        self.comfy_url_input.setText(s.comfyui_url)
        self.comfy_width_spin.setValue(s.comfyui_width)
        self.comfy_height_spin.setValue(s.comfyui_height)
        self.comfy_steps_spin.setValue(s.comfyui_steps)
        self.comfy_cfg_spin.setValue(s.comfyui_cfg)

        idx = self.comfy_sampler_combo.findText(s.comfyui_sampler)
        if idx >= 0:
            self.comfy_sampler_combo.setCurrentIndex(idx)

        idx = self.comfy_scheduler_combo.findText(s.comfyui_scheduler)
        if idx >= 0:
            self.comfy_scheduler_combo.setCurrentIndex(idx)

        self.comfy_negative_input.setPlainText(s.comfyui_negative_prompt)

        # Загрузка позитивного промпта
        if hasattr(s, 'comfyui_positive_prompt'):
            self.comfy_positive_input.setPlainText(s.comfyui_positive_prompt)

        # Загрузка LoRA настроек
        if hasattr(s, 'comfyui_lora_path'):
            lora_path = s.comfyui_lora_path
            if lora_path:
                idx = self.comfy_lora_combo.findText(lora_path)
                if idx >= 0:
                    self.comfy_lora_combo.setCurrentIndex(idx)
                else:
                    self.comfy_lora_combo.setEditText(lora_path)
            else:
                self.comfy_lora_combo.setCurrentIndex(0)  # "Без LoRA"

        if hasattr(s, 'comfyui_lora_strength'):
            self.comfy_lora_strength_spin.setValue(s.comfyui_lora_strength)

        # Чекпоинт — устанавливаем после загрузки списка
        if s.comfyui_checkpoint:
            idx = self.comfy_checkpoint_combo.findText(s.comfyui_checkpoint)
            if idx >= 0:
                self.comfy_checkpoint_combo.setCurrentIndex(idx)
            else:
                self.comfy_checkpoint_combo.setEditText(s.comfyui_checkpoint)

    def _test_comfyui(self):
        """Проверка соединения с ComfyUI"""
        from core.comfyui_client import ComfyUIClient
        url = self.comfy_url_input.text().strip() or "http://127.0.0.1:8188"
        client = ComfyUIClient(url)
        if client.is_available():
            QMessageBox.information(self, "ComfyUI", "✅ ComfyUI доступен!")
            self._refresh_comfyui_checkpoints()
        else:
            QMessageBox.warning(
                self, "ComfyUI",
                f"❌ ComfyUI недоступен по адресу:\n{url}\n\n"
                "Убедитесь, что ComfyUI запущен."
            )

    def _refresh_comfyui_checkpoints(self):
        """Обновить список моделей в ComboBox"""
        from core.comfyui_client import ComfyUIClient
        url = self.comfy_url_input.text().strip() or "http://127.0.0.1:8188"
        client = ComfyUIClient(url)
        checkpoints = client.get_checkpoints()
        if checkpoints:
            current = self.comfy_checkpoint_combo.currentText()
            self.comfy_checkpoint_combo.clear()
            self.comfy_checkpoint_combo.addItems(checkpoints)
            # Восстанавливаем выбор
            idx = self.comfy_checkpoint_combo.findText(current)
            if idx >= 0:
                self.comfy_checkpoint_combo.setCurrentIndex(idx)
            QMessageBox.information(
                self, "ComfyUI",
                f"Найдено моделей: {len(checkpoints)}"
            )
        else:
            QMessageBox.warning(
                self, "ComfyUI",
                "Не удалось получить список моделей.\n"
                "Проверьте, что ComfyUI запущен."
            )

    def _refresh_comfyui_loras(self):
        """Обновить список LoRA моделей"""
        from core.comfyui_client import ComfyUIClient
        url = self.comfy_url_input.text().strip() or "http://127.0.0.1:8188"
        client = ComfyUIClient(url)
        loras = client.get_loras()
        if loras:
            current = self.comfy_lora_combo.currentText()
            self.comfy_lora_combo.clear()
            self.comfy_lora_combo.addItem("Без LoRA", "")
            self.comfy_lora_combo.addItems(loras)
            # Восстанавливаем выбор
            idx = self.comfy_lora_combo.findText(current)
            if idx >= 0:
                self.comfy_lora_combo.setCurrentIndex(idx)
            QMessageBox.information(
                self, "ComfyUI",
                f"Найдено LoRA моделей: {len(loras)}"
            )
        else:
            QMessageBox.warning(
                self, "ComfyUI",
                "Не удалось получить список LoRA моделей.\n"
                "Проверьте, что ComfyUI запущен."
            )

    def test_connection(self):
        url = self.url_input.text() or "http://localhost:1234"
        key = self.key_input.text()
        try:
            client = LLMClient(url, key)
            ok, msg = client.test_connection()
            self.status_label.setText(msg)
            self.status_label.setStyleSheet("color: #4caf50;" if ok else "color: #f44336;")
        except Exception as e:
            self.status_label.setText(f"Ошибка: {str(e)}")
            self.status_label.setStyleSheet("color: #f44336;")

    def accept(self):
        s = self.settings_manager.settings

        # API
        s.base_url = self.url_input.text() or "http://localhost:1234"
        s.api_key = self.key_input.text()
        s.model = self.model_input.text()

        # Generation
        s.temperature = self.temp_spin.value()
        s.top_p = self.top_p_spin.value()
        s.max_tokens = self.max_tokens_spin.value()

        # UI
        s.font_family = self.app_font_combo.currentText()
        s.font_size = self.app_font_size_spin.value()

        # Bot
        s.bot_font_family = self.bot_font_combo.currentText()
        s.bot_font_size = self.bot_font_size_spin.value()
        s.bot_text_color = self.bot_text_color if hasattr(self, 'bot_text_color') else "#e0e0e0"

        # Сохранение состояния переключателя генерации
        s.comfyui_enabled = self.comfy_enabled_checkbox.isChecked()



        # ComfyUI
        s.comfyui_url = self.comfy_url_input.text().strip() or "http://127.0.0.1:8188"
        s.comfyui_checkpoint = self.comfy_checkpoint_combo.currentText().strip()
        s.comfyui_width = self.comfy_width_spin.value()
        s.comfyui_height = self.comfy_height_spin.value()
        s.comfyui_steps = self.comfy_steps_spin.value()
        s.comfyui_cfg = self.comfy_cfg_spin.value()
        s.comfyui_sampler = self.comfy_sampler_combo.currentText()
        s.comfyui_scheduler = self.comfy_scheduler_combo.currentText()
        s.comfyui_negative_prompt = self.comfy_negative_input.toPlainText().strip()

        # Сохранение позитивного промпта
        s.comfyui_positive_prompt = self.comfy_positive_input.toPlainText().strip()

        # Сохранение LoRA настроек
        lora_text = self.comfy_lora_combo.currentText().strip()
        s.comfyui_lora_path = lora_text if lora_text != "Без LoRA" else ""
        s.comfyui_lora_strength = self.comfy_lora_strength_spin.value()

        self.settings_manager.save()
        QMessageBox.information(self, "Успех", "Настройки сохранены. Перезапустите приложение.")
        super().accept()