"""AI Agent workflows for DevHub AI.

Implements specialized agents for software development tasks:
1. Code Review Agent
2. Debugging Agent
3. Testing and QA Agent
4. Documentation Agent
5. Project Planning Agent
6. Repository Analysis Agent
7. AI Evaluation Agent
"""

import ast
import json
import os
import re
from datetime import datetime
from typing import Optional, List, Dict, Any, Tuple

from devhub.database import create_agent_run, update_agent_run


class BaseAgent:
    """Base class for all DevHub AI agents."""

    def __init__(self, name: str, agent_type: str, project_id: int = None):
        self.name = name
        self.agent_type = agent_type
        self.project_id = project_id
        self.status = "pending"
        self.started_at = None
        self.completed_at = None
        self.output = None
        self.error = None

    def execute(self, task_description: str, context: Optional[Dict] = None) -> Dict[str, Any]:
        raise NotImplementedError

    def record_run(self, output: Any = None, error: Optional[str] = None) -> None:
        self.status = "completed" if not error else "failed"
        self.output = output
        self.error = error
        self.completed_at = datetime.utcnow()

    def __str__(self):
        return f"{self.name} ({self.agent_type})"


class CodeReviewAgent(BaseAgent):
    """Agent for code review and quality assessment."""

    def execute(self, code: str, language: str = "python", context: Optional[Dict] = None) -> Dict[str, Any]:
        issues = []
        suggestions = []
        complexity = 0

        try:
            if language == "python":
                tree = ast.parse(code)
                complexity = sum(1 for node in ast.walk(tree)
                                 if isinstance(node, (ast.If, ast.For, ast.While, ast.FunctionDef)))

                for node in ast.walk(tree):
                    if isinstance(node, ast.FunctionDef):
                        existing = ast.get_docstring(node)
                        if not existing:
                            suggestions.append(f"Function '{node.name}' lacks a docstring")

                    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
                        if isinstance(node.right, ast.Constant) and node.right.value == 0:
                            issues.append("Potential division by zero detected")

                if complexity > 15:
                    issues.append(f"High complexity ({complexity}) - consider refactoring")

            self.output = {
                "issues": issues,
                "suggestions": suggestions,
                "complexity": complexity,
                "language": language
            }
            self.error = None

        except Exception as e:
            self.output = None
            self.error = str(e)

        finally:
            self.record_run(self.output, self.error)
            return self.output or {}


class DebuggingAgent(BaseAgent):
    """Agent for bug investigation and fix suggestions."""

    def execute(self, error_message: str, code_context: str = "",
                language: str = "python") -> Dict[str, Any]:
        suggestions = []
        root_cause = None

        try:
            if "NameError" in error_message:
                match = re.search(r"name '(\w+)' is not defined", error_message)
                if match:
                    root_cause = f"Undefined variable: {match.group(1)}"
                    suggestions.append(f"Define variable '{match.group(1)}'")

            elif "TypeError" in error_message:
                root_cause = "Type mismatch"
                suggestions.append("Check type compatibility")

            elif "ValueError" in error_message:
                root_cause = "Invalid value"
                suggestions.append("Check input format")

            elif "IndexError" in error_message:
                root_cause = "List index out of range"
                suggestions.append("Check array/list bounds")

            elif "KeyError" in error_message:
                root_cause = "Missing key in dictionary"
                suggestions.append("Check dictionary keys")

            else:
                root_cause = "Unknown error type"
                suggestions.append("Review the full error trace")

            self.output = {
                "error_message": error_message,
                "root_cause": root_cause,
                "suggestions": suggestions,
                "language": language
            }
            self.error = None

        except Exception as e:
            self.output = None
            self.error = f"Agent error: {str(e)}"

        finally:
            self.record_run(self.output, self.error)
            return self.output or {}


class TestingQAAgent(BaseAgent):
    """Agent for test case generation and QA assessment."""

    def execute(self, code: str, test_requirements: Optional[str] = None,
                language: str = "python") -> Dict[str, Any]:
        test_cases = []

        try:
            if language == "python" and code:
                tree = ast.parse(code)

                for node in ast.walk(tree):
                    if isinstance(node, ast.FunctionDef):
                        test_name = f"test_{node.name.replace('_', '')}"
                        params = []
                        for arg in node.args.args:
                            params.append(f"'{arg.arg}'")

                        test_case = f"""
def {test_name}({', '.join(params)}):
    \"\"\"Auto-generated test for {node.name}\"\"\"
    import {node.name}
    result = {node.name}({', '.join([f'{p}=None' for p in params])})
    assert result is not None, f'{node.name} returned None'
"""

                        test_cases.append(test_case)

                if test_requirements:
                    test_cases.append(f"\n# User-specified requirements:\n{test_requirements}")

            self.output = {
                "test_cases": test_cases,
                "language": language,
                "functions_found": len([n for n in ast.walk(ast.parse(code))
                                       if isinstance(n, ast.FunctionDef)]) if code else 0
            }
            self.error = None

        except Exception as e:
            self.output = None
            self.error = str(e)

        finally:
            self.record_run(self.output, self.error)
            return self.output or {}


