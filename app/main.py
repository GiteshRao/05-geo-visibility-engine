"""FastAPI application: REST API + dashboard entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from app.config import get_settings
from app.db import init_db

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="GEO Visibility Engine",
    description="Pilgrim GEO/AEO visibility engine — signals, share of voice, content.",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/health", tags=["ops"])
def health() -> dict:
    return {
        "status": "ok",
        "openai_configured": settings.has_openai,
        "reddit_oauth_configured": settings.has_reddit_oauth,
        "live_sources": settings.enable_live_sources,
    }


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def index() -> str:
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<title>GEO Visibility Engine</title></head><body>"
        "<h1>GEO Visibility Engine</h1>"
        "<p>Scaffold is live. Dashboard lands in a later phase.</p>"
        "<p><a href='/docs'>API docs</a> | <a href='/health'>health</a></p>"
        "</body></html>"
    )
