from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents import orchestrator
from app.agents.specialists import AGENTS
from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import get_current_user, org_scope
from app.models import AgentRun, User
from app.pipelines.registry import PIPELINES
from app.schemas import ChatIn, ChatOut

router = APIRouter(prefix="/agents", tags=["Agents IA"])


@router.post("/chat", response_model=ChatOut)
def chat(body: ChatIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    org_scope(user)
    run, result, mode = orchestrator.run(db, user, body.message, body.context)
    return ChatOut(run_id=run.id, agent=run.agent, answer=result.answer, steps=result.steps,
                   needs_human=result.needs_human, mode=mode, data=result.data)


@router.get("")
def list_agents(user: User = Depends(get_current_user)):
    return {"llm_enabled": get_settings().llm_enabled, "model": get_settings().llm_model,
            "agents": [a.describe() for a in AGENTS]}


@router.get("/pipelines")
def list_pipelines(user: User = Depends(get_current_user)):
    return [p.__dict__ for p in PIPELINES.values()]


@router.get("/history")
def history(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    runs = db.scalars(select(AgentRun).where(AgentRun.user_id == user.id).order_by(AgentRun.id.desc()).limit(50))
    return [{"id": r.id, "agent": r.agent, "message": r.message, "answer": r.answer, "mode": r.mode,
             "created_at": r.created_at} for r in runs]
