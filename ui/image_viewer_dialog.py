"""
Диалог для просмотра изображений из чата.
Поддерживает масштабирование колесиком мыши и сохранение на диск.
"""
import base64
from pathlib import Path
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFileDialog, QMessageBox, QScrollArea, QWidget
)
from PySide6.QtGui import QPixmap, QImage, QWheelEvent, QKeyEvent
from PySide6.QtCore import Qt, QByteArray


class ImageViewerDialog(QDialog):
    """Диалог для просмотра и сохранения изображений"""

    def __init__(self, parent=None, image_b64=None, image_path=None):
        super().__init__(parent)
        self.setWindowTitle("Просмотр изображения")
        self.setModal(True)
        self.resize(800, 600)

        self.original_pixmap = None
        self.current_scale = 1.0
        self.image_b64 = image_b64
        self.image_path = image_path

        self._setup_ui()

        # Загружаем изображение
        if image_b64:
            self._load_from_base64(image_b64)
        elif image_path and Path(image_path).exists():
            self._load_from_file(image_path)

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)

        # Область просмотра с прокруткой
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setStyleSheet("""
            QScrollArea {
                background: #1a1a1a;
                border: 1px solid #333;
                border-radius: 4px;
            }
        """)

        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignCenter)
        self.image_label.setStyleSheet("""
            QLabel {
                background: transparent;
                border: none;
            }
        """)
        self.image_label.setMouseTracking(True)

        # Контейнер для изображения (нужен для масштабирования)
        self.image_container = QWidget()
        container_layout = QVBoxLayout(self.image_container)
        container_layout.setContentsMargins(0, 0, 0, 0)
        container_layout.addWidget(self.image_label)

        self.scroll_area.setWidget(self.image_container)
        layout.addWidget(self.scroll_area)

        # Информация об изображении
        self.info_label = QLabel()
        self.info_label.setStyleSheet("color: #888; font-size: 12px; padding: 5px;")
        self.info_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.info_label)

        # Кнопки управления
        btn_layout = QHBoxLayout()

        zoom_in_btn = QPushButton("+")
        zoom_in_btn.setFixedSize(40, 30)
        zoom_in_btn.setToolTip("Увеличить")
        zoom_in_btn.clicked.connect(lambda: self._zoom(1.2))
        btn_layout.addWidget(zoom_in_btn)

        zoom_out_btn = QPushButton("🔍-")
        zoom_out_btn.setFixedSize(40, 30)
        zoom_out_btn.setToolTip("Уменьшить")
        zoom_out_btn.clicked.connect(lambda: self._zoom(0.8))
        btn_layout.addWidget(zoom_out_btn)

        reset_btn = QPushButton("⟲ Сброс")
        reset_btn.setFixedWidth(80)
        reset_btn.setToolTip("Сбросить масштаб")
        reset_btn.clicked.connect(self._reset_zoom)
        btn_layout.addWidget(reset_btn)

        btn_layout.addStretch()

        save_btn = QPushButton("💾 Сохранить как...")
        save_btn.setFixedWidth(140)
        save_btn.setStyleSheet("""
            QPushButton {
                background: #2196f3;
                color: white;
                border-radius: 4px;
                padding: 6px 12px;
                font-weight: bold;
            }
            QPushButton:hover { background: #1976d2; }
        """)
        save_btn.clicked.connect(self._save_image)
        btn_layout.addWidget(save_btn)

        close_btn = QPushButton("Закрыть")
        close_btn.setFixedWidth(100)
        close_btn.clicked.connect(self.reject)
        btn_layout.addWidget(close_btn)

        layout.addLayout(btn_layout)

    def _load_from_base64(self, image_b64: str):
        """Загружает изображение из base64"""
        try:
            ba = QByteArray(base64.b64decode(image_b64))
            pix = QPixmap()
            pix.loadFromData(ba)

            if not pix.isNull():
                self.original_pixmap = pix
                self._display_image()
                self.info_label.setText(
                    f"Размер: {pix.width()}×{pix.height()} px | "
                    f"Масштаб: {int(self.current_scale * 100)}%"
                )
            else:
                self.info_label.setText("❌ Не удалось загрузить изображение")
        except Exception as e:
            self.info_label.setText(f"❌ Ошибка: {e}")

    def _load_from_file(self, path: str):
        """Загружает изображение из файла"""
        pix = QPixmap(path)
        if not pix.isNull():
            self.original_pixmap = pix
            self._display_image()
            self.info_label.setText(
                f"Размер: {pix.width()}×{pix.height()} px | "
                f"Файл: {Path(path).name}"
            )
        else:
            self.info_label.setText("❌ Не удалось загрузить изображение")

    def _display_image(self):
        """Отображает изображение с текущим масштабом"""
        if not self.original_pixmap:
            return

        scaled = self.original_pixmap.scaled(
            self.original_pixmap.size() * self.current_scale,
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation
        )
        self.image_label.setPixmap(scaled)

    def _zoom(self, factor: float):
        """Масштабирование"""
        new_scale = self.current_scale * factor
        if 0.1 <= new_scale <= 5.0:
            self.current_scale = new_scale
            self._display_image()
            self.info_label.setText(
                f"Размер: {self.original_pixmap.width()}×{self.original_pixmap.height()} px | "
                f"Масштаб: {int(self.current_scale * 100)}%"
            )

    def _reset_zoom(self):
        """Сброс масштаба"""
        self.current_scale = 1.0
        self._display_image()
        self.info_label.setText(
            f"Размер: {self.original_pixmap.width()}×{self.original_pixmap.height()} px | "
            f"Масштаб: {int(self.current_scale * 100)}%"
        )

    def wheelEvent(self, event: QWheelEvent):
        """Масштабирование колесиком мыши"""
        if event.angleDelta().y() > 0:
            self._zoom(1.1)
        else:
            self._zoom(0.9)

    def keyPressEvent(self, event: QKeyEvent):
        """Обработка клавиш"""
        if event.key() == Qt.Key_Escape:
            self.reject()
        elif event.key() == Qt.Key_Plus or event.key() == Qt.Key_Equal:
            self._zoom(1.2)
        elif event.key() == Qt.Key_Minus:
            self._zoom(0.8)
        elif event.key() == Qt.Key_0:
            self._reset_zoom()
        else:
            super().keyPressEvent(event)

    def _save_image(self):
        """Сохранение изображения на диск"""
        if not self.original_pixmap:
            QMessageBox.warning(self, "Ошибка", "Нет изображения для сохранения")
            return

        # Определяем путь по умолчанию
        default_dir = str(Path.home() / "Pictures")
        default_name = f"epica_image_{Path(self.image_path).stem if self.image_path else 'export'}.png"

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Сохранить изображение",
            str(Path(default_dir) / default_name),
            "PNG Images (*.png);;JPEG Images (*.jpg *.jpeg);;All Files (*)"
        )

        if file_path:
            try:
                # Определяем формат по расширению
                ext = Path(file_path).suffix.lower()
                if ext in ['.jpg', '.jpeg']:
                    quality = 95
                    fmt = "JPEG"
                else:
                    quality = -1  # PNG не использует quality
                    fmt = "PNG"

                if self.original_pixmap.save(file_path, fmt, quality):
                    QMessageBox.information(
                        self,
                        "Успех",
                        f"✅ Изображение сохранено:\n{file_path}"
                    )
                else:
                    QMessageBox.critical(
                        self,
                        "Ошибка",
                        "Не удалось сохранить изображение"
                    )
            except Exception as e:
                QMessageBox.critical(
                    self,
                    "Ошибка",
                    f"Ошибка при сохранении:\n{e}"
                )