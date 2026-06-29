from typing import Generator, List, Dict
from core.api_client import LLMClient
from core.local_llm import LocalLLM

class UnifiedLLMClient:
    def __init__(self, mode: str = "remote", **kwargs):
        self.mode = mode
        self.remote_client = None
        self.local_client = None

        if mode == "remote":
            self.remote_client = LLMClient(
                base_url=kwargs.get("base_url", "http://localhost:1234"),
                api_key=kwargs.get("api_key", ""),
                model=kwargs.get("model", "")
            )
        elif mode == "local":
            self.local_client = LocalLLM(
                model_path=kwargs.get("local_model_path", ""),
                n_ctx=kwargs.get("local_n_ctx", 4096),
                n_gpu_layers=kwargs.get("local_n_gpu_layers", -1),
                chat_format=kwargs.get("local_chat_format", "auto")
            )
        else:
            raise ValueError("mode must be 'remote' or 'local'")

    def load_model(self) -> str:
        if self.local_client:
            return self.local_client.load()
        return "Remote mode: model loading handled by server"

    def unload_model(self):
        if self.local_client:
            return self.local_client.unload()

    def chat_completion(self, messages: List[Dict[str, str]], stream: bool = True, **kwargs) -> Generator[str, None, None]:
        if self.mode == "remote":
            yield from self.remote_client.chat_completion(messages, stream=stream, **kwargs)
        elif self.mode == "local":
            yield from self.local_client.chat_completion(messages, stream=stream, **kwargs)