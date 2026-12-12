from fastapi import APIRouter, Query
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from app.api.schemas import Credentials, Follow, MemberInput, RepoInput, SpecInput
from app.domain.models import AuditLog, ChangeRequest, Notification, Repository, RepositoryMember, Specification, Subscription, User
from app.infrastructure.security import issue, password_hash, verify
from app.repositories.access import Access, Actor, Context, DB, EDITORS, fields, require, spec
from app.services.workflow import audit, notify

router = APIRouter()


@router.post("/auth/register", status_code=201)
def register(data: Credentials, db: DB):
    user = User(login=data.login, password_hash=password_hash(data.password))
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        require(False, 409, "Логин уже занят")
    return {"token": issue(user.id), "id": user.id, "login": user.login}


@router.post("/auth/login")
def login(data: Credentials, db: DB):
    user = db.scalar(select(User).filter_by(login=data.login))
    require(user and verify(data.password, user.password_hash), 401, "Проверьте логин и пароль")
    return {"token": issue(user.id), "id": user.id, "login": user.login}


def repo_view(repo, role):
    return dict(**fields(repo, "id", "name", "description"), role=role)


@router.get("/repos")
def repositories(db: DB, user: Actor, q: str = Query("", max_length=160)):
    rows = db.execute(select(Repository, RepositoryMember.role).join(RepositoryMember).where(
        RepositoryMember.user_id == user.id, Repository.name.icontains(q, autoescape=True)).order_by(Repository.id.desc()))
    return [repo_view(repo, role) for repo, role in rows]


@router.post("/repos", status_code=201)
def create_repo(data: RepoInput, db: DB, user: Actor):
    repo = Repository(**data.model_dump())
    db.add(repo)
    db.flush()
    member = RepositoryMember(repo_id=repo.id, user_id=user.id, role="Owner")
    db.add(member)
    audit(db, Access(repo, member, user), "repo_created", repo.id)
    return repo_view(repo, member.role)


def subscribed(db, ctx, scope):
    return db.scalar(select(Subscription).filter_by(repo_id=ctx.repo.id, user_id=ctx.user.id, scope=scope))


@router.get("/repos/{rid}")
def repository(ctx: Context, db: DB):
    return dict(**repo_view(ctx.repo, ctx.member.role), subscribed=bool(subscribed(db, ctx, 0)))


@router.get("/repos/{rid}/members")
def members(ctx: Context, db: DB):
    rows = db.execute(select(User, RepositoryMember.role).join(RepositoryMember).where(
        RepositoryMember.repo_id == ctx.repo.id).order_by(User.login))
    return [dict(id=u.id, login=u.login, role=role) for u, role in rows]


def protect_owner(db, ctx, member):
    if member and member.role == "Owner":
        count = db.scalar(select(func.count()).select_from(RepositoryMember).filter_by(repo_id=ctx.repo.id, role="Owner"))
        require(count > 1, 409, "В репозитории должен остаться владелец")


def revoke_private(db, ctx, user_id, removed):
    notes = delete(Notification).filter_by(repo_id=ctx.repo.id, user_id=user_id)
    db.execute(notes if removed else notes.where(Notification.change_id.is_not(None)))
    if removed:
        db.execute(delete(Subscription).filter_by(repo_id=ctx.repo.id, user_id=user_id))


def release_assignments(db, ctx, user_id):
    """Return active reviews to the author when their reviewer loses eligibility."""
    in_repo = select(Specification.id).filter_by(repo_id=ctx.repo.id)
    changes = db.scalars(select(ChangeRequest).where(ChangeRequest.spec_id.in_(in_repo),
        ChangeRequest.reviewer_id == user_id, ChangeRequest.state == "In Review"))
    for cr in changes:
        cr.state, cr.reviewer_id = "Draft", None
        cr.revision += 1
        audit(db, ctx, "reviewer_removed", cr.id)
        notify(db, ctx, cr, "reviewer_removed", (cr.author_id,), subscribers=False)


@router.put("/repos/{rid}/members")
def set_member(data: MemberInput, ctx: Context, db: DB):
    ctx.allow("Owner")
    user = db.scalar(select(User).filter_by(login=data.login))
    require(user, 404, "Нет зарегистрированного пользователя с таким логином")
    member = db.scalar(select(RepositoryMember).filter_by(repo_id=ctx.repo.id, user_id=user.id))
    if member:
        if data.role != member.role:
            protect_owner(db, ctx, member)
        member.role = data.role
    else:
        db.add(RepositoryMember(repo_id=ctx.repo.id, user_id=user.id, role=data.role))
    if data.role not in ("Reviewer", "Owner"):
        release_assignments(db, ctx, user.id)
    if data.role == "Developer":
        revoke_private(db, ctx, user.id, False)
    audit(db, ctx, "role_changed", f"{user.login} → {data.role}")
    return {"ok": True}


@router.delete("/repos/{rid}/members/{uid}")
def remove_member(uid: int, ctx: Context, db: DB):
    ctx.allow("Owner")
    member = db.scalar(select(RepositoryMember).filter_by(repo_id=ctx.repo.id, user_id=uid))
    require(member, 404, "Участник не найден")
    protect_owner(db, ctx, member)
    release_assignments(db, ctx, uid)
    revoke_private(db, ctx, uid, True)
    db.delete(member)
    audit(db, ctx, "member_removed", uid)
    return {"ok": True}


@router.get("/repos/{rid}/specs")
def specifications(ctx: Context, db: DB, q: str = Query("", max_length=160)):
    query = select(Specification).where(Specification.repo_id == ctx.repo.id, Specification.title.icontains(q, autoescape=True))
    if ctx.member.role == "Developer":
        query = query.where(Specification.head > 0)
    return [fields(s, "id", "title", "head") for s in db.scalars(query.order_by(Specification.id.desc()))]


@router.post("/repos/{rid}/specs", status_code=201)
def create_spec(data: SpecInput, ctx: Context, db: DB):
    ctx.allow(*EDITORS)
    obj = Specification(repo_id=ctx.repo.id, title=data.title)
    db.add(obj)
    db.flush()
    audit(db, ctx, "spec_created", obj.id)
    return fields(obj, "id", "title", "head")


@router.put("/repos/{rid}/subscription")
def subscribe(data: Follow, ctx: Context, db: DB):
    if data.scope:
        spec(db, ctx, data.scope)
    row = subscribed(db, ctx, data.scope)
    if data.enabled and not row:
        db.add(Subscription(repo_id=ctx.repo.id, user_id=ctx.user.id, scope=data.scope))
    elif row and not data.enabled:
        db.delete(row)
    return {"subscribed": data.enabled}


@router.get("/notifications")
def notifications(db: DB, user: Actor):
    rows = [fields(n, "id", "repo_id", "spec_id", "change_id", "kind", "seen", "created")
            for n in db.scalars(select(Notification).filter_by(user_id=user.id).order_by(Notification.id.desc()))]
    return {"unread": sum(not row["seen"] for row in rows), "items": rows}


@router.post("/notifications/{nid}/read")
def mark_read(nid: int, db: DB, user: Actor):
    row = db.scalar(select(Notification).filter_by(id=nid, user_id=user.id))
    require(row, 404, "Уведомление не найдено")
    row.seen = True
    return {"seen": True}


@router.get("/repos/{rid}/audit")
def audit_log(ctx: Context, db: DB):
    ctx.allow("Owner")
    return [fields(a, "id", "user_id", "action", "target", "created") for a in db.scalars(
        select(AuditLog).filter_by(repo_id=ctx.repo.id).order_by(AuditLog.id.desc()))]
