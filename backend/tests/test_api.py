import json
import os

os.environ["PROVIDER"] = "demo"

import time
from uuid import uuid4

from fastapi.testclient import TestClient


def make_client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path.parent / (tmp_path.name + "_data")))
    from app.config import get_settings
    get_settings.cache_clear()
    import importlib, app.main as m
    importlib.reload(m)
    c = TestClient(m.app)
    email = f'api-test-{uuid4().hex}@example.com'
    auth = c.post('/api/auth/register', json={'name': 'API Test', 'email': email, 'password': 'ApiTestPass123!'})
    assert auth.status_code == 201, auth.text
    c.headers.update({'Authorization': f"Bearer {auth.json()['access_token']}"})
    return c


def wait_ready(c, rid):
    for _ in range(100):
        r = c.get(f"/api/repos/{rid}").json()
        if r["status"] in {"ready", "error"}:
            return r
        time.sleep(0.05)
    raise AssertionError("indexing timed out")


def test_full_flow(tmp_path, monkeypatch, repo_root):
    c = make_client(tmp_path, monkeypatch)
    assert c.get("/api/health").json()["llm_configured"]
    r = c.post("/api/repos", json={"kind": "path", "value": str(repo_root)})
    assert r.status_code == 201
    rid = r.json()["id"]
    info = wait_ready(c, rid)
    assert info["status"] == "ready" and info["stats"]["files"] == 5

    tree = c.get(f"/api/repos/{rid}/tree").json()
    assert {n["name"] for n in tree["children"]} >= {"api", "web"}
    f = c.get(f"/api/repos/{rid}/file", params={"path": "api/db.py"}).json()
    assert "get_user" in f["content"] and f["language"] == "python"
    assert c.get(f"/api/repos/{rid}/file", params={"path": "../x"}).status_code == 404

    with c.stream("POST", f"/api/repos/{rid}/chat", json={"question": "where is the session token created?"}) as resp:
        events = [json.loads(l[6:]) for l in resp.iter_lines() if l.startswith("data: ")]
    kinds = [e["type"] for e in events]
    assert kinds[0] == "start" and kinds[-1] == "done" and "answer" in kinds
    ans = next(e for e in events if e["type"] == "answer")
    assert ans["citations"] and ans["citations"][0]["status"] == "verified"

    assert c.delete(f"/api/repos/{rid}").status_code == 204
    assert c.get(f"/api/repos/{rid}").status_code == 404


def test_rejects_bad_sources(tmp_path, monkeypatch):
    c = make_client(tmp_path, monkeypatch)
    assert c.post("/api/repos", json={"kind": "path", "value": "/definitely/not/here"}).status_code == 400
    assert c.post("/api/repos", json={"kind": "git", "value": "--upload-pack=evil"}).status_code == 400
    assert c.post("/api/repos/upload", files={"file": ("x.zip", b"notzip")}).status_code == 400
