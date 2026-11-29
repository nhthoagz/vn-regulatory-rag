"""Client LLM tương thích OpenAI, tuỳ chọn (SPEC §12.1).

Hai vai: `A` = Generator, `B` = Judge (LLM **khác họ** với generator). Tên biến ENV lấy từ
`config/llm.yaml` (`providers[A|B].*_env`); giá trị thật nằm trong `.env` (python-dotenv) và
được nạp một lần ở entry point qua `load_env()`. Không có cấu hình thì `from_env` trả `None`
và pipeline dùng đường trích nguyên văn, không lỗi.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import TYPE_CHECKING

import httpx

if TYPE_CHECKING:  # pragma: no cover
    from src.common.config import ProviderConfig

try:  # python-dotenv là phụ thuộc chính, nhưng cho phép thiếu để import vẫn nhẹ
    from dotenv import find_dotenv, load_dotenv
except ImportError:  # pragma: no cover - chỉ xảy ra khi chưa cài python-dotenv

    def load_dotenv(*args: object, **kwargs: object) -> bool:
        return False

    def find_dotenv(*args: object, **kwargs: object) -> str:
        return ""


def load_env() -> None:
    """Nạp `.env` (không override biến đã có). Gọi một lần ở entry point của tiến trình."""
    load_dotenv(find_dotenv(usecwd=True))


def _provider(role: str) -> ProviderConfig | None:
    """Lấy cấu hình provider theo vai từ `config/llm.yaml` (import muộn để tránh nặng)."""
    from src.common.config import load_settings

    return load_settings().llm.providers.get(role)


class LLMUnavailable(RuntimeError):
    """Chưa cấu hình endpoint hoặc endpoint lỗi."""



@dataclass
class LLMClient:
    base_url: str
    api_key: str
    model: str
    timeout: float = 60.0
    transport: httpx.BaseTransport | None = None

    @classmethod
    def from_env(cls, role: str = "A") -> LLMClient | None:
        """Dựng client cho vai `A` (generator) hoặc `B` (judge) theo `config/llm.yaml`.

        `api_key` được phép rỗng (localhost Ollama không cần key). Chỉ trả `None` khi thiếu
        `base_url` hoặc `model` để pipeline lùi về đường trích nguyên văn.
        """
        provider = _provider(role)
        if provider is None:
            return None
        base_url = (
            os.environ.get(provider.base_url_env, "").strip() or provider.default_base_url or ""
        )
        api_key = os.environ.get(provider.api_key_env, "").strip()
        model = os.environ.get(provider.model_env, "").strip() or provider.default_model or ""
        if not (base_url and model):
            return None
        return cls(
            base_url=base_url.rstrip("/"),
            api_key=api_key,
            model=model,
            timeout=float(provider.timeout_s),
        )

    @property
    def available(self) -> bool:
        return bool(self.base_url and self.model)

    def complete(self, system: str, user: str, temperature: float = 0.0) -> str:
        """Gọi /chat/completions và trả text; lỗi mạng/HTTP thành LLMUnavailable."""
        if not self.available:
            raise LLMUnavailable("chưa cấu hình base_url/model cho LLM")
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {
            "model": self.model,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        try:
            with httpx.Client(timeout=self.timeout, transport=self.transport) as client:
                response = client.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                )
                response.raise_for_status()
                data = response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise LLMUnavailable(str(error)) from error
        try:
            return data["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, TypeError) as error:
            raise LLMUnavailable(f"phản hồi không đúng định dạng: {data}") from error