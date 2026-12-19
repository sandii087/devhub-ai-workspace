"""FastAPI application entry point for DevHub AI."""

from fastapi import FastAPI
from devhub.auth import verify_password, create_access_token, decode_token
from devhub.database import init_db, create_user, authenticate_user, create_workspace, get_workspaces, create_project, get_projects, create_task, get_tasks, create_agent_run, update_agent_run, create_evaluation, get_evaluations, upsert_github_repo
from devhub.auth_routes import (    
    app as auth_app,
    users_db,
    oauth2_scheme,
    get_current_user,
    check_permission,
    ROLE_PERMISSIONS,
    UserRole,
    create_access_token as create_auth_token,
    SECRET_KEY,
    ALGORITHM
)

# Main DevHub AI application
app = FastAPI(title="DevHub AI", version="2.0.0")

# Include authentication routes
app.include_router(auth_app)

# ---- Health & Root -
@app.get("//")
def root():
    return {"message": "DevHub AI API", "version": "2.0.0"}

@app.get("/health")
def health():
    return {"status": "ok"}

# ---- Authentication Dependencies -
async def get_current_user_dependency(
    token: str = ...
) -> Optional[dict]:
    """Get current user from JWT token."""
    from devhub.auth_routes import get_current_user
    return await get_current_user(token)

# ---- Workspace Routes -
@app.post("/api/workspaces")
async def api_create_workspace(
    name: str,
    description: str = "",
    is_private: bool = True,
    current_user: dict = ...
) -> dict:
    """Create a new workspace."""
    if not current_user:
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Authentication required")
    from devhub.database import create_workspace
    return create_workspace(name, description, current_user["id"], is_private)

@app.get("/api/workspaces")
async def api_get_workspaces(current_user: dict = ... ) -> List[dict]:
    """Get all workspaces user has access to."""
    if not current_user:
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Authentication required")
    from devhub.database import get_workspaces
    return get_workspaces(current_user["id"])

# ---- Project Routes -
@app.post("/api/projects")
async def api_create_project(
    name: str,
    description: str = "",
    workspace_id: int = None,
    is_private: bool = True,
    github_repo_url: str = None,
    current_user: dict = ...
) -> dict:
    """Create a new project."""
    if not current_user:
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Authentication required")
    from devhub.database import create_project
    return create_project(name, description, workspace_id, current_user["id"], is_private, github_repo_url)

@app.get("/api/projects")
async def api_get_projects(
    workspace_id: int = None,
    current_user: dict = ...
) -> List[dict]:
    """Get projects, optionally filtered by workspace."""
    if not current_user:
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Authentication required")
    from devhub.database import get_projects
    return get_projects(workspace_id, current_user["id"])

# ---- Task Routes -
@app.post("/api/tasks")
async def api_create_task(
    title: str,
    description: str = "",
    project_id: int = None,
    assignee_id: int = None,
    status: str = "todo",
    priority: str = "medium",
    current_user: dict = ...
) -> dict:
    """Create a new task."""
    if not current_user:
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Authentication required")
    from devhub.database import create_task
    return create_task(title, description, project_id, current_user["id"], assignee_id, status, priority)

@app.get("/api/tasks")
async def api_get_tasks(
    project_id: int = None,
    assignee_id: int = None,
    status: str = None,
    current_user: dict = ...
) -> List[dict]:
    """Get tasks, optionally filtered."""
    if not current_user:
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Authentication required")
    from devhub.database import get_tasks
    return get_tasks(project_id, assignee_id, status)

# ---- AI Agent Routes -
@app.post("/api/agents/code-review")
async def api_code_review(
    code: str,
    language: str = "python",
    current_user: dict = ...
) -> dict:
    """Execute code review agent."""
    if not current_user:
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Authentication required")
    from devhub.agents import CodeReviewAgent
    agent = CodeReviewAgent('api', 'code_review')
    result = agent.execute(code, language)
    return {"output": result.get("output")}

