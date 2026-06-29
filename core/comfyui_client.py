"""
Клиент для работы с ComfyUI API.
Поддерживает отправку workflow, отслеживание прогресса и получение результата.
"""
import json
import uuid
import time
import urllib.request
import urllib.parse
import websocket
from pathlib import Path
from typing import Optional, Callable


class ComfyUIClient:
    """Клиент для взаимодействия с локальным ComfyUI сервером"""

    def __init__(self, server_url: str = "http://127.0.0.1:8188",
                 client_id: str = None):
        self.server_url = server_url.rstrip("/")
        self.client_id = client_id or str(uuid.uuid4())
        self._ws = None

    def is_available(self) -> bool:
        """Проверяет, запущен ли ComfyUI"""
        try:
            req = urllib.request.urlopen(f"{self.server_url}/system_stats", timeout=3)
            return req.status == 200
        except Exception:
            return False

    def get_checkpoints(self) -> list:
        """Получает список доступных чекпоинтов (моделей)"""
        try:
            req = urllib.request.urlopen(
                f"{self.server_url}/object_info/CheckpointLoaderSimple",
                timeout=5
            )
            data = json.loads(req.read())
            return data["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0]
        except Exception as e:
            print(f"[ComfyUI] Ошибка получения списка моделей: {e}")
            return []

    def get_loras(self) -> list:
        """Получает список доступных LoRA моделей"""
        try:
            req = urllib.request.urlopen(
                f"{self.server_url}/object_info/LoraLoader",
                timeout=5
            )
            data = json.loads(req.read())
            return data["LoraLoader"]["input"]["required"]["lora_name"][0]
        except Exception as e:
            print(f"[ComfyUI] Ошибка получения списка LoRA: {e}")
            return []

    def get_samplers(self) -> list:
        """Получает список доступных сэмплеров"""
        try:
            req = urllib.request.urlopen(
                f"{self.server_url}/object_info/KSampler",
                timeout=5
            )
            data = json.loads(req.read())
            return data["KSampler"]["input"]["required"]["sampler_name"][0]
        except Exception:
            return ["euler", "euler_ancestral", "dpmpp_2m", "dpmpp_2m_sde"]

    def get_schedulers(self) -> list:
        """Получает список планировщиков"""
        try:
            req = urllib.request.urlopen(
                f"{self.server_url}/object_info/KSampler",
                timeout=5
            )
            data = json.loads(req.read())
            return data["KSampler"]["input"]["required"]["scheduler"][0]
        except Exception:
            return ["normal", "karras", "exponential", "sgm_uniform"]

    def queue_prompt(self, prompt: dict) -> str:
        """
        Отправляет workflow в очередь ComfyUI.
        Возвращает prompt_id.
        """
        data = json.dumps({
            "prompt": prompt,
            "client_id": self.client_id
        }).encode("utf-8")

        req = urllib.request.Request(
            f"{self.server_url}/prompt",
            data=data,
            headers={"Content-Type": "application/json"}
        )
        resp = urllib.request.urlopen(req, timeout=10)
        result = json.loads(resp.read())
        return result["prompt_id"]

    def get_history(self, prompt_id: str) -> Optional[dict]:
        """Получает историю выполнения по prompt_id"""
        try:
            req = urllib.request.urlopen(
                f"{self.server_url}/history/{prompt_id}",
                timeout=10
            )
            data = json.loads(req.read())
            return data.get(prompt_id)
        except Exception:
            return None

    def get_image(self, filename: str, subfolder: str = "",
                  folder_type: str = "output") -> bytes:
        """Скачивает сгенерированное изображение"""
        params = urllib.parse.urlencode({
            "filename": filename,
            "subfolder": subfolder,
            "type": folder_type
        })
        req = urllib.request.urlopen(
            f"{self.server_url}/view?{params}",
            timeout=30
        )
        return req.read()

    def wait_for_completion(self, prompt_id: str,
                            progress_callback: Callable[[int, int], None] = None,
                            timeout: int = 300,
                            poll_interval: float = 0.5) -> dict:
        """
        Ожидает завершения генерации.

        :param prompt_id: ID задачи
        :param progress_callback: функция (current_step, total_steps) для обновления UI
        :param timeout: максимальное время ожидания в секундах
        :param poll_interval: интервал опроса в секундах
        :return: данные из history
        """
        start_time = time.time()

        # Пробуем WebSocket для получения прогресса
        ws_progress = {}
        try:
            self._connect_websocket(ws_progress)
        except Exception as e:
            print(f"[ComfyUI] WebSocket недоступен, используем polling: {e}")

        while time.time() - start_time < timeout:
            # Проверяем через REST API
            history = self.get_history(prompt_id)
            if history:
                # Закрываем WebSocket
                self._close_websocket()
                return history

            # Обновляем прогресс из WebSocket
            if progress_callback and ws_progress:
                value = ws_progress.get("value", 0)
                max_val = ws_progress.get("max", 0)
                if max_val > 0:
                    progress_callback(value, max_val)

            time.sleep(poll_interval)

        self._close_websocket()
        raise TimeoutError(f"ComfyUI не завершил генерацию за {timeout} сек")

    def _connect_websocket(self, progress_dict: dict):
        """Подключается к WebSocket для получения прогресса"""
        ws_url = self.server_url.replace("http://", "ws://").replace("https://", "wss://")
        ws_url = f"{ws_url}/ws?clientId={self.client_id}"

        self._ws = websocket.WebSocket()
        self._ws.connect(ws_url, timeout=5)

        # Запускаем фоновое чтение (упрощённо — читаем один раз перед опросом)
        # Для полноценного прогресса нужно читать в отдельном потоке,
        # но для простоты будем читать перед каждым polling
        self._ws_progress_dict = progress_dict

    def _read_websocket_progress(self):
        """Читает последнее сообщение из WebSocket"""
        if not self._ws:
            return
        try:
            self._ws.settimeout(0.1)
            out = self._ws.recv()
            if isinstance(out, str):
                msg = json.loads(out)
                if msg.get("type") == "progress":
                    self._ws_progress_dict.update(msg["data"])
                elif msg.get("type") == "executing":
                    if msg["data"].get("node") is None:
                        # Выполнение завершено
                        self._ws_progress_dict["done"] = True
        except websocket.WebSocketTimeoutException:
            pass
        except Exception:
            pass

    def _close_websocket(self):
        """Закрывает WebSocket соединение"""
        if self._ws:
            try:
                self._ws.close()
            except:
                pass
            self._ws = None

    def generate(self, workflow: dict,
                 progress_callback: Callable[[int, int], None] = None,
                 timeout: int = 300) -> list:
        """
        Полная генерация: отправка workflow → ожидание → получение картинок.

        :return: список байтов изображений
        """
        prompt_id = self.queue_prompt(workflow)
        print(f"[ComfyUI] Задача отправлена: {prompt_id}")

        history = self.wait_for_completion(
            prompt_id,
            progress_callback=progress_callback,
            timeout=timeout
        )

        # Извлекаем имена файлов из outputs ноды SaveImage
        images = []
        outputs = history.get("outputs", {})
        for node_id, node_output in outputs.items():
            if "images" in node_output:
                for img_info in node_output["images"]:
                    img_bytes = self.get_image(
                        img_info["filename"],
                        img_info.get("subfolder", ""),
                        img_info.get("type", "output")
                    )
                    images.append(img_bytes)

        return images


def build_sdxl_workflow(
    positive_prompt: str,
    negative_prompt: str = "",
    checkpoint: str = "sd_xl_base_1.0.safetensors",
    lora_path: str = "",
    lora_strength: float = 0.7,
    width: int = 1024,
    height: int = 1024,
    steps: int = 25,
    cfg: float = 7.0,
    sampler_name: str = "dpmpp_2m",
    scheduler: str = "karras",
    seed: int = -1
) -> dict:
    """
    Строит базовый txt2img workflow для SDXL с опциональной LoRA.
    Если seed == -1, используется случайный.
    """
    import random
    if seed == -1:
        seed = random.randint(0, 2 ** 53)

    workflow = {
        "4": {
            "class_type": "CheckpointLoaderSimple",
            "inputs": {"ckpt_name": checkpoint}
        },
        "5": {
            "class_type": "CLIPTextEncode",
            "inputs": {
                "text": positive_prompt,
                "clip": ["4", 1]
            }
        },
        "6": {
            "class_type": "CLIPTextEncode",
            "inputs": {
                "text": negative_prompt,
                "clip": ["4", 1]
            }
        },
        "7": {
            "class_type": "EmptyLatentImage",
            "inputs": {
                "width": width,
                "height": height,
                "batch_size": 1
            }
        },
        "8": {
            "class_type": "VAEDecode",
            "inputs": {
                "samples": ["3", 0],
                "vae": ["4", 2]
            }
        },
        "9": {
            "class_type": "SaveImage",
            "inputs": {
                "images": ["8", 0],
                "filename_prefix": "EpicaApp"
            }
        }
    }

    # Если указана LoRA, добавляем ноду LoraLoader
    if lora_path:
        workflow["10"] = {
            "class_type": "LoraLoader",
            "inputs": {
                "model": ["4", 0],
                "clip": ["4", 1],
                "lora_name": lora_path,
                "strength_model": lora_strength,
                "strength_clip": lora_strength
            }
        }
        # Обновляем связи: KSampler теперь берет модель и clip от LoRA
        workflow["3"] = {
            "class_type": "KSampler",
            "inputs": {
                "model": ["10", 0],
                "positive": ["5", 0],
                "negative": ["6", 0],
                "latent_image": ["7", 0],
                "seed": seed,
                "steps": steps,
                "cfg": cfg,
                "sampler_name": sampler_name,
                "scheduler": scheduler,
                "denoise": 1.0
            }
        }
    else:
        # Без LoRA: KSampler берет модель и clip напрямую от чекпоинта
        workflow["3"] = {
            "class_type": "KSampler",
            "inputs": {
                "model": ["4", 0],
                "positive": ["5", 0],
                "negative": ["6", 0],
                "latent_image": ["7", 0],
                "seed": seed,
                "steps": steps,
                "cfg": cfg,
                "sampler_name": sampler_name,
                "scheduler": scheduler,
                "denoise": 1.0
            }
        }

    return workflow