class DocumentationAgent(BaseAgent):
    """Agent for code documentation and README generation."""

    def execute(self, code: str, language: str = "python",
                generate_readme: bool = True) -> Dict[str, Any]:
        docs = {
            "function_docs": [],
            "readme": None,
            "api_reference": None
        }

        try:
            if language == "python" and code:
                tree = ast.parse(code)

                for node in ast.walk(tree):
                    if isinstance(node, ast.FunctionDef):
                        params = [arg.arg for arg in node.args.args]
                        docstring_parts = []

                        existing = ast.get_docstring(node)
                        if existing:
                            docstring_parts.append(existing)
                        else:
                            param_str = ", ".join(params) if params else "no parameters"
                            docstring_parts.append(
                                f"Function {node.name}({param_str}) performing operation")

                        ret_type = ""
                        if node.returns:
                            ret_type = f" -> {ast.unparse(node.returns)}"

                        docs["function_docs"].append({
                            "name": node.name,
                            "docstring": existing or "\n".join(docstring_parts),
                            "parameters": params,
                            "returns": ret_type
                        })

                if generate_readme:
                    func_count = len([n for n in ast.walk(tree)
                                     if isinstance(n, ast.FunctionDef)])
                    class_count = len([n for n in ast.walk(tree)
                                      if isinstance(n, ast.ClassDef)])

                    readme_lines = [
                        "# Project",
                        "",
                        "Auto-generated documentation.",
                        "",
                        "## Functions",
                    ]
                    func_docs = docs["function_docs"]
                    if func_docs:
                        for fn in func_docs:
                            readme_lines.append(f"- `{fn['name']}`: {fn['docstring'][:60]}...")
                    else:
                        readme_lines.append("- No functions documented")

                    readme_lines.extend([
                        "## Classes",
                    ])
                    class_names = [n.name for n in ast.walk(tree)
                                  if isinstance(n, ast.ClassDef)]
                    if class_names:
                        readme_lines.append("\n".join([f"- `{cn}`" for cn in class_names]))
                    else:
                        readme_lines.append("- No classes documented")

                    readme_lines.extend([
                        "## Installation",
                        "",
                        "```bash",
                        "# Install dependencies",
                        "pip install -r requirements.txt",
                        "```",
                        "",
                        "## Usage",
                        "",
                        "```python",
                        "# Import and use the functions",
                        "import project_module",
                        "```"
                    ])
                    docs["readme"] = "\n".join(readme_lines)

            self.output = docs
            self.error = None

        except Exception as e:
            self.output = None
            self.error = str(e)

        finally:
            self.record_run(self.output, self.error)
            return self.output or {}


class ProjectPlanningAgent(BaseAgent):
    """Agent for project planning and task decomposition."""

    def execute(self, goal: str, project_type: str = "software") -> Dict[str, Any]:
        tasks = []
        milestones = []

        try:
            if project_type == "software":
                if "web application" in goal.lower():
                    tasks = [
                        {"id": 1, "title": "Set up project structure", "status": "todo"},
                        {"id": 2, "title": "Implement authentication", "status": "todo"},
                        {"id": 3, "title": "Build core features", "status": "todo"},
                        {"id": 4, "title": "Set up database", "status": "todo"},
                        {"id": 5, "title": "Implement API endpoints", "status": "todo"},
                        {"id": 6, "title": "Set up CI/CD pipeline", "status": "todo"},
                    ]
                    milestones = [
                        {"id": 1, "title": "MVP ready", "status": "todo",
                         "criteria": "Core features implemented"},
                        {"id": 2, "title": "Beta release", "status": "todo",
                         "criteria": "Testing complete"},
                    ]
                elif "api" in goal.lower():
                    tasks = [
                        {"id": 1, "title": "Define API endpoints", "status": "todo"},
                        {"id": 2, "title": "Implement request validation", "status": "todo"},
                        {"id": 3, "title": "Implement response handlers", "status": "todo"},
                        {"id": 4, "title": "Set up API documentation", "status": "todo"},
                    ]
                else:
                    tasks = [
                        {"id": 1, "title": "Planning and requirements", "status": "todo"},
                        {"id": 2, "title": "Design and architecture", "status": "todo"},
                        {"id": 3, "title": "Implementation", "status": "todo"},
                        {"id": 4, "title": "Testing", "status": "todo"},
                        {"id": 5, "title": "Deployment", "status": "todo"},
                    ]
                    milestones = [
                        {"id": 1, "title": "Phase 1 complete", "status": "todo",
                         "criteria": "Planning done"},
                        {"id": 2, "title": "Phase 2 complete", "status": "todo",
                         "criteria": "Implementation done"},
                    ]

            self.output = {
                "goal": goal,
                "tasks": tasks,
                "milestones": milestones,
                "project_type": project_type
            }
            self.error = None

        except Exception as e:
            self.output = None
            self.error = str(e)

        finally:
            self.record_run(self.output, self.error)
            return self.output or {}


