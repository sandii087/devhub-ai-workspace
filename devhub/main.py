"""FastAPI application entry point for DevHub AI."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from auth import verify_password, create_access_token, decode_token
from database import init_db, create_user, authenticate_user, create_workspace, get_workspaces, create_project, get_projects, create_task, get_tasks, create_agent_run, update_agent_run, create_evaluation, get_evaluations, upsert_github_repo

from auth_routes import router as auth_router

# Main DevHub AI application
app = FastAPI(title="DevHub AI", version="2.0.0")

# Include authentication routes
app.include_router(auth_router)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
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

# ---- Authentication Dependencies ----
async def get_current_user_dependency(
    token: str
) -> dict:
    """Get current user from JWT token."""
    from auth_routes import get_current_user
    return await get_current_user(token)

# ---- Workspace Routes ----
@app.post("/api/workspaces/")
async def create_workspace_endpoint():
    """Create a new workspace."""
    return {"message": "Create workspace endpoint"}

# ---- Project Routes ----
@app.post("/api/workspaces/{workspace_id}/projects/")
async def create_project_endpoint():
    """Create a project in a workspace."""
    return {"message": "Create project endpoint"}

# ---- Task Routes ----
@app.post("/api/projects/{project_id}/tasks/")
async def create_task_endpoint():
    """Create a task in a project."""
    return {"message": "Create task endpoint"}

# ---- AI Agent Routes ----
@app.post("/api/agents/code-review/")
async def code_review_endpoint():
    """Code review agent endpoint."""
    return {"message": "Code review endpoint"}

# ---- Evaluation Routes ----
@app.post("/api/evaluations/")
async def create_evaluation_endpoint():
    """Create an evaluation."""
    return {"message": "Evaluation endpoint"}
