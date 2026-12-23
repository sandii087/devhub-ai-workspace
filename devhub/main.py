"""FastAPI application entry point for DevHub AI."""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from typing import Literal, Optional

from fastapi import Depends, FastAPI, HTTPException, Path, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .auth import require_authenticated_user, require_permission
from .auth_routes import router as auth_router
from .config import get_settings
from .database import (
    create_evaluation,
    create_workspace,
    get_evaluations,
    get_workspace,
    get_workspaces,
    init_db,
)
from .db import get_engine
from .rate_limit import rate_limited
from .schemas import CodeReviewRequest, EvaluationRequest, WorkspaceRequest

logger = logging.getLogger("devhub")

# Fail closed in production when DATABASE_URL/SECRET_KEY/CORS/TLS are missing
# or insecure.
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


@app.exception_handler(SQLAlchemyError)
async def sqlalchemy_exception_handler(_request, exc: SQLAlchemyError) -> JSONResponse:
    # Never expose SQL statements, parameters, hostnames or driver details.
    logger.error("Database operation failed: %s", type(exc).__name__)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal server error"},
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
        logger.error("Database readiness check failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service unavailable",
        ) from None
    return {"status": "ok", "database": "ok"}


@app.post("/api/workspaces/")
async def create_workspace_endpoint(
    payload: WorkspaceRequest,
    current_user: dict = Depends(require_authenticated_user),
):
    """Create a workspace owned by the authenticated user."""
    return create_workspace(
        name=payload.name,
        description=payload.description or "",
        owner_id=current_user["id"],
        is_private=payload.is_private,
    )


@app.get("/api/workspaces/")
async def list_workspaces_endpoint(
    current_user: dict = Depends(require_authenticated_user),
):
    return get_workspaces(current_user["id"])


@app.get("/api/workspaces/{workspace_id}")
async def get_workspace_endpoint(
    workspace_id: int = Path(ge=1),
    current_user: dict = Depends(require_authenticated_user),
):
    workspace = get_workspace(workspace_id, user_id=current_user["id"])
    if workspace is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found",
        )
    return workspace


@app.post("/api/agents/code-review/")
async def code_review_endpoint(
    payload: CodeReviewRequest,
    current_user: dict = Depends(
        rate_limited("code-review", "code_review_rate_limit_per_minute")
    ),
):
    """Run the deterministic code review agent on the submitted code."""
    from .agents import CodeReviewAgent

    agent = CodeReviewAgent("code-review", "code_review")
    output = agent.execute(payload.code, language=payload.language)
    return {"agent": "code-review", "owner_id": current_user["id"], "output": output}


@app.post("/api/evaluations/")
async def create_evaluation_endpoint(
    payload: EvaluationRequest,
    current_user: dict = Depends(
        rate_limited("evaluation", "evaluation_rate_limit_per_minute")
    ),
):
    """Evaluate an agent output and persist a user-owned verdict."""
    from .agents import AIEvaluationAgent

    agent = AIEvaluationAgent("evaluation", "evaluation")
    prompt = (
        payload.prompt
        or f"Output produced by the {payload.agent_name} agent for review."
    )
    result = agent.execute(prompt=prompt, generated_output=payload.output)

    record = create_evaluation(
        name=f"{payload.agent_name} evaluation",
        prompt=prompt,
        expected_output="",
        actual_output=payload.output,
        verdict=result.get("verdict", "needs_review"),
        evidence=str(result.get("evidence", [])),
        agent_name=payload.agent_name,
        owner_id=current_user["id"],
    )

    return {
        "id": record["id"],
        "owner_id": record["owner_id"],
        "agent_name": payload.agent_name,
        **result,
    }


@app.get("/api/evaluations/")
async def list_evaluations_endpoint(
    agent_name: Optional[str] = Query(default=None, max_length=100),
    verdict: Optional[Literal["pass", "fail", "needs_review"]] = Query(default=None),
    current_user: dict = Depends(require_permission("use_ai_assistant")),
):
    """List only the authenticated user's own evaluation records."""
    return get_evaluations(
        agent_name=agent_name,
        verdict=verdict,
        user_id=current_user["id"],
    )
