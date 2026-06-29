"""
Модуль голосового ввода через faster-whisper (локальное распознавание).
"""
import queue
import threading
import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel
from PySide6.QtCore import QThread, Signal


class VoiceWorker(QThread):
    """
    Поток для записи аудио с микрофона и распознавания речи.

    Сигналы:
        text_ready(str)          — распознанный текст
        error_occurred(str)      — сообщение об ошибке
        listening_started()      — начало записи
        listening_stopped()      — конец записи
        status_update(str)       — статус ("Слушаю...", "Распознаю...")

    """




    text_ready = Signal(str)
    error_occurred = Signal(str)
    listening_started = Signal()
    listening_stopped = Signal()
    status_update = Signal(str)

    # Настройки модели
    MODEL_SIZE = "base"  # tiny | base | small | medium | large-v3
    LANGUAGE = "ru"  # "ru" | "en" | "auto"
    DEVICE = "cpu"  # "cpu" | "cuda"
    COMPUTE_TYPE = "int8"  # "int8" для CPU, "float16" для CUDA

    # Параметры записи
    SAMPLE_RATE = 16000
    CHANNELS = 1
    BLOCK_DURATION = 0.1  # 100 мс на блок
    SILENCE_THRESHOLD = 0.015  # RMS ниже этого = тишина (для float32 аудио)
    SILENCE_LIMIT = 20  # 20 блоков тишины (2 сек) = конец фразы
    MIN_AUDIO_LENGTH = 0.5  # минимум 0.5 сек речи для распознавания
    BLOCK_SIZE = 1600      # SAMPLE_RATE * BLOCK_DURATION = 16000 * 0.1

    def __init__(self, parent=None):
        super().__init__(parent)
        self._stop_flag = False
        self._model = None
        self._model_lock = threading.Lock()
        self._audio_buffer = []
        self._silence_counter = 0

    def stop(self):
        """Безопасная остановка worker"""
        self._stop_flag = True

    def _load_model(self):
        """Ленивая загрузка модели (первый вызов)"""
        with self._model_lock:
            if self._model is None:
                self.status_update.emit("Загрузка модели Whisper...")
                try:
                    self._model = WhisperModel(
                        self.MODEL_SIZE,
                        device=self.DEVICE,
                        compute_type=self.COMPUTE_TYPE,
                    )
                    self.status_update.emit("Модель готова")
                except Exception as e:
                    raise RuntimeError(f"Не удалось загрузить модель: {e}")

    def run(self):
        print("[VoiceWorker] run() начался")
        try:
            self._load_model()
            print("[VoiceWorker] модель загружена")

            # Открываем поток записи
            stream = sd.InputStream(
                samplerate=self.SAMPLE_RATE,
                channels=self.CHANNELS,
                dtype="float32",  # ✅ ИСПРАВЛЕНО: float32 для Whisper
                blocksize=self.BLOCK_SIZE,
            )

            self.listening_started.emit()
            self.status_update.emit("Слушаю...")

            audio_buffer = []
            silence_counter = 0
            block_count = 0

            with stream:
                while not self._stop_flag:
                    try:
                        audio_chunk, overflowed = stream.read(self.BLOCK_SIZE)

                        if overflowed:
                            print("[VoiceWorker] ⚠️ Buffer overflow")

                        audio_1d = audio_chunk[:, 0]  # mono
                        rms = np.sqrt(np.mean(audio_1d ** 2))  # ✅ ИСПРАВЛЕНО

                        block_count += 1

                        # Логируем каждые 10 блоков (1 секунду)
                        if block_count % 10 == 0:
                            print(f"[VoiceWorker] 📊 Блок #{block_count}, RMS={rms:.4f}, тишина={silence_counter}")

                        if rms < self.SILENCE_THRESHOLD:
                            silence_counter += 1
                        else:
                            silence_counter = 0

                        audio_buffer.append(audio_1d)

                        # Проверяем конец фразы
                        total_seconds = len(audio_buffer) * self.BLOCK_DURATION
                        if ((silence_counter > self.SILENCE_LIMIT
                             and total_seconds > self.MIN_AUDIO_LENGTH)
                                or total_seconds > 10.0):
                            print(f"[VoiceWorker] 🎯 Обнаружена пауза после речи. Буфер: {len(audio_buffer)} блоков")
                            self._transcribe_current_buffer(audio_buffer)
                            audio_buffer = []
                            silence_counter = 0
                            if not self._stop_flag:
                                self.status_update.emit("Слушаю...")

                    except Exception as e:
                        print(f"[VoiceWorker] ❌ Ошибка записи: {e}")
                        self.error_occurred.emit(f"Ошибка записи: {e}")
                        break

        except Exception as e:
            print(f"[VoiceWorker] ❌ Критическая ошибка: {e}")
            self.error_occurred.emit(str(e))
        finally:
            print("[VoiceWorker] run() завершён")
            self.listening_stopped.emit()

    def _transcribe_current_buffer(self, audio_buffer):
        """Распознаёт накопленный буфер аудио"""
        if not audio_buffer:
            print("[VoiceWorker] ️ Пустой буфер")
            return

        print(f"[VoiceWorker]  Начинаю распознавание. Буфер: {len(audio_buffer)} блоков")

        try:
            audio_np = np.concatenate(audio_buffer)
            print(f"[VoiceWorker] 📐 Размер аудио: {len(audio_np)} сэмплов ({len(audio_np) / self.SAMPLE_RATE:.1f} сек)")

            self.status_update.emit("Распознаю...")

            segments, info = self._model.transcribe(
                audio_np,
                language=self.LANGUAGE,
                beam_size=5,
                vad_filter=True,
                vad_parameters=dict(
                    min_silence_duration_ms=500,
                    speech_pad_ms=200,
                ),
            )

            text = "".join(segment.text for segment in segments).strip()
            print(f"[VoiceWorker] ✅ Распознано: '{text}'")

            if text and len(text) > 2:
                self.text_ready.emit(text)
            else:
                print("[VoiceWorker] ️ Текст слишком короткий или пустой")

        except Exception as e:
            print(f"[VoiceWorker] ❌ Ошибка распознавания: {e}")
            self.error_occurred.emit(f"Ошибка распознавания: {e}")