import requests
import json
from typing import Generator, Dict, Any, Optional

class LLMClient:
    def __init__(self, base_url: str, api_key: str = "", model: str = ""):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.session = requests.Session()
        self.session.headers["Content-Type"] = "application/json"
        if self.api_key:
            self.session.headers["Authorization"] = f"Bearer {self.api_key}"

    def test_connection(self) -> tuple[bool, str]:
        """Проверяет подключение и доступность моделей"""
        try:
            url = f"{self.base_url}/v1/models"
            response = self.session.get(url, timeout=5)
            response.raise_for_status()

            models_data = response.json()
            models = [m["id"] for m in models_data.get("data", [])]

            if not models:
                return True, "Подключено, но модели не найдены"

            if self.model and self.model not in models:
                available = ", ".join(models[:3])
                return True, f"Подключено. Модель '{self.model}' не найдена. Доступны: {available}..."

            return True, f"Подключено. Найдено моделей: {len(models)}"
        except requests.exceptions.ConnectionError:
            return False, "Не удалось подключиться. Проверьте URL сервера."
        except requests.exceptions.HTTPError as e:
            if response.status_code == 401:
                return False, "Ошибка авторизации. Проверьте API ключ."
            return False, f"HTTP ошибка: {response.status_code}"
        except Exception as e:
            return False, f"Ошибка: {str(e)}"

    def chat_completion(self, messages: list[Dict[str, str]], stream: bool = True, **kwargs) -> Generator[str, None, None]:
        """Генерирует ответ от LLM с поддержкой потоковой передачи"""
        url = f"{self.base_url}/v1/chat/completions"
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": stream,
            "temperature": kwargs.get("temperature", 0.8),
            "max_tokens": kwargs.get("max_tokens", 512),
            "top_p": kwargs.get("top_p", 0.9)
        }

        for key in ["repetition_penalty", "frequency_penalty", "presence_penalty"]:
            if key in kwargs:
                payload[key] = kwargs[key]

        try:
            if not stream:
                resp = self.session.post(url, json=payload, timeout=60)
                resp.raise_for_status()
                yield resp.json()["choices"][0]["message"]["content"]
                return

            with self.session.post(url, json=payload, stream=True, timeout=60) as r:
                r.raise_for_status()
                for line in r.iter_lines():
                    if not line:
                        continue
                    decoded = line.decode("utf-8")
                    if decoded.startswith("data: ") and decoded != "data: [DONE]":
                        try:
                            chunk = json.loads(decoded[6:])
                            delta = chunk["choices"][0]["delta"].get("content", "")
                            if delta:
                                yield delta
                        except (json.JSONDecodeError, KeyError):
                            continue
        except requests.exceptions.Timeout:
            raise Exception("Превышено время ожидания ответа от сервера")
        except requests.exceptions.RequestException as e:
            raise Exception(f"Ошибка подключения: {str(e)}")