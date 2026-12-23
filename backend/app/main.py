from fastapi import Depends, FastAPI
from fastapi.responses import PlainTextResponse
from prometheus_client import generate_latest

from app import metrics
from app.config import get_settings
from app.db import get_user_client
from app.deps import user_token
from app.api.ingest import router as ingest_router
from app.api.ask import router as ask_router
from app.api.checkout import router as checkout_router
from app.api.plan import router as plan_router
from app.api.analytics import router as analytics_router

app = FastAPI(title="SageSwipe", version="0.1.0")

@app.get("/")
def home() -> dict:
    return {"App Name":"SageSwipe","Status":"Running"}

@app.get("/healthz")
def healthz() -> dict:
    s = get_settings()
    return {"status": "ok", "env": s.app_env, "index": s.pinecone_index}


@app.get("/metrics", response_class=PlainTextResponse)
def metrics_endpoint() -> str:
    return generate_latest().decode("utf-8")

# here we didnt use where clause since RLS is forcefully applied so only those will be fetched.
@app.get("/api/v1/me/cards")
def list_cards(token: str = Depends(user_token)) -> dict:
    return {"cards": get_user_client(token).table("cards").select("*").execute().data}


for r in (ingest_router, ask_router, checkout_router, plan_router, analytics_router):
    app.include_router(r, prefix="/api/v1")