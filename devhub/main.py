"""FastAPI application entry point for DevHub AI."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import text

from .auth import get_current_user
from .auth_routes import router as auth_router
from .config import get_settings
from .database import (
    create_evaluation,
    create_workspace,
    get_workspaces,
    init_db,
)
from .db import get_engine

# Fail closed in production when DATABASE_URL/SECRET_KEY are missing.
settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.is_fail_closed:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
    elif os.getenv("DEVHUB_AUTO_CREATE", "1") == "1" and get_engine().dialect.name == "sqlite":
        # SQLite development convenience only; PostgreSQL always uses Alembic.
        init_db()
    yield


app = FastAPI(title="DevHub AI", version="2.0.0", lifespan=lifespan)
app.include_router(auth_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root():
    return {"message": "DevHub AI API", "version": "2.0.0"}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/health/ready")
def readiness():
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:  # pragma: no cover - exercised with a broken engine
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=f"database unavailable: {exc}"
        ) from exc
    return {"status": "ok", "database": "ok"}


class CodeReviewRequest(BaseModel):
    code: str
    language: str = "python"


class EvaluationRequest(BaseModel):
    agent_name: str = "code-review"
    output: str = ""
    prompt: Optional[str] = None


class WorkspaceRequest(BaseModel):
    name: str
    description: Optional[str] = ""
    is_private: bool = True


@app.post("/api/workspaces/")
async def create_workspace_endpoint(
    payload: WorkspaceRequest, current_user: Optional[dict] = Depends(get_current_user)
):
    """Create a workspace owned by the authenticated user."""
    if current_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return create_workspace(
        name=payload.name,
        description=payload.description or "",
        owner_id=current_user["id"],
        is_private=payload.is_private,
    )


@app.get("/api/workspaces/")
async def list_workspaces_endpoint(current_user: Optional[dict] = Depends(get_current_user)):
    if current_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return get_workspaces(current_user["id"])


@app.post("/api/agents/code-review/")
async def code_review_endpoint(payload: CodeReviewRequest):
    """Run the code review agent on the submitted code."""
    from .agents import CodeReviewAgent

    agent = CodeReviewAgent("code-review", "code_review")
    output = agent.execute(payload.code, language=payload.language)
    return {"agent": "code-review", "output": output}


@app.post("/api/evaluations/")
async def create_evaluation_endpoint(payload: EvaluationRequest):
    """Evaluate an agent output and persist the verdict."""
    from .agents import AIEvaluationAgent

    agent = AIEvaluationAgent("evaluation", "evaluation")
    prompt = payload.prompt or f"Output produced by the {payload.agent_name} agent for review."
    result = agent.execute(prompt=prompt, generated_output=payload.output)

    create_evaluation(
        name=f"{payload.agent_name} evaluation",
        prompt=prompt,
        expected_output="",
        actual_output=payload.output,
        verdict=result.get("verdict", "needs_review"),
        evidence=str(result.get("evidence", [])),
        agent_name=payload.agent_name,
    )

    return {"agent_name": payload.agent_name, **result}
