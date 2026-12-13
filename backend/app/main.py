from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from app import __version__
from app.api import admin, agents, alerts, auth, breeding, datahub, dataportal, partners, payments, declarations, edge, federation, insurance, marketplace, messaging, field, onehealth, reliability, reports, samples, surveillance
from app.core.config import get_settings
from app.core.db import SessionLocal, init_db
from app.core.security import hash_password
from app.models import Role, User


def bootstrap_admin() -> None:
    s = get_settings()
    if not (s.bootstrap_admin_email and s.bootstrap_admin_password):
        return
    with SessionLocal() as db:
        if not db.scalar(select(User).where(User.email == s.bootstrap_admin_email.lower())):
            db.add(User(email=s.bootstrap_admin_email.lower(), full_name="Équipe Sentinya", role=Role.PLATFORM_ADMIN,
                        password_hash=hash_password(s.bootstrap_admin_password), org_id=None))
            db.commit()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    bootstrap_admin()
    yield


settings = get_settings()
app = FastAPI(
    title="Sentinya API",
    version=__version__,
    description="Plateforme agentique de bioinformatique : surveillance des élevages, sélection génétique, "
                "place de marché de données biologiques.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)

ROUTERS = [auth.router, samples.router, surveillance.router, breeding.router, datahub.router, agents.router,
           admin.router, edge.router, reliability.router, onehealth.router, messaging.router, declarations.router, insurance.router, marketplace.router, federation.router, reports.router, field.router, alerts.router, dataportal.router, partners.router, payments.router]
for r in ROUTERS:
    app.include_router(r, prefix="/api")


@app.get("/api/health", tags=["Système"])
def health():
    return {"status": "ok", "version": __version__, "llm_enabled": settings.llm_enabled}
