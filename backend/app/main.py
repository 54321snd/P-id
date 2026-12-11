from fastapi import FastAPI

from backend.app.config import get_settings

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    description="AI-powered engineering instrument index platform",
    version=settings.app_version,
    debug=bool(settings.debug),
)


@app.get("/")
def home():
    return {
        "message": "P&ID Intelligent Instrument Index API is running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "application": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
    }
