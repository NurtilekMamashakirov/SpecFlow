import io
import json
import zipfile

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DatabaseError

from app.domain.content import diff, sections


def test_diff_numbers_and_reconstruction():
    rows = diff("one\ntwo\nsame\n", "one\nthree\nsame\nplus\n")
    assert (rows["added"], rows["removed"]) == (2, 1)
    assert [(r["kind"], r["old"], r["new"]) for r in rows["lines"]] == [
        ("equal", 1, 1), ("delete", 2, None), ("add", None, 2), ("equal", 3, 3), ("add", None, 4)]
    assert diff("a", "a\n")["added"] == 1
    assert diff("", "")["lines"] == []


def test_structured_context():
    s = sections("## Требования\n- Search\n## Ограничения\n- Offline\n## Критерии приёмки\n- 1s\n")
    assert s == {"requirements": ["Search"], "constraints": ["Offline"], "acceptance_criteria": ["1s"]}


@pytest.mark.parametrize("role", ["Analyst", "Reviewer", "Developer", "Outside"])
def test_only_owner_changes_members(team, role):
    assert team.call(role, "PUT", team.repo + "/members", {"login": "outside", "role": "Owner"}).status_code in (403, 404)


def test_role_scoping_and_last_owner(team):
    other = team.ok("Developer", "POST", "/repos", {"name": "Another"})
    assert other["role"] == "Owner"
    assert team.call("Developer", "POST", team.repo + "/specs", {"title": "Hidden"}).status_code == 403
    assert team.call("Owner", "PUT", team.repo + "/members", {"login": "owner", "role": "Developer"}).status_code == 409
    assert team.call("Reviewer", "POST", team.spec + "/changes", {"body": "x", "base": 0, "reason": "x"}).status_code == 403


def test_isolation_and_developer_visibility(team):
    cr = team.draft()
    assert team.ok("Developer", "GET", team.repo + "/specs") == []
    for path in [team.repo, team.repo + "/specs", team.spec, team.spec + "/export?format=json", team.spec + f"/changes/{cr['id']}"]:
        assert team.call("Outside", "GET", path).status_code == 404
    assert team.call("Developer", "GET", team.spec).status_code == 404
    other = team.ok("Owner", "POST", "/repos", {"name": "Second"})["id"]
    assert team.call("Owner", "GET", f"/repos/{other}/specs/{team.sid}").status_code == 404
    assert team.client.get(team.spec).status_code == 401


def test_independent_reviewer_and_only_approved_merge(team):
    cr = team.draft(role="Owner")
    assert team.act(cr, "submit", "Owner", "Owner").status_code == 422
    assert team.act(cr, "merge", "Owner").status_code == 409
    submitted = team.advance(cr, "submit", "Owner")
    assert team.act(submitted, "approve", "Owner").status_code == 403
    rejected = team.advance(submitted, "reject", "Reviewer")
    assert rejected["state"] == "Rejected"
    assert team.act(rejected, "merge", "Owner").status_code == 409


def test_end_to_end_review_publish_export_notifications(team):
    team.ok("Developer", "PUT", team.repo + "/subscription", {"scope": 0, "enabled": True})
    team.ok("Owner", "PUT", team.repo + "/subscription", {"scope": team.sid, "enabled": True})
    cr = team.advance(team.draft(), "submit", "Analyst")
    reviewer = team.ok("Reviewer", "GET", "/notifications")
    assert reviewer["unread"] == 1 and reviewer["items"][0]["kind"] == "assigned"
    crpath = team.spec + f"/changes/{cr['id']}"
    team.ok("Reviewer", "POST", crpath + "/comments", {"body": "Add acceptance criteria"})
    cr = team.advance(cr, "request_changes", "Reviewer")
    body = "## Requirements\n- Search\n## Constraints\n- Offline\n## Acceptance criteria\n- Result in 1s"
    cr = team.ok("Analyst", "PUT", crpath, {"revision": cr["revision"], "base": 0, "body": body, "reason": "Added criteria"})
    cr = team.approve(cr)
    assert team.advance(cr, "merge", "Analyst")["state"] == "Merged"
    detail = team.ok("Reviewer", "GET", crpath)
    assert len(detail["reviews"]) == 2 and detail["comments"][0]["author"] == "reviewer"
    dev = team.ok("Developer", "GET", team.spec)
    assert dev["body"] == body and dev["changes"] == [] and dev["head"] == 1
    items = team.ok("Developer", "GET", "/notifications")
    assert items["unread"] == 1 and items["items"][0]["change_id"] is None
    nid = items["items"][0]["id"]
    assert team.call("Reviewer", "POST", f"/notifications/{nid}/read").status_code == 404
    team.ok("Developer", "POST", f"/notifications/{nid}/read")
    assert team.ok("Developer", "GET", "/notifications")["unread"] == 0
    assert {"review_created", "comment", "changes_requested", "approved", "published"} <= {
        n["kind"] for n in team.ok("Owner", "GET", "/notifications")["items"]}
    assert team.call("Developer", "GET", crpath).status_code == 403
    exported = team.ok("Developer", "GET", team.spec + "/export?format=json")
    assert exported["requirements"] == ["Search"] and exported["markdown"] == body
    assert team.call("Developer", "GET", team.spec + "/export?format=markdown").text.endswith(body)
    zipped = team.call("Developer", "GET", team.spec + "/export?format=zip")
    with zipfile.ZipFile(io.BytesIO(zipped.content)) as archive:
        assert json.loads(archive.read("context.json")) == exported
    assert {"role_changed", "spec_created", "submit", "approve", "merge"} <= {
        e["action"] for e in team.ok("Owner", "GET", team.repo + "/audit")}


