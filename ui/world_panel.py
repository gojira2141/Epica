# ui/world_panel.py
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QPushButton, QMessageBox
)
from PySide6.QtCore import Qt
from ui.world_dialog import WorldDialog


class WorldPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.db = parent.db if parent and hasattr(parent, 'db') else None
        if not self.db:
            from core.database import Database
            self.db = Database()

        self._setup_ui()
        self.refresh_worlds()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)

        title = QLabel("🌍 Миры и локации")
        title.setStyleSheet("font-size: 20px; font-weight: bold; color: #4caf50; margin-bottom: 10px;")
        layout.addWidget(title)

        btn_layout = QHBoxLayout()
        new_btn = QPushButton("➕ Новый мир")
        new_btn.clicked.connect(self.create_world)
        btn_layout.addWidget(new_btn)

        refresh_btn = QPushButton("🔄")
        refresh_btn.setFixedWidth(40)
        refresh_btn.clicked.connect(self.refresh_worlds)
        btn_layout.addWidget(refresh_btn)
        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        self.world_list = QListWidget()
        self.world_list.setStyleSheet("""
            QListWidget { background: #1e1e1e; border: 1px solid #333; border-radius: 4px; font-size: 13px; }
            QListWidget::item { padding: 10px; border-bottom: 1px solid #2d2d2d; }
            QListWidget::item:selected { background: #0d47a1; }
        """)
        self.world_list.itemDoubleClicked.connect(self.edit_world)
        layout.addWidget(self.world_list)

        # Кнопки управления
        ctrl_layout = QHBoxLayout()
        self.edit_btn = QPushButton("✏️ Редактировать")
        self.edit_btn.clicked.connect(self.edit_selected)
        self.edit_btn.setEnabled(False)
        ctrl_layout.addWidget(self.edit_btn)

        self.delete_btn = QPushButton(" Удалить")
        self.delete_btn.clicked.connect(self.delete_selected)
        self.delete_btn.setEnabled(False)
        ctrl_layout.addWidget(self.delete_btn)
        layout.addLayout(ctrl_layout)

    def refresh_worlds(self):
        self.world_list.clear()
        worlds = self.db.get_worlds()
        for w in worlds:
            item = QListWidgetItem(f"🌐 {w['name']}")
            item.setData(Qt.UserRole, dict(w))
            self.world_list.addItem(item)

        self.world_list.itemClicked.connect(lambda item: self._on_click(item))

    def _on_click(self, item):
        self.edit_btn.setEnabled(True)
        self.delete_btn.setEnabled(True)

    def create_world(self):
        dlg = WorldDialog(self)
        if dlg.exec():
            data = dlg.result_data
            self.db.add_world(data['name'], data['description'], data['lore_json'])
            self.refresh_worlds()
            QMessageBox.information(self, "Успех", "Мир создан!")

    def edit_selected(self):
        item = self.world_list.currentItem()
        if item:
            self.edit_world(item)

    def edit_world(self, item):
        data = item.data(Qt.UserRole)
        dlg = WorldDialog(self, world_data=data)
        if dlg.exec():
            res = dlg.result_data
            self.db.update_world(res['id'], res['name'], res['description'], res['lore_json'])
            self.refresh_worlds()

    def delete_selected(self):
        item = self.world_list.currentItem()
        if not item: return
        data = item.data(Qt.UserRole)

        if QMessageBox.question(self, "Удаление", f"Удалить мир '{data['name']}'?") == QMessageBox.Yes:
            self.db.delete_world(data['id'])
            self.refresh_worlds()
            self.edit_btn.setEnabled(False)
            self.delete_btn.setEnabled(False)