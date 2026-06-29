# core/constants.py
from pathlib import Path

# Вычисляем корень проекта.
# __file__ указывает на этот файл (core/constants.py).
# .parent -> поднимается в папку core/
# .parent -> поднимается в корень проекта (Epica_App/)
PROJECT_ROOT = Path(__file__).resolve().parent.parent