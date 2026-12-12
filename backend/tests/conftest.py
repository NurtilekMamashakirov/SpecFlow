import os
import secrets

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.infrastructure.db import database, make_engine
from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("JWT_SECRET", secrets.token_hex(32))
    engine = make_engine(f"sqlite:///{tmp_path}/test.db")
    # Run the same migrations as Compose against each isolated database.
    import app.infrastructure.db as infrastructure
    monkeypatch.setattr(infrastructure, "engine", engine)
    command.upgrade(Config("alembic.ini"), "head")
    factory = sessionmaker(engine, expire_on_commit=False)

    def session():
        with factory.begin() as db:
            yield db

    app.dependency_overrides[database] = session
    with TestClient(app) as api:
        api.engine = engine
        yield api
    app.dependency_overrides.clear()
    engine.dispose()


class Team:
    def __init__(self, client):
        self.client = client
        self.users = {}
        for role in ("Owner", "Analyst", "Reviewer", "Developer", "Outside"):
            response = client.post("/auth/register", json={"login": role.lower(), "password": secrets.token_urlsafe(15)})
            assert response.status_code == 201, response.text
            self.users[role] = response.json()
        self.repo = "/repos/" + str(self.ok("Owner", "POST", "/repos", {"name": "Workspace"})["id"])
        for role in ("Analyst", "Reviewer", "Developer"):
            self.ok("Owner", "PUT", self.repo + "/members", {"login": role.lower(), "role": role})
        self.sid = self.ok("Analyst", "POST", self.repo + "/specs", {"title": "Checkout"})["id"]
        self.spec = self.repo + f"/specs/{self.sid}"

    def call(self, role, method, path, data=None):
        return self.client.request(method, path, json=data, headers={"Authorization": "Bearer " + self.users[role]["token"]})

    def ok(self, role, method, path, data=None):
        response = self.call(role, method, path, data)
        assert response.is_success, response.text
        return response.json()

    def draft(self, text="First line", base=0, role="Analyst"):
        return self.ok(role, "POST", self.spec + "/changes", {"body": text, "base": base, "reason": "Requirement"})

    def act(self, cr, action, role, reviewer="Reviewer"):
        data = {"action": action, "revision": cr["revision"], "reviewer_id": self.users[reviewer]["id"]}
        return self.call(role, "POST", self.spec + f"/changes/{cr['id']}/actions", data)

    def advance(self, cr, action, role):
        response = self.act(cr, action, role)
        assert response.is_success, response.text
        return response.json()

    def approve(self, cr):
        return self.advance(self.advance(cr, "submit", "Analyst"), "approve", "Reviewer")


@pytest.fixture
def team(client):
    return Team(client)
