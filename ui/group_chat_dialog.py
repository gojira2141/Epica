from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem,
    QPushButton, QCheckBox, QTextEdit, QMessageBox, QComboBox  # ✅ ДОБАВЛЕНО QComboBox
)
from PySide6.QtCore import Qt


class GroupChatDialog(QDialog):
    def __init__(self, parent=None, db=None):
        super().__init__(parent)
        self.setWindowTitle("Создать групповой чат")
        self.resize(450, 550)

        # ✅ Используем переданную БД
        self.db = db if db else parent.db if parent and hasattr(parent, 'db') else None
        if not self.db:
            from core.database import Database
            self.db = Database()

        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        layout.addWidget(QLabel("Название чата:"))
        self.title_input = QLineEdit()
        self.title_input.setPlaceholderText("Например: Совет Старейшин")
        layout.addWidget(self.title_input)

        layout.addWidget(QLabel("Ситуация / Контекст (виден всем):"))
        self.scenario_input = QTextEdit()
        self.scenario_input.setPlaceholderText("Опишите, где находятся персонажи и что происходит...")
        self.scenario_input.setMaximumHeight(100)
        layout.addWidget(self.scenario_input)

        layout.addWidget(QLabel("Пригласить персонажей:"))
        self.char_list = QListWidget()
        self.char_list.setStyleSheet("QListWidget { background: #1e1e1e; border: 1px solid #333; border-radius: 4px; }")

        for char in self.db.get_characters():
            item = QListWidgetItem()
            cb = QCheckBox(char["name"])
            cb.setProperty("char_id", char["id"])
            item.setSizeHint(cb.sizeHint())
            self.char_list.addItem(item)
            self.char_list.setItemWidget(item, cb)

        layout.addWidget(self.char_list)

        # 🌍 ВЫБОР МИРА
        layout.addWidget(QLabel("Выберите мир (опционально):"))
        self.world_combo = QComboBox()
        self.world_combo.addItem("Без мира", None)
        try:
            worlds = self.db.get_worlds()
            for w in worlds:
                self.world_combo.addItem(w['name'], w['id'])
        except Exception:
            pass
        layout.addWidget(self.world_combo)

        btn_layout = QHBoxLayout()
        cancel_btn = QPushButton("Отмена")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)

        create_btn = QPushButton("Создать")
        create_btn.clicked.connect(self.accept)
        create_btn.setDefault(True)
        btn_layout.addWidget(create_btn)
        layout.addLayout(btn_layout)

    def get_data(self):
        title = self.title_input.text().strip() or "Групповой чат"
        scenario = self.scenario_input.toPlainText().strip()
        selected_ids = []
        for i in range(self.char_list.count()):
            item = self.char_list.item(i)
            cb = self.char_list.itemWidget(item)
            if cb.isChecked():
                selected_ids.append(cb.property("char_id"))

        world_id = self.world_combo.currentData()  # ✅ Получаем ID выбранного мира
        return title, scenario, selected_ids, world_id  # ✅ Возвращаем 4 значения