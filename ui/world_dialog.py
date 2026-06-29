# ui/world_dialog.py
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QTextEdit, QPushButton, QFormLayout, QMessageBox
)
from PySide6.QtCore import Qt


class WorldDialog(QDialog):
    def __init__(self, parent=None, world_data=None):
        super().__init__(parent)
        self.world_data = world_data or {}
        self.is_editing = bool(world_data)
        self.result_data = None

        title = "Редактировать мир" if self.is_editing else "Новый мир"
        self.setWindowTitle(title)
        self.resize(500, 500)
        self.setModal(True)

        self._setup_ui()
        if self.is_editing:
            self._fill_data()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        form = QFormLayout()
        form.setSpacing(10)

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Название мира (например: Cyberpunk 2077)")
        form.addRow("Название:", self.name_input)

        self.desc_input = QTextEdit()
        self.desc_input.setPlaceholderText("Общее описание сеттинга...")
        self.desc_input.setMaximumHeight(100)
        form.addRow("Описание:", self.desc_input)

        self.lore_input = QTextEdit()
        self.lore_input.setPlaceholderText("Детальный лор, правила магии, технологии, история...")
        form.addRow("Лор / Сеттинг:", self.lore_input)

        layout.addLayout(form)
        layout.addStretch()

        btn_layout = QHBoxLayout()
        cancel_btn = QPushButton("Отмена")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)

        save_btn = QPushButton("💾 Сохранить")
        save_btn.clicked.connect(self.save_world)
        save_btn.setDefault(True)
        btn_layout.addWidget(save_btn)

        layout.addLayout(btn_layout)

    def _fill_data(self):
        self.name_input.setText(self.world_data.get("name", ""))
        self.desc_input.setPlainText(self.world_data.get("description", ""))
        self.lore_input.setPlainText(self.world_data.get("lore_json", ""))

    def save_world(self):
        name = self.name_input.text().strip()
        if not name:
            QMessageBox.warning(self, "Ошибка", "Название мира обязательно!")
            return

        self.result_data = {
            "id": self.world_data.get("id"),
            "name": name,
            "description": self.desc_input.toPlainText(),
            "lore_json": self.lore_input.toPlainText()
        }
        self.accept()