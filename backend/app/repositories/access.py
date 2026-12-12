from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.models import ChangeRequest, Repository, RepositoryMember, Specification, SpecificationVersion, User
from app.infrastructure.db import database
from app.infrastructure.security import subject

DB = Annotated[Session, Depends(database)]
bearer = HTTPBearer(auto_error=False)
EDITORS = ("Analyst", "Owner")
REVIEWERS = ("Reviewer", "Owner")


def require(condition, code, message):
    if not condition:
        raise HTTPException(code, message)


def account(db: DB, auth: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    try:
        user = db.get(User, subject(auth.credentials)) if auth else None
    except (jwt.PyJWTError, ValueError):
        user = None
    require(user, 401, "Войдите снова")
    return user


Actor = Annotated[User, Depends(account)]


@dataclass
class Access:
    repo: Repository
    member: RepositoryMember
    user: User

    def allow(self, *roles):
        require(self.member.role in roles, 403, "Недостаточно прав")


def access(rid: int, db: DB, user: Actor, request: Request):
    query = select(Repository).where(Repository.id == rid)
    if request.method not in ("GET", "HEAD"):
        query = query.with_for_update()
    repo = db.scalar(query)
    member = db.scalar(select(RepositoryMember).filter_by(repo_id=rid, user_id=user.id))
    require(repo and member, 404, "Репозиторий не найден")
    return Access(repo, member, user)


Context = Annotated[Access, Depends(access)]


def spec(db, ctx, sid):
    obj = db.scalar(select(Specification).filter_by(id=sid, repo_id=ctx.repo.id))
    require(obj and (ctx.member.role != "Developer" or obj.head), 404, "Спецификация не найдена")
    return obj


def version(db, sid, number):
    obj = db.scalar(select(SpecificationVersion).filter_by(spec_id=sid, number=number))
    require(obj, 404, "Версия не найдена")
    return obj


def change(db, ctx, sid, cid):
    ctx.allow("Owner", "Analyst", "Reviewer")
    spec(db, ctx, sid)
    obj = db.scalar(select(ChangeRequest).filter_by(id=cid, spec_id=sid))
    require(obj, 404, "Запрос не найден")
    return obj


def fields(row, *keys):
    def value(key):
        data = getattr(row, key)
        if isinstance(data, datetime):
            return (data if data.tzinfo else data.replace(tzinfo=timezone.utc)).isoformat()
        return data
    return {k: value(k) for k in keys}
