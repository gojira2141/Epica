import json
from pathlib import Path
from dataclasses import dataclass, asdict

from core.constants import PROJECT_ROOT

SETTINGS_PATH = PROJECT_ROOT / "settings.json"


@dataclass
class APISettings:
    # API Settings
    base_url: str = "http://localhost:1234"
    api_key: str = ""
    model: str = ""
    temperature: float = 0.8
    max_tokens: int = 1000
    top_p: float = 0.9

    # UI Customization
    font_family: str = "Segoe UI"
    font_size: int = 10
    padding: int = 10
    bot_font_family: str = "Segoe UI"
    bot_font_size: int = 14
    bot_text_color: str = "#e0e0e0"

    # User Profile
    user_name: str = ""
    user_username: str = ""
    user_bio: str = ""
    user_character_desc: str = ""
    user_avatar_path: str = ""

    # 🎨 ComfyUI / Image Generation
    comfyui_enabled: bool = False
    comfyui_url: str = "http://127.0.0.1:8188"
    comfyui_checkpoint: str = ""
    comfyui_lora_path: str = ""
    comfyui_lora_strength: float = 1
    comfyui_width: int = 1024
    comfyui_height: int = 1024
    comfyui_steps: int = 25
    comfyui_cfg: float = 3.0
    comfyui_sampler: str = "euler"
    comfyui_scheduler: str = "normal"
    comfyui_positive_prompt: str = ""
    comfyui_negative_prompt: str = (
        "3d, worst quality, low quality, displeasing, text, watermark, bad anatomy, text, artist name, "
        "signature, hearts, deformed hands, missing finger, shiny skin"
    )

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict):
        valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in valid_fields}
        return cls(**filtered)


class SettingsManager:
    def __init__(self):
        self.settings = self._load()

    def _load(self) -> APISettings:
        if SETTINGS_PATH.exists():
            try:
                with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return APISettings.from_dict(data)
            except json.JSONDecodeError:
                print(f"Warning: {SETTINGS_PATH} is corrupted. Using defaults.")
                return APISettings()
            except Exception as e:
                print(f"Error loading settings: {e}. Using defaults.")
                return APISettings()
        return APISettings()

    def save(self):
        SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(self.settings.to_dict(), f, indent=2, ensure_ascii=False)