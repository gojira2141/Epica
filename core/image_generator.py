import re
import json  # <-- ДОБАВЛЕНО для логирования workflow
import base64
import random
from pathlib import Path
from datetime import datetime
from PySide6.QtCore import QThread, Signal

from core.comfyui_client import ComfyUIClient, build_sdxl_workflow
from core.api_client import LLMClient


# =============================================================================
# СИСТЕМНЫЙ ПРОМПТ ДЛЯ LLM (СТРОГИЙ ФОРМАТ ТЕГОВ)
# =============================================================================
PROMPT_BUILDER_SYSTEM = """You are a Stable Diffusion prompt engineer. You generate ONLY comma-separated tags.

## ABSOLUTE RULES:
1. Output ONLY comma-separated tags, NO sentences, NO descriptions
2. Every tag must be 1-4 words maximum
3. Use English ONLY
4. NO full sentences like "a beautiful girl standing in the forest"
5. CORRECT: "1girl, solo, long hair, forest, sunlight, masterpiece"
6. WRONG: "A beautiful girl with long hair stands in a forest with sunlight"

## FORMAT STRUCTURE (STRICT ORDER):
quality_tags, subject_tags, appearance_tags, pose_tags, clothing_tags, environment_tags, lighting_tags, mood_tags, style_tags, composition_tags, nsfw or not.

## EXAMPLE INPUT:
"Two lovers embrace passionately in a dimly lit bedroom"

## CORRECT OUTPUT:
[POSITIVE]
masterpiece, best quality, highly detailed, ultra-detailed, 2people, couple, intimate embrace, passionate kiss, bedroom, dim lighting, soft shadows, warm atmosphere, romantic mood, cinematic lighting, volumetric light, realistic, photorealistic, 8k, detailed skin, detailed eyes

[NEGATIVE]
low quality, worst quality, bad anatomy, bad hands, missing fingers, extra limbs, blurry, watermark, text, signature, deformed, ugly, mutated, disfigured, cartoon, anime, 3d, painting

## WRONG OUTPUT (DO NOT DO THIS):
[POSITIVE]
An intimate scene between two lovers who are embracing passionately in a dimly lit bedroom with soft ambient lighting creating a romantic atmosphere...

## REMEMBER:
- Tags separated by COMMAS
- NO articles (a, an, the)
- NO verbs in full sentences
- NO long descriptions
- SHORT tags only
- Quality tags FIRST

NOW GENERATE PROMPT FOR THE SCENE:"""

# =============================================================================
# ТЕГИ С УСИЛЕННЫМ ВЕСОМ
# =============================================================================
BOOST_WEIGHTS = {
    'masterpiece': 1.3,
    'best quality': 1.3,
    'highly detailed': 1.2,
    'ultra-detailed': 1.2,
    'sharp focus': 1.1,
    'professional': 1.1,
    '8k resolution': 1.15,
    '8k': 1.15,
    'ultra-HD': 1.3,
    'impressionism': 1.3,
    'high_detail': 1.3,
    'depth of field': 1.3,
    'blurred_background': 1.0,
    'masterpiece, best quality': 1.3,
    'very aesthetic': 1.3,
    'light particles': 1.3,
    'nsfw': 1.3,
    'glow': 1.3

}

QUALITY_TAGS = {
    'masterpiece', 'best quality', 'highly detailed', 'ultra-detailed',
    'sharp focus', 'professional', '8k resolution', '8k', 'photorealistic',
    'raw photo', 'dslr', 'soft lighting', 'high quality',
    'absurdres', 'incredibly absurdres',
}


# =============================================================================
# ФУНКЦИИ ПОСТ-ОБРАБОТКИ ПРОМПТА
# =============================================================================
def enhance_prompt_structure(positive: str, negative: str) -> tuple:
    pos_tags = [t.strip() for t in positive.split(',') if t.strip()]
    neg_tags = [t.strip() for t in negative.split(',') if t.strip()]

    pos_tags = list(dict.fromkeys(pos_tags))
    neg_tags = list(dict.fromkeys(neg_tags))

    priority_tags = [t for t in pos_tags if t.lower() in QUALITY_TAGS]
    other_tags = [t for t in pos_tags if t.lower() not in QUALITY_TAGS]

    enhanced_positive = ', '.join(priority_tags + other_tags)
    enhanced_negative = ', '.join(neg_tags)

    return enhanced_positive, enhanced_negative


