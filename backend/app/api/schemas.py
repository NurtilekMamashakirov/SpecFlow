from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Login = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, pattern=r"^[a-z0-9_.-]{3,60}$")]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
Role = Literal["Owner", "Analyst", "Reviewer", "Developer"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Credentials(Input):
    login: Login
    password: str = Field(min_length=10, max_length=128)


class RepoInput(Input):
    name: Name
    description: str = Field(default="", max_length=2000)


class MemberInput(Input):
    login: Login
    role: Role


class SpecInput(Input):
    title: Name


class Draft(Input):
    body: str = Field(min_length=1, max_length=100000)
    reason: Note
    base: int = Field(ge=0)


class Edit(Draft):
    revision: int = Field(ge=1)


class Action(Input):
    action: Literal["submit", "approve", "request_changes", "reject", "merge"]
    revision: int = Field(ge=1)
    reviewer_id: int | None = Field(default=None, gt=0)


class Comment(Input):
    body: Note


class Follow(Input):
    scope: int = Field(ge=0)
    enabled: bool
