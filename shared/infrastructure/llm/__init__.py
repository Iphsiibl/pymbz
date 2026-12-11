"""shared.infrastructure.llm：LLM 端口与适配器（fake / OpenAI 兼容）。"""

from shared.infrastructure.llm.factory import get_llm
from shared.infrastructure.llm.fake_adapter import FakeLLMAdapter
from shared.infrastructure.llm.openai_compat_adapter import OpenAICompatAdapter
from shared.infrastructure.llm.port import LLMCall, LLMPort

__all__ = ["FakeLLMAdapter", "LLMCall", "LLMPort", "OpenAICompatAdapter", "get_llm"]
