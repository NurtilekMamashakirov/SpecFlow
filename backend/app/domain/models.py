from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db import Record


class User(Record):
    __tablename__ = "users"
    login: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]


class Repository(Record):
    __tablename__ = "repositories"
    name: Mapped[str]
    description: Mapped[str]


class RepositoryMember(Record):
    __tablename__ = "members"
    __table_args__ = (UniqueConstraint("repo_id", "user_id"),)
    repo_id: Mapped[int] = mapped_column(ForeignKey("repositories.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    role: Mapped[str]


class Specification(Record):
    __tablename__ = "specifications"
    repo_id: Mapped[int] = mapped_column(ForeignKey("repositories.id"), index=True)
    title: Mapped[str]
    head: Mapped[int] = mapped_column(default=0)


class ChangeRequest(Record):
    __tablename__ = "changes"
    spec_id: Mapped[int] = mapped_column(ForeignKey("specifications.id"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    base: Mapped[int]
    revision: Mapped[int] = mapped_column(default=1)
    state: Mapped[str] = mapped_column(default="Draft")
    body: Mapped[str]
    reason: Mapped[str]


class SpecificationVersion(Record):
    __tablename__ = "versions"
    __table_args__ = (UniqueConstraint("spec_id", "number"),)
    spec_id: Mapped[int] = mapped_column(ForeignKey("specifications.id"))
    change_id: Mapped[int] = mapped_column(ForeignKey("changes.id"), unique=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    number: Mapped[int]
    body: Mapped[str]
    reason: Mapped[str]


class Review(Record):
    __tablename__ = "reviews"
    change_id: Mapped[int] = mapped_column(ForeignKey("changes.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    decision: Mapped[str]
    revision: Mapped[int]


class ReviewComment(Record):
    __tablename__ = "comments"
    change_id: Mapped[int] = mapped_column(ForeignKey("changes.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str]


class Subscription(Record):
    __tablename__ = "subscriptions"
    __table_args__ = (UniqueConstraint("repo_id", "user_id", "scope"),)
    repo_id: Mapped[int] = mapped_column(ForeignKey("repositories.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    scope: Mapped[int]  # 0 = whole repository, otherwise a validated specification ID


class Notification(Record):
    __tablename__ = "notifications"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    repo_id: Mapped[int] = mapped_column(ForeignKey("repositories.id"))
    spec_id: Mapped[int] = mapped_column(ForeignKey("specifications.id"))
    change_id: Mapped[int | None] = mapped_column(ForeignKey("changes.id"))
    kind: Mapped[str]
    seen: Mapped[bool] = mapped_column(default=False)


class AuditLog(Record):
    __tablename__ = "audit_log"
    repo_id: Mapped[int] = mapped_column(ForeignKey("repositories.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str]
    target: Mapped[str]
