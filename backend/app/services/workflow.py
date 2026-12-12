from sqlalchemy import select

from app.domain.models import AuditLog, ChangeRequest, Notification, RepositoryMember, Review, SpecificationVersion, Subscription
from app.repositories.access import EDITORS, REVIEWERS, require


def audit(db, ctx, action, target):
    db.add(AuditLog(repo_id=ctx.repo.id, user_id=ctx.user.id, action=action, target=str(target)))


def notify(db, ctx, cr, kind, direct=(), subscribers=True):
    public = kind == "published"
    targets = set(direct)
    if subscribers:
        targets.update(db.scalars(select(Subscription.user_id).where(
            Subscription.repo_id == ctx.repo.id, Subscription.scope.in_([0, cr.spec_id]))))
    targets.discard(ctx.user.id)
    members = db.scalars(select(RepositoryMember).where(
        RepositoryMember.repo_id == ctx.repo.id, RepositoryMember.user_id.in_(targets)))
    for member in members:
        if public or member.role != "Developer":
            db.add(Notification(user_id=member.user_id, repo_id=ctx.repo.id, spec_id=cr.spec_id,
                                change_id=None if public else cr.id, kind=kind))


def create_draft(db, ctx, spec, body, reason, base):
    ctx.allow(*EDITORS)
    require(base == spec.head, 409, "База изменилась. Обновите спецификацию")
    cr = ChangeRequest(spec_id=spec.id, base=base, body=body, reason=reason, author_id=ctx.user.id)
    db.add(cr)
    db.flush()
    audit(db, ctx, "draft_created", cr.id)
    return cr


def edit(db, ctx, spec, cr, data):
    ctx.allow(*EDITORS)
    require(cr.author_id == ctx.user.id, 403, "Изменять запрос может автор")
    require(cr.revision == data.revision, 409, "Запрос уже изменился")
    rebase = cr.base != spec.head and data.base == spec.head
    editable = cr.state in ("Draft", "Changes Requested") or (rebase and cr.state in ("In Review", "Approved"))
    require(editable, 409, "Запрос недоступен для редактирования")
    require(data.base == spec.head, 409, "Сверьте текст с текущей версией")
    cr.base, cr.body, cr.reason, cr.state = data.base, data.body, data.reason, "Draft"
    cr.revision += 1
    audit(db, ctx, "draft_updated", cr.id)


def transition(db, ctx, spec, cr, data):
    require(cr.revision == data.revision, 409, "Запрос уже изменился. Обновите экран")
    action = data.action
    if action == "submit":
        ctx.allow(*EDITORS)
        require(cr.author_id == ctx.user.id, 403, "Отправить может автор")
        require(cr.state in ("Draft", "Changes Requested"), 409, "Запрос уже отправлен")
        require(cr.base == spec.head, 409, "Требуется перенос на текущую версию")
        member = db.scalar(select(RepositoryMember).filter_by(repo_id=ctx.repo.id, user_id=data.reviewer_id))
        require(member and member.role in REVIEWERS and member.user_id != cr.author_id, 422, "Выберите другого ревьюера")
        cr.state, cr.reviewer_id = "In Review", member.user_id
        notify(db, ctx, cr, "review_created")
        notify(db, ctx, cr, "assigned", (member.user_id,), subscribers=False)
    elif action == "merge":
        ctx.allow(*EDITORS)
        require(ctx.member.role == "Owner" or cr.author_id == ctx.user.id, 403, "Публикует автор или владелец")
        require(cr.state == "Approved", 409, "Требуется утверждение")
        require(cr.base == spec.head, 409, "Конфликт базовой версии. Перенесите изменения и повторите ревью")
        spec.head += 1
        db.add(SpecificationVersion(spec_id=spec.id, change_id=cr.id, number=spec.head,
                                    author_id=cr.author_id, body=cr.body, reason=cr.reason))
        cr.state = "Merged"
        notify(db, ctx, cr, "published", (cr.author_id, cr.reviewer_id))
    else:
        ctx.allow(*REVIEWERS)
        require(ctx.user.id != cr.author_id and ctx.user.id == cr.reviewer_id, 403, "Решение принимает назначенный ревьюер")
        require(cr.state == "In Review", 409, "Запрос не находится на ревью")
        cr.state, event = {"approve": ("Approved", "approved"), "request_changes": ("Changes Requested", "changes_requested"),
                           "reject": ("Rejected", "rejected")}[action]
        db.add(Review(change_id=cr.id, user_id=ctx.user.id, decision=cr.state, revision=cr.revision))
        notify(db, ctx, cr, event, (cr.author_id,))
    cr.revision += 1
    audit(db, ctx, action, cr.id)
    db.flush()
