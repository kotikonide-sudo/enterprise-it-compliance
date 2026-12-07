import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi.middleware import SlowAPIMiddleware
from sqlalchemy import text
from config import settings
from database import SessionLocal
from middleware.audit_middleware import AuditMiddleware
from middleware.auth_middleware import SecurityHeadersMiddleware
from middleware.error_handler import register_error_handlers
from middleware.rate_limiter import limiter
from routers import (agent, alerts, antivirus, audit, auth, compliance, directory, endpoints, firewall, groups,
                     integrations, patches, policies, reports, security, settings as settings_router, software,
                     updates, usb, users)
from services import scheduler

logging.basicConfig(level=settings.LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("it-compliance")

if settings.ENVIRONMENT == "production" and (len(settings.SECRET_KEY) < 32 or "change" in settings.SECRET_KEY.lower()):
    raise RuntimeError("SECRET_KEY must be set to a random value of at least 32 characters in production")
if settings.ENVIRONMENT == "production" and (len(settings.AGENT_SECRET) < 24 or settings.AGENT_SECRET == "agent-registration-secret"):
    raise RuntimeError("AGENT_SECRET must be set to a random value of at least 24 characters in production")


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.ENVIRONMENT != "test":
        scheduler.start()
    yield
    scheduler.shutdown()


app = FastAPI(
    title="Enterprise IT Compliance & Endpoint Management",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/docs" if settings.ENVIRONMENT != "production" else None,
    redoc_url=None,
    openapi_url="/api/openapi.json" if settings.ENVIRONMENT != "production" else None,
)

app.state.limiter = limiter
register_error_handlers(app)

# Starlette runs middleware in reverse order of registration: CORS is outermost
app.add_middleware(SlowAPIMiddleware)
app.add_middleware(AuditMiddleware)
app.add_middleware(SecurityHeadersMiddleware, hsts=settings.ENVIRONMENT == "production")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    expose_headers=["Content-Disposition", "X-Request-ID", "X-MFA-Required"],
)

for r in (auth, endpoints, policies, compliance, updates, patches, antivirus, firewall, usb, software, security,
          groups, alerts, reports, audit, users, integrations, directory, settings_router, agent):
    app.include_router(r.router)


@app.get("/api/health", tags=["health"])
def health():
    return {"status": "ok"}


@app.get("/api/health/ready", tags=["health"])
def readiness():
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        return {"status": "ready", "database": "ok"}
    except Exception as e:
        logger.error("Readiness check failed: %s", e)
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=503, content={"status": "not_ready", "database": "unavailable"})
    finally:
        db.close()


if settings.FRONTEND_DIST:
    from utils.spa import mount_frontend
    mount_frontend(app, settings.FRONTEND_DIST)
