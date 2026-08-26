import json, decimal, datetime
from typing import Any
from bson import ObjectId
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.config.settings import settings
from app.database.mongodb import connect_db, disconnect_db


class CustomEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, ObjectId):
            return str(o)
        if isinstance(o, datetime.datetime):
            return o.isoformat()
        if isinstance(o, datetime.date):
            return o.isoformat()
        if isinstance(o, decimal.Decimal):
            return float(o)
        if isinstance(o, bytes):
            return o.decode("utf-8", errors="ignore")
        if isinstance(o, set):
            return list(o)
        if hasattr(o, "__dict__"):
            return {k: v for k, v in o.__dict__.items() if not k.startswith("_")}
        return super().default(o)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await connect_db()
    yield
    await disconnect_db()


app = FastAPI(
    title=settings.APP_NAME,
    description="AI Operating System for Cloud Infrastructure",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        settings.FRONTEND_URL,
        "http://localhost:5173",
        "http://localhost:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content=json.loads(
            json.dumps(
                {
                    "success": False,
                    "error": {
                        "code": "INTERNAL_ERROR",
                        "message": str(exc)
                        if settings.DEBUG
                        else "Internal server error",
                    },
                },
                cls=CustomEncoder,
            )
        ),
    )


from app.api.endpoints import (
    health,
    auth,
    projects,
    resources,
    graph,
    chat,
    analytics,
    documentation,
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(projects.router)
app.include_router(resources.router)
app.include_router(graph.router)
app.include_router(chat.router)
app.include_router(analytics.router)
app.include_router(documentation.router)


@app.get("/")
async def root():
    return {
        "name": settings.APP_NAME,
        "version": "1.0.0",
        "status": "running",
    }