def add_tag_weights(positive: str) -> str:
    tags = [t.strip() for t in positive.split(',') if t.strip()]
    weighted_tags = []
    for tag in tags:
        tag_lower = tag.lower()
        if tag_lower in BOOST_WEIGHTS:
            weight = BOOST_WEIGHTS[tag_lower]
            weighted_tags.append(f"({tag}:{weight})")
        else:
            weighted_tags.append(tag)
    return ', '.join(weighted_tags)


def force_tag_format(text: str) -> str:
    comma_count = text.count(',')
    if comma_count >= 5:
        return text

    text = re.sub(r'\b(a|an|the|is|are|was|were|in|on|at|with|and|or|of)\b', '', text, flags=re.IGNORECASE)
    parts = re.split(r'[,.;]', text)
    tags = [p.strip() for p in parts if p.strip() and len(p.strip()) > 2]
    return ', '.join(tags)


# =============================================================================
# WORKER ГЕНЕРАЦИИ ИЗОБРАЖЕНИЯ
# =============================================================================
class ImageGenWorker(QThread):
    stage_changed = Signal(str)
    progress = Signal(int, int)
    prompt_ready = Signal(str, str)
    image_ready = Signal(str, str)
    error_occurred = Signal(str)

    def __init__(self, chat_context: str,
                 comfyui_url: str,
                 checkpoint: str,
                 lora_path: str = "",
                 lora_strength: float = 0.7,
                 width: int = 1024, height: int = 1024,
                 steps: int = 25, cfg: float = 3.0,
                 sampler: str = "dpmpp_2m", scheduler: str = "karras",
                 default_negative: str = "",
                 llm_client: LLMClient = None,
                 llm_settings: dict = None,
                 user_positive: str = "",
                 save_dir: str = None,
                 parent=None):
        super().__init__(parent)
        self.chat_context = chat_context
        self.comfyui_url = comfyui_url
        self.checkpoint = checkpoint
        self.lora_path = lora_path
        self.lora_strength = lora_strength
        self.width = width
        self.height = height
        self.steps = steps
        self.cfg = cfg
        self.sampler = sampler
        self.scheduler = scheduler
        self.default_negative = default_negative
        self.llm_client = llm_client
        self.llm_settings = llm_settings or {}
        self.user_positive = user_positive
        self.save_dir = save_dir or str(
            Path(__file__).parent.parent / "assets" / "generated"
        )
        self._stop_flag = False

    def stop(self):
        self._stop_flag = True

    def run(self):
        try:
            # === Этап 1: Составление промпта через LLM ===
            self.stage_changed.emit("Составляю промпт...")
            positive, negative = self._build_prompt()

            if self._stop_flag:
                return

            if not positive.strip():
                raise ValueError("LLM не смогла составить промпт")

            # === 📝 ПОЛНОЕ ЛОГИРОВАНИЕ СЫРОГО ОТВЕТА ===
            print("\n" + "=" * 80)
            print("[ImageGen]  СЫРОЙ ОТВЕТ LLM (POSITIVE):")
            print("=" * 80)
            print(positive)
            print("=" * 80)
            print("\n[ImageGen] 📝 СЫРОЙ ОТВЕТ LLM (NEGATIVE):")
            print("=" * 80)
            print(negative)
            print("=" * 80 + "\n")

            # === Этап 2: Пост-обработка промпта ===
            positive = force_tag_format(positive)
            negative = force_tag_format(negative)
            positive, negative = enhance_prompt_structure(positive, negative)
            positive = add_tag_weights(positive)

            # === 🆕 Этап 2.5: Добавление пользовательских тегов ===
            if self.user_positive.strip():
                user_tags = [t.strip() for t in self.user_positive.split(',') if t.strip()]
                llm_tags = [t.strip() for t in positive.split(',') if t.strip()]
                # Пользовательские теги идут ПЕРВЫМИ (имеют больший вес в SD)
                positive = ', '.join(user_tags + llm_tags)
                print(f"[ImageGen] 🆕 Добавлены пользовательские теги: {self.user_positive}")

            if self.default_negative.strip():
                user_neg_tags = [t.strip() for t in self.default_negative.split(',') if t.strip()]
                llm_neg_tags = [t.strip() for t in negative.split(',') if t.strip()]
                negative = ', '.join(user_neg_tags + llm_neg_tags)
                print(f"[ImageGen] 🆕 Добавлены пользовательские негативные теги: {self.default_negative}")

            # === 📝 ПОЛНОЕ ЛОГИРОВАНИЕ ФИНАЛЬНЫХ ТЕКСТОВЫХ ПРОМПТОВ ===
            print("\n" + "=" * 80)
            print("[ImageGen] ✅ ФИНАЛЬНЫЙ POSITIVE PROMPT (текст):")
            print("=" * 80)
            print(positive)
            print(f"[ImageGen] 📊 Длина: {len(positive)} символов")
            print("=" * 80 + "\n")

            print("[ImageGen] ✅ ФИНАЛЬНЫЙ NEGATIVE PROMPT (текст):")
            print("=" * 80)
            print(negative)
            print(f"[ImageGen] 📊 Длина: {len(negative)} символов")
            print("=" * 80 + "\n")

            self.prompt_ready.emit(positive, negative)

            # === Этап 3: Проверка ComfyUI ===
            self.stage_changed.emit("Проверяю ComfyUI...")
            client = ComfyUIClient(self.comfyui_url)

            if not client.is_available():
                raise ConnectionError(
                    f"ComfyUI недоступен по адресу {self.comfyui_url}. "
                    "Убедитесь, что он запущен."
                )

            # === Этап 4: Генерация ===
            self.stage_changed.emit("Генерирую изображение...")

            print(f"\n{'=' * 80}")
            print(f"[ImageGen] ⚙️ ПАРАМЕТРЫ ГЕНЕРАЦИИ:")
            print(f"{'=' * 80}")
            print(f"  • Модель (checkpoint): {self.checkpoint}")
            print(f"  • Разрешение: {self.width}×{self.height}")
            print(f"  • Шаги (steps): {self.steps}")
            print(f"  • CFG Scale: {self.cfg}")
            print(f"  • Сэмплер: {self.sampler}")
            print(f"  • Планировщик: {self.scheduler}")
            print(f"  • URL ComfyUI: {self.comfyui_url}")
            print(f"{'=' * 80}\n")

            workflow = build_sdxl_workflow(
                positive_prompt=positive,
                negative_prompt=negative or self.default_negative,
                checkpoint=self.checkpoint,
                lora_path=self.lora_path,
                lora_strength=self.lora_strength,
                width=self.width,
                height=self.height,
                steps=self.steps,
                cfg=self.cfg,
                sampler_name=self.sampler,
                scheduler=self.scheduler,
                seed=-1
            )

            # ===  ЛОГИРОВАНИЕ ПОЛНОГО WORKFLOW (ТО, ЧТО УХОДИТ В COMFYUI) ===
            print(f"\n{'=' * 80}")
            print(f"[ImageGen] 📦 ПОЛНЫЙ JSON WORKFLOW ДЛЯ COMFYUI:")
            print(f"{'=' * 80}")
            print(json.dumps(workflow, indent=2, ensure_ascii=False))
            print(f"{'=' * 80}\n")

            def on_progress(current, total):
                if not self._stop_flag:
                    self.progress.emit(current, total)

            images = client.generate(
                workflow,
                progress_callback=on_progress,
                timeout=600
            )

            if self._stop_flag:
                return

            if not images:
                raise ValueError("ComfyUI не вернул изображение")

            # === Этап 5: Сохранение ===
            self.stage_changed.emit("Сохраняю результат...")
            img_bytes = images[0]

            print(f"\n{'=' * 80}")
            print(f"[ImageGen] ✅ ГЕНЕРАЦИЯ ЗАВЕРШЕНА")
            print(f"{'=' * 80}")
            print(f"  • Получено изображение: {len(img_bytes)} байт")

            save_path = self._save_image(img_bytes)
            print(f"  • Сохранено в: {save_path}")

            img_b64 = base64.b64encode(img_bytes).decode("utf-8")
            print(f"  • Base64 размер: {len(img_b64)} символов")
            print(f"{'=' * 80}\n")

            self.image_ready.emit(img_b64, save_path)

        except Exception as e:
            if not self._stop_flag:
                print(f"\n{'=' * 80}")
                print(f"[ImageGen] ❌ ОШИБКА: {e}")
                print(f"{'=' * 80}\n")
                self.error_occurred.emit(str(e))

    def _build_prompt(self) -> tuple:
        messages = [
            {"role": "system", "content": PROMPT_BUILDER_SYSTEM},
            {"role": "user", "content": f"Scene:\n{self.chat_context}"}
        ]

        full_response = ""
        try:
            for token in self.llm_client.chat_completion(
                    messages,
                    stream=True,
                    **self.llm_settings
            ):
                if self._stop_flag:
                    return "", ""
                full_response += token
        except Exception as e:
            raise RuntimeError(f"Ошибка при запросе к LLM: {e}")

        return self._parse_prompt_response(full_response)

    @staticmethod
    def _parse_prompt_response(text: str) -> tuple:
        # <-- ДОБАВЛЕНО: Очистка от Markdown-блоков, которые часто генерирует LLM
        text = re.sub(r'^```(?:json|text)?\s*|\s*```$', '', text, flags=re.MULTILINE).strip()

        positive = ""
        negative = ""

        pos_match = re.search(
            r'\[POSITIVE\]\s*(.*?)(?=\[NEGATIVE\]|$)',
            text, re.DOTALL | re.IGNORECASE
        )
        neg_match = re.search(
            r'\[NEGATIVE\]\s*(.*?)$',
            text, re.DOTALL | re.IGNORECASE
        )

        if pos_match:
            positive = pos_match.group(1).strip()
        if neg_match:
            negative = neg_match.group(1).strip()

        if not positive:
            pos_match2 = re.search(
                r'(?:Positive|Positive\s*Prompt)\s*[:\-]\s*(.*?)(?=(?:Negative|Negative\s*Prompt)\s*[:\-]|$)',
                text, re.DOTALL | re.IGNORECASE
            )
            neg_match2 = re.search(
                r'(?:Negative|Negative\s*Prompt)\s*[:\-]\s*(.*?)$',
                text, re.DOTALL | re.IGNORECASE
            )
            if pos_match2:
                positive = pos_match2.group(1).strip()
            if neg_match2:
                negative = neg_match2.group(1).strip()

        if not positive:
            cleaned = text.strip()
            if cleaned and len(cleaned) > 20:
                positive = cleaned
                print("[ImageGen] ⚠️ Формат ответа LLM не распознан, используем весь текст")

        return positive, negative

    def _save_image(self, img_bytes: bytes) -> str:
        save_dir = Path(self.save_dir)
        save_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"epica_{timestamp}.png"
        save_path = save_dir / filename

        with open(save_path, "wb") as f:
            f.write(img_bytes)

        return str(save_path)


# =============================================================================
# ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ
# =============================================================================
def build_chat_context(messages: list, max_messages: int = 8) -> str:
    recent = messages[-max_messages:]
    lines = []
    for msg in recent:
        role = msg.get("role", "")
        content = msg.get("content", "").strip()
        if not content:
            continue

        if role == "user":
            lines.append(f"User: {content}")
        elif role == "char":
            sender = msg.get("sender_name", "Character")
            lines.append(f"{sender}: {content}")
        else:
            lines.append(f"[{role}]: {content}")

    return "\n".join(lines)