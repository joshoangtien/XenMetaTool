from fastapi.testclient import TestClient

from app.main import app


def test_health_and_settings():
    with TestClient(app) as c:
        assert c.get("/api/health").json()["status"] == "ok"
        assert "concurrency" in c.get("/api/settings").json()
        assert c.put("/api/settings", json={"concurrency": "4"}).json() == {"ok": True}
        assert c.get("/api/settings").json()["concurrency"] == "4"


def test_task_runs_and_streams_logs():
    with TestClient(app) as c:
        task = c.post("/api/tasks", json={"name": "t", "steps": 2}).json()
        logs = c.get(f"/api/tasks/{task['id']}/logs").text
        assert "step 2/2" in logs and "event: end" in logs
        done = next(t for t in c.get("/api/tasks").json() if t["id"] == task["id"])
        assert done["status"] == "done" and done["progress"] == 100
