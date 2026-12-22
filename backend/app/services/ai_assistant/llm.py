"""Optional LLM provider interface. Default is 'none' (fully local, no paid API).
Claude Pro subscriptions do not include API access; using an API provider requires a
separately billed key and explicit opt-in via LLM_PROVIDER in .env."""
from __future__ import annotations

from typing import Protocol

from app.core.config import settings


class LLMProvider(Protocol):
    name: str

    def available(self) -> bool: ...

    def complete(self, system: str, prompt: str) -> str: ...


class NoLLM:
    name = "none"

    def available(self) -> bool:
        return False

    def complete(self, system: str, prompt: str) -> str:  # pragma: no cover
        raise RuntimeError("No LLM provider configured")


def get_llm() -> LLMProvider:
    # Additional providers plug in here once the owner opts in to a paid API.
    if settings.llm_provider not in ("none", ""):
        # Not implemented yet: refuse loudly instead of pretending.
        return NoLLM()
    return NoLLM()
