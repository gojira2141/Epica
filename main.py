import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtGui import QFont, QIcon
from ui.main_window import MainWindow
from core.settings import SettingsManager


def exception_hook(exctype, value, traceback_obj):
    print("CRITICAL ERROR:", exctype, value)
    traceback.print_exception(exctype, value, traceback_obj)
    QMessageBox.critical(None, "Critical Error", f"An unhandled error occurred:\n{value}")
    sys.exit(1)


def main():
    sys.excepthook = exception_hook
    settings_manager = SettingsManager()

    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    # --- ✅ НАСТРОЙКА ИКОНКИ ПРИЛОЖЕНИЯ ---
    # Указываем путь к иконке относительно корня проекта
    icon_path = Path(__file__).parent / "assets" / "icon.png"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
    else:
        print(f"Warning: Icon not found at {icon_path}")
    # ---------------------------------------

    # Применяем шрифт приложения глобально
    s = settings_manager.settings
    app_font = QFont(s.font_family, s.font_size)
    app.setFont(app_font)

    try:
        window = MainWindow()
        window.resize(1200, 800)
        window.show()
    except Exception as e:
        QMessageBox.critical(None, "Startup Error", f"Failed to start app:\n{e}")
        return

    sys.exit(app.exec())


if __name__ == "__main__":
    main()