"""Request schemas with strict validation for public API endpoints."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

ALLOWED_AGENT_NAMES = frozenset(
    {
        "code-review",
        "debugging",
        "testing-qa",
        "documentation",
        "project-planning",
        "repo-analysis",
        "evaluation",
    }
)


class StrictRequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CodeReviewRequest(StrictRequestModel):
    code: str = Field(min_length=1, max_length=50_000)
    language: Literal["python"] = "python"

    @field_validator("code")
    @classmethod
    def _code_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("code must not be blank")
        return value


class EvaluationRequest(StrictRequestModel):
    agent_name: str = Field(default="code-review", min_length=1, max_length=100)
    output: str = Field(min_length=1, max_length=20_000)
    prompt: Optional[str] = Field(default=None, max_length=20_000)

    @field_validator("agent_name")
    @classmethod
    def _allowed_agent_name(cls, value: str) -> str:
        if value not in ALLOWED_AGENT_NAMES:
            raise ValueError("unsupported agent_name")
        return value

    @field_validator("output")
    @classmethod
    def _output_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("output must not be blank")
        return value

    @field_validator("prompt")
    @classmethod
    def _prompt_not_blank(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not value.strip():
            raise ValueError("prompt must not be blank when supplied")
        return value


class WorkspaceRequest(StrictRequestModel):
    name: str = Field(min_length=1, max_length=200)
    description: Optional[str] = Field(default="", max_length=2_000)
    is_private: bool = True

    @field_validator("name", mode="before")
    @classmethod
    def _strip_name(cls, value):
        if isinstance(value, str):
            return value.strip()
        return value
