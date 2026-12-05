"""Result object shared by the live loop, offline answers, and the HTTP API."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class TurnResult:
    answer: str
    sources: list[str]
    tools: list[dict]
    mode: str
    model: str | None
    data_origin: str
    draft_path: str | None = None
    fallback_reason: str | None = None
    calls: list[dict] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "answer": self.answer,
            "sources": self.sources,
            "tools": self.tools,
            "mode": self.mode,
            "model": self.model,
            "data_origin": self.data_origin,
            "draft_path": self.draft_path,
            "fallback_reason": self.fallback_reason,
        }
