"""shared.infrastructure.llm：LLM 端口与适配器。"""

from shared.infrastructure.llm.factory import get_llm
from shared.infrastructure.llm.fake_adapter import FakeLLMAdapter
from shared.infrastructure.llm.port import LLMPort

__all__ = ["FakeLLMAdapter", "LLMPort", "get_llm"]
