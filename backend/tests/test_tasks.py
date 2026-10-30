from tests.conftest import wait_for


def _task(client, task_id):
    return next(t for t in client.get("/api/tasks").json() if t["id"] == task_id)


def test_task_runs_and_persists_logs(client):
    task = client.post("/api/tasks", json={"name": "t", "params": {"steps": 2, "delay": 0}}).json()
    done = wait_for(lambda: (t := _task(client, task["id"]))["status"] == "done" and t)
    assert done["progress"] == 100 and done["finished_at"]
    lines = [log["line"] for log in client.get(f"/api/tasks/{task['id']}/logs").json()]
    assert lines == ["step 1/2", "step 2/2", "Completed"]
    assert [log["line"] for log in client.get(f"/api/tasks/{task['id']}/logs?after=2").json()] == ["Completed"]
    assert client.get("/api/tasks/stats").json()["done"] >= 1


def test_stop_running_task(client):
    task = client.post("/api/tasks", json={"name": "slow", "params": {"steps": 50, "delay": 1}}).json()
    wait_for(lambda: _task(client, task["id"])["status"] == "running")
    assert client.post(f"/api/tasks/{task['id']}/stop").json() == {"ok": True}
    wait_for(lambda: _task(client, task["id"])["status"] == "stopped")
    assert client.post(f"/api/tasks/{task['id']}/stop").status_code == 404


def test_job_validation(client):
    assert "demo" in client.get("/api/tasks/jobs").json()
    assert client.post("/api/tasks", json={"job": "nope"}).status_code == 400
    assert client.post("/api/tasks", json={"params": {"steps": 10_000}}).status_code == 422
