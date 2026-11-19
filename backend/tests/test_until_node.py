"""until_node: run from trigger up to a node, or test a disconnected node alone."""

from tests.test_workflows import edge, finished, node


def test_until_node_stops_before_later_steps(client):
    body = {
        "name": "Until",
        "nodes": [
            node("t", "trigger.manual"),
            node("a", "data.set", fields=[{"key": "x", "value": "1"}]),
            node("b", "data.set", fields=[{"key": "y", "value": "2"}]),
        ],
        "edges": [edge("t", "a"), edge("a", "b")],
    }
    wf = client.post("/api/workflows", json=body).json()
    run = client.post(f"/api/workflows/{wf['id']}/run", json={"until_node": "a"}).json()
    result = finished(client, run["id"])
    assert result["run"]["status"] == "done", result["logs"]
    assert result["nodes"]["a"]["status"] == "done"
    assert "b" not in result["nodes"] or result["nodes"]["b"].get("status") != "done"
    assert any("stopped at" in (line.get("line") or "") for line in result["logs"])


def test_until_disconnected_node_runs_alone(client):
    body = {
        "name": "Alone",
        "nodes": [
            node("t", "trigger.manual"),
            node("solo", "data.set", fields=[{"key": "z", "value": "solo"}]),
        ],
        "edges": [],  # solo is not connected
    }
    wf = client.post("/api/workflows", json=body).json()
    # graph validation requires connectivity? edges empty but both nodes exist — validate_graph may allow
    # If save rejects empty edges from trigger, wire nothing from t to solo intentionally via only solo edges none
    run = client.post(f"/api/workflows/{wf['id']}/run", json={"until_node": "solo"}).json()
    result = finished(client, run["id"])
    assert result["run"]["status"] == "done", result["logs"]
    assert result["nodes"]["solo"]["output"] == {"z": "solo"}
    assert any("alone" in (line.get("line") or "").lower() for line in result["logs"])
