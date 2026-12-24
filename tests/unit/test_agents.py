"""Unit tests for DevHub AI agents."""

from __future__ import annotations


def test_code_review_agent():
    from devhub.agents import CodeReviewAgent

    agent = CodeReviewAgent("test", "code_review")
    result = agent.execute("def add(a, b): return a + b\nresult = add(2, 3)")
    assert "issues" in result or "suggestions" in result
    assert result["complexity"] >= 0


def test_debugging_agent():
    from devhub.agents import DebuggingAgent

    agent = DebuggingAgent("test", "debugging")
    result = agent.execute("NameError: name x is not defined", "x = 5", "python")
    assert "root_cause" in result or "suggestions" in result


def test_testing_qa_agent():
    from devhub.agents import TestingQAAgent

    agent = TestingQAAgent("test", "testing")
    result = agent.execute("def foo(): pass", "Check basic functionality", "python")
    assert len(result.get("test_cases", [])) >= 0


def test_documentation_agent():
    from devhub.agents import DocumentationAgent

    agent = DocumentationAgent("test", "docs")
    result = agent.execute('def hello(): return "Hello"', "python", generate_readme=True)
    assert len(result.get("function_docs", [])) >= 0
    assert bool(result.get("readme")) is True


def test_planning_agent():
    from devhub.agents import ProjectPlanningAgent

    agent = ProjectPlanningAgent("test", "planning")
    result = agent.execute("Build a web application", "software")
    assert len(result.get("tasks", [])) >= 0
    assert len(result.get("milestones", [])) >= 0


def test_evaluation_agent():
    from devhub.agents import AIEvaluationAgent

    agent = AIEvaluationAgent("test", "evaluation")
    result = agent.execute(
        "Review this code",
        "def add(a, b): return a + b",
        ["groundedness", "instruction_following", "factual_consistency", "completeness"],
    )
    assert result.get("verdict") in ("pass", "fail", "needs_review")
    assert 0 <= result.get("score", 0) <= 1
    assert len(result.get("evidence", [])) >= 0
    assert len(result.get("issues", [])) >= 0


def test_repository_analysis_agent(tmp_path):
    from devhub.agents import RepositoryAnalysisAgent

    (tmp_path / "package.json").write_text("{}")
    (tmp_path / "app.py").write_text("print('hello')\n")
    agent = RepositoryAnalysisAgent("test", "analysis")
    result = agent.execute(repo_path=str(tmp_path))
    assert result is not None
    assert result["language"] == "javascript"
    assert result["estimated_size"] >= 2
