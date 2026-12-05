import logging

from fastapi import FastAPI

from app.core.config import settings
from app.api.routes.health import router as health_router
from app.api.routes.complaints import router as complaints_router
from app.api.routes.regulatory_analysis import router as regulatory_analysis_router
from app.api.routes.reviews import router as reviews_router
from app.api.routes.predictions import router as predictions_router
from app.api.routes.auth import router as auth_router
from app.api.routes.narrative_intelligence import router as narrative_intelligence_router
from app.api.routes.live_complaints import router as live_complaints_router
from app.api.routes.historical_analytics import router as historical_analytics_router
from app.api.routes.historical_audits import router as historical_audits_router
from app.api.routes.admin import router as admin_router

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

logger = logging.getLogger(__name__)

app = FastAPI(
    title=settings.APP_NAME + " API",
    description="Financial Complaint Risk Intelligence & Regulation-Grounded Evidence Engine",
    version="0.5.0",
)

app.include_router(health_router, prefix="/api")
app.include_router(auth_router, prefix="/api")
app.include_router(admin_router, prefix="/api")
app.include_router(live_complaints_router, prefix="/api")
app.include_router(complaints_router, prefix="/api")
app.include_router(narrative_intelligence_router, prefix="/api")
app.include_router(historical_analytics_router, prefix="/api")
app.include_router(historical_audits_router, prefix="/api")
app.include_router(regulatory_analysis_router, prefix="/api")
app.include_router(reviews_router, prefix="/api")
app.include_router(predictions_router, prefix="/api")


@app.get("/")
def root():
    return {
        "message": "Welcome to LexAudit-BFSI API",
        "status": "running",
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "application": settings.APP_NAME,
    }
