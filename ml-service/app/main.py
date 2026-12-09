from fastapi import FastAPI

app = FastAPI(title="YATRIQ ML Service")


@app.get("/health")
def health():
    return {"status": "ok", "service": "yat riq-ml-service"}


@app.get("/ready")
def readiness():
    return {"status": "not_ready", "reason": "No validated dataset or model is configured."}
