from fastapi import FastAPI

app = FastAPI(
    title="P&ID Intelligent Instrument Index",
    description="AI-powered engineering instrument index platform",
    version="0.1.0"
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
        "application": "PID Intelligent Instrument Index",
        "version": "0.1.0"
    }