def test_conflict_rebase_restore_and_immutable_versions(team):
    first = team.approve(team.draft("alpha"))
    second = team.approve(team.draft("beta"))
    team.advance(first, "merge", "Analyst")
    assert team.act(second, "merge", "Analyst").status_code == 409
    updated = team.ok("Analyst", "PUT", team.spec + f"/changes/{second['id']}", {
        "revision": second["revision"], "body": "alpha\nbeta", "reason": "Manual resolution", "base": 1})
    assert team.act(updated, "merge", "Analyst").status_code == 409
    team.advance(team.approve(updated), "merge", "Analyst")
    restored = team.ok("Analyst", "POST", team.spec + "/versions/1/restore")
    team.advance(team.approve(restored), "merge", "Analyst")
    versions = [team.ok("Developer", "GET", team.spec + f"/versions/{n}") for n in (1, 2, 3)]
    assert [v["body"] for v in versions] == ["alpha", "alpha\nbeta", "alpha"]
    assert versions[0]["id"] != versions[2]["id"]
    assert team.ok("Developer", "GET", team.spec + "/diff?before=1&after=3")["added"] == 0
    with pytest.raises(DatabaseError), team.client.engine.begin() as conn:
        conn.execute(text("UPDATE versions SET body='different'"))
    assert "restore" in {e["action"] for e in team.ok("Owner", "GET", team.repo + "/audit")}


def test_stale_edit_and_revoked_access(team):
    cr = team.draft()
    sent = team.advance(cr, "submit", "Analyst")
    assert team.act(cr, "submit", "Analyst").status_code == 409
    uid = team.users["Reviewer"]["id"]
    team.ok("Owner", "DELETE", team.repo + f"/members/{uid}")
    assert team.act(sent, "approve", "Reviewer").status_code == 404
    refreshed = team.ok("Analyst", "GET", team.spec + f"/changes/{cr['id']}")
    assert refreshed["state"] == "Draft" and refreshed["reviewer_id"] is None
    assert team.act(refreshed, "submit", "Analyst", "Owner").is_success
    assert team.ok("Reviewer", "GET", "/notifications")["items"] == []


def test_credentials_validation(client):
    payload = {"login": "alice", "password": "Example-only-123"}
    assert client.post("/auth/register", json=payload).status_code == 201
    assert client.post("/auth/register", json=payload).status_code == 409
    assert client.post("/auth/login", json=payload).status_code == 200
    assert client.post("/auth/login", json={**payload, "password": "incorrect-example"}).status_code == 401
    assert client.post("/auth/register", json={"login": "ab", "password": "x"}).status_code == 422
    assert client.get("/repos", headers={"Authorization": "Bearer invalid"}).status_code == 401


def test_subscription_scope_deduplication_and_unsubscribe(team):
    for scope in (0, team.sid):
        team.ok("Owner", "PUT", team.repo + "/subscription", {"scope": scope, "enabled": True})
    first = team.advance(team.approve(team.draft()), "merge", "Analyst")
    assert first["state"] == "Merged"
    def published():
        return [n for n in team.ok("Owner", "GET", "/notifications")["items"] if n["kind"] == "published"]
    assert len(published()) == 1
    for scope in (0, team.sid):
        team.ok("Owner", "PUT", team.repo + "/subscription", {"scope": scope, "enabled": False})
    team.advance(team.approve(team.draft("Second", base=1)), "merge", "Analyst")
    assert len(published()) == 1


def test_only_assigned_reviewer_can_decide(team):
    submitted = team.advance(team.draft(), "submit", "Analyst")
    assert team.act(submitted, "approve", "Owner").status_code == 403
    assert team.act(submitted, "approve", "Analyst").status_code == 403
    assert team.act(submitted, "approve", "Developer").status_code == 403
    assert team.act(submitted, "merge", "Reviewer").status_code == 403


def test_expired_and_wrongly_signed_jwt(client):
    from datetime import datetime, timedelta, timezone
    import os
    import jwt
    response = client.post("/auth/register", json={"login": "session", "password": "Example-only-456"})
    user_id = response.json()["id"]
    now = datetime.now(timezone.utc)
    for key, expiry in [(os.environ["JWT_SECRET"], now - timedelta(seconds=1)), ("x" * 32, now + timedelta(hours=1))]:
        token = jwt.encode({"sub": str(user_id), "exp": expiry, "iat": now - timedelta(hours=2)}, key, algorithm="HS256")
        assert client.get("/repos", headers={"Authorization": "Bearer " + token}).status_code == 401
