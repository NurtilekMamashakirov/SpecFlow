"""Create a new isolated demo team and exercise the running REST API."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import io
import json
from pathlib import Path
import secrets
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import zipfile


class Client:
    def __init__(self, origin, token=None):
        self.origin, self.token = origin, token

    def raw(self, method, path, data=None):
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        req = Request(self.origin + path, method=method, headers=headers,
                      data=None if data is None else json.dumps(data).encode())
        with urlopen(req, timeout=20) as response:
            return response.read()

    def call(self, method, path, data=None):
        return json.loads(self.raw(method, path, data))


def decision(client, path, change, action, reviewer_id=None):
    return client.call("POST", f"{path}/changes/{change['id']}/actions",
                       dict(action=action, revision=change["revision"], reviewer_id=reviewer_id))


def main(origin):
    folder = Path(__file__).resolve().parents[1] / ".tools"
    folder.mkdir(exist_ok=True)
    suffix = secrets.token_hex(3)
    accounts, clients, ids = {}, {}, {}
    for role in ("Owner", "Analyst", "Reviewer", "Developer"):
        account = dict(login=role.lower() + "." + suffix, password=secrets.token_hex(10))
        auth = Client(origin).call("POST", "/auth/register", account)
        accounts[role] = account
        clients[role], ids[role] = Client(origin, auth["token"]), auth["id"]
    credentials = folder / f"demo-{suffix}.json"
    with credentials.open("x") as out:
        credentials.chmod(0o600)
        json.dump(accounts, out, indent=2)
    print(f"Локальные демо-аккаунты: {credentials}", flush=True)
    owner, analyst, reviewer, dev = (clients[k] for k in ("Owner", "Analyst", "Reviewer", "Developer"))
    repo = owner.call("POST", "/repos", dict(name="Atlas / Search",
        description="Спецификации команды поиска и навигации каталога."))
    root = f"/repos/{repo['id']}"
    for role in ("Analyst", "Reviewer", "Developer"):
        owner.call("PUT", root + "/members", dict(login=accounts[role]["login"], role=role))
    dev.call("PUT", root + "/subscription", dict(scope=0, enabled=True))
    sid = analyst.call("POST", root + "/specs", {"title": "Поиск в каталоге"})["id"]
    path = root + f"/specs/{sid}"
    body = ("## Требования\n- Искать по названию товара.\n- Показывать до 10 результатов.\n\n"
            "## Ограничения\n- Сохранять фильтр категории.\n\n## Критерии приёмки\n- Ответ за 500 мс.")
    def draft(body, reason, base):
        return analyst.call("POST", path + "/changes", dict(body=body, reason=reason, base=base))
    def submit(cr):
        return decision(analyst, path, cr, "submit", ids["Reviewer"])
    first = submit(draft(body, "Первое издание", 0))
    assignment = reviewer.call("GET", "/notifications")["items"][0]
    assert assignment["change_id"] == first["id"] and assignment["kind"] == "assigned"
    reviewer.call("POST", path + f"/changes/{first['id']}/comments", {"body": "Уточните условия замера времени ответа."})
    returned = decision(reviewer, path, first, "request_changes")
    revised = body.replace("Ответ за 500 мс.", "95% запросов возвращают результат за 500 мс.")
    edited = analyst.call("PUT", path + f"/changes/{first['id']}", dict(body=revised, base=0,
        reason="Критерии первого релиза", revision=returned["revision"]))
    decision(analyst, path, decision(reviewer, path, submit(edited), "approve"), "merge")
    assert dev.call("GET", "/notifications")["items"][0]["kind"] == "published"
    # Submit two independently approved proposals against the same head.
    approved = [decision(reviewer, path, submit(draft(revised + "\n" + line, reason, 1)), "approve")
                for line, reason in [("- Проверять пустой запрос.", "Пустой запрос"), ("- Проверять кириллицу.", "Поиск на русском")]]
    def publish(cr):
        try:
            decision(analyst, path, cr, "merge")
            return 200
        except HTTPError as exc:
            return exc.code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(publish, approved)) == [200, 409]
    exported = dev.call("GET", path + "/export?format=json")
    assert exported["number"] == 2 and exported["constraints"]
    assert dev.raw("GET", path + "/export?format=markdown").decode().endswith(exported["markdown"])
    with zipfile.ZipFile(io.BytesIO(dev.raw("GET", path + "/export?format=zip"))) as archive:
        assert json.loads(archive.read("context.json")) == exported
    pending = submit(draft(exported["markdown"].replace("до 10", "до 20"), "Расширить выдачу до 20 результатов", 2))
    assert reviewer.call("GET", path + f"/changes/{pending['id']}")["diff"]["added"] == 1
    print(f"Репозиторий {repo['id']}, спецификация {sid}, активный запрос {pending['id']}.")
    print("OK: возврат на доработку, ревью, публикация, уведомления, три формата экспорта, параллельная публикация 200/409.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", default="http://127.0.0.1:8000")
    main(parser.parse_args().origin)
