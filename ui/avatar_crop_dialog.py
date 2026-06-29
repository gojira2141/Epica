import os
import tempfile
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QSlider, QFileDialog, QMessageBox, QGroupBox
)
from PySide6.QtGui import QPixmap, QPainter, QImage
from PySide6.QtCore import Qt, QRectF, QPoint

class AvatarCropDialog(QDialog):
    """Диалог для выбора области кадрирования аватара"""
    def __init__(self, parent=None, image_path=None):
        super().__init__(parent)
        self.setWindowTitle("Кадрирование аватара")
        self.setModal(True)
        self.resize(500, 700)

        self.original_pixmap = None
        self.offset = QPoint(0, 0)
        self.scale = 1.0
        self.cropping = False
        self.last_pos = QPoint()

        self._setup_ui()
        if image_path:
            self._load_image(image_path)

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        info_label = QLabel("Выберите область для кадрирования:\n"
                           "• Мышь: перемещение\n"
                           "• Колесико: масштаб\n"
                           "• Ползунки: точная настройка")
        info_label.setAlignment(Qt.AlignCenter)
        info_label.setStyleSheet("color: #aaa; font-size: 12px; margin-bottom: 5px;")
        layout.addWidget(info_label)

        # Круглое превью для удобства выбора
        self.preview_label = QLabel("Загрузите изображение")
        self.preview_label.setAlignment(Qt.AlignCenter)
        self.preview_label.setStyleSheet("""
            QLabel {
                background: #2b2b2b;
                border: 3px solid #555;
                border-radius: 200px;
                color: #888;
                font-size: 14px;
            }
        """)
        self.preview_label.setMinimumSize(400, 400)
        self.preview_label.setMaximumSize(400, 400)
        self.preview_label.setMouseTracking(True)

        self.preview_label.mousePressEvent = self._on_mouse_press
        self.preview_label.mouseMoveEvent = self._on_mouse_move
        self.preview_label.mouseReleaseEvent = self._on_mouse_release
        self.preview_label.wheelEvent = self._on_wheel

        layout.addWidget(self.preview_label, alignment=Qt.AlignCenter)

        # Группа управления
        controls_group = QGroupBox("Настройки")
        controls_layout = QVBoxLayout(controls_group)

        zoom_layout = QHBoxLayout()
        zoom_layout.addWidget(QLabel("Масштаб:"))
        self.zoom_slider = QSlider(Qt.Horizontal)
        self.zoom_slider.setRange(50, 300)
        self.zoom_slider.setValue(100)
        self.zoom_slider.valueChanged.connect(self._on_zoom_changed)
        zoom_layout.addWidget(self.zoom_slider)
        controls_layout.addLayout(zoom_layout)

        x_layout = QHBoxLayout()
        x_layout.addWidget(QLabel("X:"))
        self.offset_x_slider = QSlider(Qt.Horizontal)
        self.offset_x_slider.setRange(-200, 200)
        self.offset_x_slider.setValue(0)
        self.offset_x_slider.valueChanged.connect(self._on_offset_changed)
        x_layout.addWidget(self.offset_x_slider)
        controls_layout.addLayout(x_layout)

        y_layout = QHBoxLayout()
        y_layout.addWidget(QLabel("Y:"))
        self.offset_y_slider = QSlider(Qt.Horizontal)
        self.offset_y_slider.setRange(-200, 200)
        self.offset_y_slider.setValue(0)
        self.offset_y_slider.valueChanged.connect(self._on_offset_changed)
        y_layout.addWidget(self.offset_y_slider)
        controls_layout.addLayout(y_layout)

        layout.addWidget(controls_group)

        # Кнопки
        btn_layout = QHBoxLayout()

        load_btn = QPushButton(" 📁 Загрузить")
        load_btn.clicked.connect(self._select_image)
        btn_layout.addWidget(load_btn)

        btn_layout.addStretch()

        cancel_btn = QPushButton("Отмена")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)

        self.save_btn = QPushButton(" 💾 Сохранить")
        self.save_btn.setEnabled(False)
        self.save_btn.clicked.connect(self.accept)
        self.save_btn.setStyleSheet(
            "QPushButton { background: #4caf50; color: white; padding: 8px 16px; border-radius: 4px; font-weight: bold; }"
            "QPushButton:hover { background: #45a049; }"
        )
        btn_layout.addWidget(self.save_btn)

        layout.addLayout(btn_layout)

    def _load_image(self, path):
        self.original_pixmap = QPixmap(path)
        if self.original_pixmap.isNull():
            QMessageBox.warning(self, "Ошибка", "Не удалось загрузить изображение")
            return

        # Сброс параметров
        self.scale = 1.0
        self.offset = QPoint(0, 0)

        # Обновляем UI
        self.zoom_slider.setValue(100)
        self._update_slider_ranges()
        self.offset_x_slider.setValue(0)
        self.offset_y_slider.setValue(0)

        self._update_preview()
        self.save_btn.setEnabled(True)

    def _select_image(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Выберите изображение", "",
            "Images (*.png *.jpg *.jpeg *.webp *.bmp)"
        )
        if file_path:
            self._load_image(file_path)

    def _update_slider_ranges(self):
        """Динамически меняет диапазон слайдеров в зависимости от масштаба."""
        if not self.original_pixmap:
            return

        view_size = 400
        current_img_w = self.original_pixmap.width() * self.scale
        current_img_h = self.original_pixmap.height() * self.scale

        max_offset_x = int((current_img_w - view_size) / 2) + 50
        max_offset_y = int((current_img_h - view_size) / 2) + 50

        min_offset_x = -max_offset_x
        min_offset_y = -max_offset_y

        if current_img_w < view_size:
            max_offset_x = int((view_size - current_img_w) / 2) + 20
            min_offset_x = -max_offset_x
        if current_img_h < view_size:
            max_offset_y = int((view_size - current_img_h) / 2) + 20
            min_offset_y = -max_offset_y

        self.offset_x_slider.blockSignals(True)
        self.offset_y_slider.blockSignals(True)

        self.offset_x_slider.setRange(min_offset_x, max_offset_x)
        self.offset_y_slider.setRange(min_offset_y, max_offset_y)

        cur_x = max(min_offset_x, min(self.offset.x(), max_offset_x))
        cur_y = max(min_offset_y, min(self.offset.y(), max_offset_y))
        self.offset.setX(cur_x)
        self.offset.setY(cur_y)

        self.offset_x_slider.setValue(cur_x)
        self.offset_y_slider.setValue(cur_y)

        self.offset_x_slider.blockSignals(False)
        self.offset_y_slider.blockSignals(False)

    def _update_preview(self):
        """Обновляет превью с круглой маской для удобства"""
        if not self.original_pixmap:
            return

        size = 400
        output = QImage(size, size, QImage.Format_ARGB32)
        output.fill(Qt.transparent)

        painter = QPainter(output)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)

        # Масштабируем
        scaled_pixmap = self.original_pixmap.scaled(
            self.original_pixmap.size() * self.scale,
            Qt.KeepAspectRatioByExpanding,
            Qt.SmoothTransformation
        )

        # Центрируем
        x = self.offset.x() + (size - scaled_pixmap.width()) / 2
        y = self.offset.y() + (size - scaled_pixmap.height()) / 2

        # Рисуем с круглой маской (только для превью!)
        painter.setClipPath(self._create_circle_path(size, size))
        painter.drawPixmap(int(x), int(y), scaled_pixmap)
        painter.end()

        self.preview_label.setPixmap(QPixmap.fromImage(output))

    def _create_circle_path(self, x, y):
        """Создает круглый путь для маски"""
        from PySide6.QtGui import QPainterPath
        path = QPainterPath()
        path.addEllipse(QRectF(0, 0, x, y))
        return path

    def _on_mouse_press(self, event):
        if event.button() == Qt.LeftButton and self.original_pixmap:
            self.cropping = True
            self.last_pos = event.pos()
            self.preview_label.setCursor(Qt.ClosedHandCursor)

    def _on_mouse_move(self, event):
        if self.cropping and self.original_pixmap:
            delta = event.pos() - self.last_pos
            self.offset += delta
            self.last_pos = event.pos()

            self.offset_x_slider.blockSignals(True)
            self.offset_y_slider.blockSignals(True)
            self.offset_x_slider.setValue(self.offset.x())
            self.offset_y_slider.setValue(self.offset.y())
            self.offset_x_slider.blockSignals(False)
            self.offset_y_slider.blockSignals(False)

            self._update_preview()

    def _on_mouse_release(self, event):
        if self.cropping:
            self.cropping = False
            self.preview_label.setCursor(Qt.ArrowCursor)

    def _on_offset_changed(self):
        new_x = self.offset_x_slider.value()
        new_y = self.offset_y_slider.value()

        if new_x != self.offset.x() or new_y != self.offset.y():
            self.offset = QPoint(new_x, new_y)
            self._update_preview()

    def _on_wheel(self, event):
        if self.original_pixmap:
            delta = event.angleDelta().y()
            step = 0.1
            old_scale = self.scale
            if delta > 0:
                self.scale = min(3.0, self.scale + step)
            else:
                self.scale = max(0.5, self.scale - step)

            if abs(old_scale - self.scale) > 0.001:
                self.zoom_slider.setValue(int(self.scale * 100))
                self._update_slider_ranges()
                self._update_preview()

    def _on_zoom_changed(self, value):
        new_scale = value / 100.0
        if abs(new_scale - self.scale) > 0.001:
            self.scale = new_scale
            self._update_slider_ranges()
            self._update_preview()

    def get_circular_avatar(self):
        if not self.original_pixmap:
            return None

        final_size = 512
        output = QImage(final_size, final_size, QImage.Format_ARGB32)
        output.fill(Qt.transparent)

        painter = QPainter(output)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)

        scaled_pixmap = self.original_pixmap.scaled(
            self.original_pixmap.size() * self.scale,
            Qt.KeepAspectRatioByExpanding,
            Qt.SmoothTransformation
        )

        scale_factor = final_size / 400.0
        x = self.offset.x() * scale_factor + (final_size - scaled_pixmap.width()) / 2
        y = self.offset.y() * scale_factor + (final_size - scaled_pixmap.height()) / 2

        painter.drawPixmap(int(x), int(y), scaled_pixmap)
        painter.end()

        # ✅ Сохраняем в постоянное место
        try:
            from pathlib import Path
            import uuid

            assets_dir = Path(__file__).resolve().parent.parent / "assets" / "avatars"
            assets_dir.mkdir(parents=True, exist_ok=True)

            unique_name = f"cropped_{uuid.uuid4().hex[:8]}.png"
            dest_path = assets_dir / unique_name

            if output.save(str(dest_path), "PNG", quality=95):
                return str(dest_path)
            else:
                QMessageBox.critical(self, "Ошибка", "Не удалось сохранить аватар")
                return None
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Ошибка сохранения: {str(e)}")
            return None