@app.post("/api/agents/debugging")
async def api_debugging(
    error_message: str,
    code_context: str = "",
    language: str = "python",
    current_user: dict = ...
) -> dict:
    """Execute debugging agent."""
    if not current_user:
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Authentication required")
    from devhub.agents import DebuggingAgent
    agent = DebuggingAgent('api', 'debugging')
    result = agent.execute(error_message, code_context, language)
    return {"output": result.get("output")}

@app.post("/api/agents/testing")
async def api_testing(
    code: str,
    test_requirements: str = None,
    language: str = "python",
    current_user: dict = ...
) -> dict:
    """Execute testing/QA agent."""
    if not current_user:
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Authentication required")
    from devhub.agents import TestingQAAgent
    agent = TestingQAAgent('api', 'testing')
    result = agent.execute(code, test_requirements, language)
    return {"output": result.get("output")}

@app.post("/api/agents/documentation")
async def api_documentation(
    code: str,
    language: str = "python",
    generate_readme: bool = True,
    current_user: dict = ...
) -> dict:
    """Execute documentation agent."""
    if not current_user:
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Authentication required")
    from devhub.agents import DocumentationAgent
    agent = DocumentationAgent('api', 'docs')
    result = agent.execute(code, language, generate_readme)
    return {"output": result.get("output")}

@app.post("/api/agents/planning")
async def api_planning(
    goal: str,
    project_type: str = "software",
    current_user: dict = ...
) -> dict:
    """Execute project planning agent."""
    if not current_user:
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Authentication required")
    from devhub.agents import ProjectPlanningAgent
    agent = ProjectPlanningAgent('api', 'planning')
    result = agent.execute(goal, project_type)
    return {"output": result.get("output")}

@app.post("/api/agents/evaluation")
async def api_evaluation(
    prompt: str,
    generated_output: str,
    criteria: str = None,
    current_user: dict = ...
) -> dict:
    """Execute AI evaluation agent."""
    if not current_user:
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Authentication required")
    from devhub.agents import AIEvaluationAgent
    agent = AIEvaluationAgent('api', 'evaluation')
    result = agent.execute(prompt, generated_output, criteria)
    return {"output": result.get("output")}

@app.post("/api/agents/repository")
async def api_repository(
    repo_path: str = "",
    repo_url: str = "",
    current_user: dict = ...
) -> dict:
    """Execute repository analysis agent."""
    if not current_user:
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Authentication required")
    from devhub.agents import RepositoryAnalysisAgent
    agent = RepositoryAnalysisAgent('api', 'analysis')
    result = agent.execute(repo_path, repo_url)
    return {"output": result.get("output")}

# ---- Evaluation Routes -
@app.post("/api/evaluations")
async def api_create_evaluation(
    name: str,
    prompt: str,
    expected_output: str,
    actual_output: str,
    verdict: str = "needs_review",
    evidence: str = None,
    agent_name: str = None,
    run_id: int = None,
    current_user: dict = ...
) -> dict:
    """Create an evaluation record."""
    if not current_user:
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Authentication required")
    from devhub.database import create_evaluation
    return create_evaluation(name, prompt, expected_output, actual_output, verdict, evidence, agent_name, run_id)

@app.get("/api/evaluations")
async def api_get_evaluations(
    agent_name: str = None,
    verdict: str = None,
    current_user: dict = ...
) -> List[dict]:
    """Get evaluations, optionally filtered."""
    if not current_user:
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Authentication required")
    from devhub.database import get_evaluations
    return get_evaluations(agent_name, verdict)

# ---- GitHub Routes -
@app.post("/api/github/repos")
async def api_upsert_github_repo(
    name: str,
    full_name: str,
    description: str = None,
    private: bool = False,
    html_url: str = None,
    clone_url: str = None,
    language: str = None,
    stars: int = 0,
    fork_count: int = 0,
    current_user: dict = ...
) -> dict:
    """Upsert GitHub repository record."""
    if not current_user:
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Authentication required")
    from devhub.database import upsert_github_repo
    return upsert_github_repo(name, full_name, description, private, html_url, clone_url, language, stars, fork_count)

print("Main FastAPI application with all routes configured")
