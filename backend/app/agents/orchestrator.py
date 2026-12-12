"""Orchestrateur : choisit l'agent, exécute ses outils, puis (si un modèle est configuré)
reformule la réponse à partir des seuls faits produits par les outils."""
from __future__ import annotations

import json

from sqlalchemy.orm import Session

from app.agents import llm
from app.agents.base import AgentContext, AgentResult
from app.agents.specialists import AGENTS, AGENTS_BY_NAME
from app.core.audit import audit
from app.models import AgentRun, User


def route(message: str, forced: str | None = None):
    if forced and forced in AGENTS_BY_NAME:
        return AGENTS_BY_NAME[forced]
    scored = sorted(((a.score(message), i, a) for i, a in enumerate(AGENTS)), key=lambda t: (-t[0], t[1]))
    best_score, _, best = scored[0]
    return best if best_score > 0 else AGENTS_BY_NAME["support"]


def run(db: Session, user: User, message: str, context: dict | None = None) -> tuple[AgentRun, AgentResult, str]:
    context = context or {}
    agent = route(message, context.get("agent"))
    result = agent.run(AgentContext(db=db, user=user, message=message, context=context))
    result.steps.insert(0, {"tool": "route", "agent": agent.name})

    mode = "offline"
    facts = json.dumps({"agent": agent.name, "answer_draft": result.answer, "data": result.data},
                       ensure_ascii=False, default=str)[:12000]
    polished = llm.complete(message, facts)
    if polished:
        result.answer = polished
        mode = "llm"
        result.steps.append({"tool": "llm_rewrite"})

    run_row = AgentRun(org_id=user.org_id, user_id=user.id, agent=agent.name, message=message,
                       answer=result.answer, steps=result.steps, mode=mode)
    db.add(run_row)
    audit(db, user, "agent_run", "agent", None, agent=agent.name, needs_human=result.needs_human)
    db.commit()
    db.refresh(run_row)
    return run_row, result, mode
