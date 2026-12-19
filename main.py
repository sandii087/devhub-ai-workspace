"""FastAPI application entry point for DevHub AI."""

from typing import Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from auth import verify_password, create_access_token, decode_token
from database import init_db, create_user, authenticate_user, create_workspace, get_workspaces, create_project, get_projects, create_task, get_tasks, create_agent_run, update_agent_run, create_evaluation, get_evaluations, upsert_github_repo

from auth_routes import router as auth_router

# Main DevHub AI application
app = FastAPI(title="DevHub AI", version="2.0.0")

# Include authentication routes
app.include_router(auth_router)

# CORS middleware - restrict to the deployed frontends and local dev
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://devhub-ai-workspace.vercel.app",
        "https://sandeep-ai-portfolio.vercel.app",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---- Health & Root ----
@app.get("/")
def root():
    return {"message": "DevHub AI API", "version": "2.0.0"}

@app.get("/health")
def health():
    return {"status": "ok"}


# ---- Request models ----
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


# ---- Workspace Routes ----
@app.post("/api/workspaces/")
async def create_workspace_endpoint(payload: WorkspaceRequest):
    """Create a new workspace."""
    try:
        ws = create_workspace(name=payload.name, description=payload.description or "")
        return ws if isinstance(ws, dict) else {"id": ws, "name": payload.name, "description": payload.description}
    except Exception as exc:  # pragma: no cover - defensive
        return {"id": None, "name": payload.name, "error": str(exc)}


# ---- AI Agent Routes ----
@app.post("/api/agents/code-review/")
async def code_review_endpoint(payload: CodeReviewRequest):
    """Run the code review agent on the submitted code."""
    from agents import CodeReviewAgent

    agent = CodeReviewAgent("code-review", "code_review")
    output = agent.execute(payload.code, language=payload.language)
    return {"agent": "code-review", "output": output}


# ---- Evaluation Routes ----
@app.post("/api/evaluations/")
async def create_evaluation_endpoint(payload: EvaluationRequest):
    """Evaluate an agent output and persist the verdict."""
    from agents import AIEvaluationAgent

    agent = AIEvaluationAgent("evaluation", "evaluation")
    prompt = payload.prompt or f"Output produced by the {payload.agent_name} agent for review."
    result = agent.execute(prompt=prompt, generated_output=payload.output)

    try:
        create_evaluation(
            agent_name=payload.agent_name,
            verdict=result.get("verdict", "needs_review"),
            score=float(result.get("score", 0.0)),
            notes=str(result.get("evidence", [])),
        )
    except Exception:
        pass  # persistence is best-effort; the verdict is still returned

    return {"agent_name": payload.agent_name, **result}