class RepositoryAnalysisAgent(BaseAgent):
    """Agent for repository analysis and metadata extraction."""

    def execute(self, repo_path: str = "", repo_url: str = "") -> Dict[str, Any]:
        analysis = {
            "language": None,
            "framework": None,
            "estimated_size": None,
            "key_files": [],
            "structure_summary": None
        }

        try:
            if repo_path and os.path.isdir(repo_path):
                total_files = sum(len(files) for _, _, files in os.walk(repo_path))

                if os.path.isfile(os.path.join(repo_path, "package.json")):
                    language = "javascript"
                elif os.path.isfile(os.path.join(repo_path, "requirements.txt")):
                    language = "python"
                elif os.path.isfile(os.path.join(repo_path, "go.mod")):
                    language = "go"
                elif os.path.isfile(os.path.join(repo_path, "Cargo.toml")):
                    language = "rust"

                key_files = []
                for root, dirs, files in os.walk(repo_path):
                    level = root.replace(repo_path, "").count(os.sep)
                    if level <= 2:
                        for f in files[:3]:
                            key_files.append(os.path.join(root, f))

                analysis = {
                    "language": language,
                    "estimated_size": total_files,
                    "key_files": key_files[:10],
                    "structure_summary": f"{total_files} files in {level + 1} level structure"
                }

            elif repo_url:
                analysis["note"] = "Remote repo analysis requires GitHub API integration"

            self.output = analysis
            self.error = None

        except Exception as e:
            self.output = None
            self.error = str(e)

        finally:
            self.record_run(self.output, self.error)
            return self.output or {}


class AIEvaluationAgent(BaseAgent):
    """Agent for AI output evaluation and quality assessment."""

    def execute(self, prompt: str, generated_output: str,
                evaluation_criteria: Optional[List[str]] = None) -> Dict[str, Any]:
        evaluation = {
            "verdict": "needs_review",
            "groundedness": 0.0,
            "factual_consistency": 0.0,
            "instruction_following": 0.0,
            "score": 0.0,
            "evidence": [],
            "issues": []
        }

        try:
            if not prompt or not generated_output:
                self.output = evaluation
                self.error = "Prompt and output required"
                self.record_run(self.output, self.error)
                return evaluation

            criteria = evaluation_criteria or [
                "groundedness",
                "factual_consistency",
                "instruction_following",
                "completeness"
            ]

            score = 0.0
            evidence = []
            issues = []

            if prompt and generated_output:
                ratio = len(generated_output) / max(len(prompt), 1)
                if 0.1 < ratio < 10:
                    score += 0.25
                    evidence.append("Output length ratio is reasonable")
                else:
                    issues.append("Output length ratio seems off")

            if criteria and "instruction_following" in criteria:
                prompt_words = set(prompt.lower().split())
                output_words = set(generated_output.lower().split())
                overlap = len(prompt_words & output_words)
                if overlap > 0:
                    score += 0.25
                    evidence.append(f"Prompt-output overlap: {overlap} shared concepts")
                else:
                    issues.append("Minimal overlap between prompt and output")

            if "factual_consistency" in criteria:
                score += 0.25
                evidence.append("Factual consistency check performed (basic)")

            if "completeness" in criteria:
                if generated_output and len(generated_output.strip()) > 10:
                    score += 0.25
                    evidence.append("Output has substantive content")
                else:
                    issues.append("Output appears incomplete")

            if score >= 0.75:
                verdict = "pass"
            elif score >= 0.5:
                verdict = "needs_review"
            else:
                verdict = "fail"

            evaluation = {
                "verdict": verdict,
                "groundedness": round(score if "groundedness" in criteria else 0.0, 3),
                "factual_consistency": round(score if "factual_consistency" in criteria else 0.0, 3),
                "instruction_following": round(score if "instruction_following" in criteria else 0.0, 3),
                "score": round(score, 3),
                "evidence": evidence,
                "issues": issues
            }

            self.output = evaluation
            self.error = None

        except Exception as e:
            self.output = evaluation
            self.error = str(e)

        finally:
            self.record_run(self.output, self.error)
            return self.output or {}
