import io
import json
import zipfile
from typing import Literal

from fastapi import APIRouter, Response
from sqlalchemy import select

from app.api.schemas import Action, Comment, Draft, Edit
from app.api.workspace import subscribed
from app.domain.content import diff, sections
from app.domain.models import ChangeRequest, Review, ReviewComment, SpecificationVersion, User
from app.repositories.access import Context, DB, change, fields, require, spec, version
from app.services import workflow

router = APIRouter(prefix="/repos/{rid}/specs/{sid}")


def change_view(db, cr):
    return dict(**fields(cr, "id", "author_id", "reviewer_id", "base", "revision", "state", "reason", "created"),
                author=db.get(User, cr.author_id).login)


def version_view(db, v):
    return dict(**fields(v, "id", "number", "created", "author_id", "reason", "change_id"), author=db.get(User, v.author_id).login)


@router.get("")
def detail(sid: int, ctx: Context, db: DB):
    obj = spec(db, ctx, sid)
    versions = db.scalars(select(SpecificationVersion).filter_by(spec_id=sid).order_by(SpecificationVersion.number.desc()))
    changes = [] if ctx.member.role == "Developer" else [change_view(db, cr) for cr in db.scalars(
        select(ChangeRequest).filter_by(spec_id=sid).order_by(ChangeRequest.id.desc()))]
    return dict(**fields(obj, "id", "title", "head"), subscribed=bool(subscribed(db, ctx, sid)),
                body=version(db, sid, obj.head).body if obj.head else "",
                versions=[version_view(db, v) for v in versions], changes=changes)


@router.get("/versions/{number}")
def historical(sid: int, number: int, ctx: Context, db: DB):
    spec(db, ctx, sid)
    v = version(db, sid, number)
    return dict(**version_view(db, v), body=v.body)


@router.post("/versions/{number}/restore", status_code=201)
def restore(sid: int, number: int, ctx: Context, db: DB):
    obj = spec(db, ctx, sid)
    v = version(db, sid, number)
    cr = workflow.create_draft(db, ctx, obj, v.body, f"Восстановление версии {number}", obj.head)
    workflow.audit(db, ctx, "restore", f"v{number} → CR {cr.id}")
    return change_view(db, cr)


@router.get("/diff")
def compare(sid: int, before: int, after: int, ctx: Context, db: DB):
    spec(db, ctx, sid)
    return diff(version(db, sid, before).body, version(db, sid, after).body)


@router.post("/changes", status_code=201)
def draft(sid: int, data: Draft, ctx: Context, db: DB):
    obj = spec(db, ctx, sid)
    return change_view(db, workflow.create_draft(db, ctx, obj, data.body, data.reason, data.base))


@router.get("/changes/{cid}")
def request_detail(sid: int, cid: int, ctx: Context, db: DB):
    cr = change(db, ctx, sid, cid)
    comments = [dict(**fields(c, "body", "created"), author=db.get(User, c.user_id).login)
                for c in db.scalars(select(ReviewComment).filter_by(change_id=cid).order_by(ReviewComment.id))]
    reviews = [dict(**fields(r, "decision", "created", "revision"), reviewer=db.get(User, r.user_id).login)
               for r in db.scalars(select(Review).filter_by(change_id=cid).order_by(Review.id))]
    return dict(**change_view(db, cr), body=cr.body, comments=comments, reviews=reviews,
                diff=diff(version(db, sid, cr.base).body if cr.base else "", cr.body))


@router.put("/changes/{cid}")
def edit(sid: int, cid: int, data: Edit, ctx: Context, db: DB):
    cr = change(db, ctx, sid, cid)
    workflow.edit(db, ctx, spec(db, ctx, sid), cr, data)
    return change_view(db, cr)


@router.post("/changes/{cid}/actions")
def act(sid: int, cid: int, data: Action, ctx: Context, db: DB):
    cr = change(db, ctx, sid, cid)
    workflow.transition(db, ctx, spec(db, ctx, sid), cr, data)
    return change_view(db, cr)


@router.post("/changes/{cid}/comments", status_code=201)
def comment(sid: int, cid: int, data: Comment, ctx: Context, db: DB):
    cr = change(db, ctx, sid, cid)
    db.add(ReviewComment(change_id=cid, user_id=ctx.user.id, body=data.body))
    workflow.notify(db, ctx, cr, "comment", (cr.author_id, cr.reviewer_id))
    return {"ok": True}


@router.get("/export")
def export(sid: int, format: Literal["markdown", "json", "zip"], ctx: Context, db: DB):
    obj = spec(db, ctx, sid)
    require(obj.head, 409, "Сначала опубликуйте версию")
    v = version(db, sid, obj.head)
    payload = dict(repository_id=ctx.repo.id, specification_id=sid, title=obj.title, version_id=v.id,
                   **version_view(db, v), **sections(v.body), markdown=v.body)
    if format == "json":
        return payload
    header = f"<!-- SpecFlow: spec={sid} version_id={v.id} v{v.number} author={payload['author']} date={payload['created']} -->\n"
    markdown = header + v.body
    if format == "markdown":
        return Response(markdown, media_type="text/markdown")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("specification.md", markdown)
        archive.writestr("context.json", json.dumps(payload, ensure_ascii=False, indent=2))
        archive.writestr("README.md", "Контекст утверждённой версии. Прочитайте specification.md и context.json перед изменением кода.\n")
    return Response(buffer.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="spec-{sid}-v{v.number}.zip"'})
