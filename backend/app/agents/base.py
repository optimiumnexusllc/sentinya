from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from app.models import User


@dataclass
class AgentContext:
    db: Session
    user: User
    message: str
    context: dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentResult:
    answer: str
    data: dict[str, Any] = field(default_factory=dict)
    steps: list[dict] = field(default_factory=list)
    needs_human: bool = False

    def step(self, tool: str, **info) -> None:
        self.steps.append({"tool": tool, **info})


class Agent:
    """Un agent spécialisé : un rôle, des mots-clés de routage, des outils autorisés."""

    name: str = "agent"
    title: str = ""
    description: str = ""
    keywords: tuple[str, ...] = ()
    tools: tuple[str, ...] = ()
    guardrails: tuple[str, ...] = ()

    def score(self, message: str) -> int:
        m = message.lower()
        return sum(1 for k in self.keywords if k in m)

    def run(self, ctx: AgentContext) -> AgentResult:  # pragma: no cover - interface
        raise NotImplementedError

    def describe(self) -> dict:
        return {
            "name": self.name,
            "title": self.title,
            "description": self.description,
            "tools": list(self.tools),
            "guardrails": list(self.guardrails),
        }
