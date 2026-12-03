"""Optional assistant plug-in point (off by default, core never depends on it).

An assistant receives a plain-data snapshot (topology + sandbox report + last
capture) and a question, and returns text. Swap in any provider (Ollama, a small
NLP helper, a remote service) by setting SANDBOX_ASSISTANT=module.path:ClassName.
"""
from __future__ import annotations

import importlib
import os
from typing import Protocol


class Assistant(Protocol):
    def ask(self, question: str, context: dict) -> str: ...


def load_assistant() -> Assistant | None:
    spec = os.environ.get("SANDBOX_ASSISTANT")
    if not spec:
        return None
    mod, _, cls = spec.partition(":")
    return getattr(importlib.import_module(mod), cls)()
