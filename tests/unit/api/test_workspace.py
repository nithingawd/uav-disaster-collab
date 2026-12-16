import json
from time import monotonic, sleep

import yaml
from fastapi.testclient import TestClient

from uavsim.api.server import create_app
from uavsim.api.sim_control import SimSession
from uavsim.core.config import load_config


def test_workspace_switch_archive_replay_and_compare(tmp_path):
    initial = SimSession(load_config("configs/default.yaml"), research=True)
    initial.active = False
    app = create_app(initial, tmp_path, start_thread=False)
    with TestClient(app) as client:
        assert client.get("/runs").json() == []
        preview = client.get("/workspace/templates/blank")
        assert preview.status_code == 200, preview.text
        draft = preview.json()["draft"]
        draft.update(name="Examiner workload", seed=73, duration_s=12, fleet={"SCOUT": 1})
        generated = client.post("/workspace/generate", json={"draft": draft, "count": 1})
        assert generated.status_code == 200, generated.text
        draft = generated.json()["draft"]
        bad = {**draft, "fleet": {"UNKNOWN": 1}}
        assert client.post("/workspace/scenarios", json=bad).status_code == 409

        saved = client.post("/workspace/scenarios", json=draft)
        assert saved.status_code == 201, saved.text
        revision = saved.json()
        assert client.get(f"/workspace/scenarios/{revision}").json()["draft"] == draft
        launched = client.post("/workspace/launch", json={"revision": revision})
        assert launched.status_code == 200, launched.text
        live = launched.json()["session_id"]
        assert live != initial.session_id
        rejected = client.post("/workspace/replay/nonexistent", json={"replace": "discard"})
        assert rejected.status_code == 404
        assert client.get("/state").json()["session_id"] == live
        assert client.get("/state").json()["clock"]["playing"]
        assert (
            client.post(
                "/tasks",
                headers={"X-UAV-Session": initial.session_id},
                json={"type": "ASSESS", "priority": 5, "pos": [1300, 1400]},
            ).status_code
            == 409
        )
        injected = client.post(
            "/tasks", json={"type": "ASSESS", "priority": 5, "pos": [1300, 1400]}
        )
        assert injected.status_code == 201, injected.text
        app.state.hub.get().advance_to(2)
        stopped = client.post("/workspace/stop")
        assert stopped.status_code == 200, stopped.text
        run_id = stopped.json()["run_id"]
        assert client.get("/runs").json()[0]["id"] == run_id
        archived = client.get(f"/runs/{run_id}").json()
        assert archived["partial"] and archived["recorded_inputs"]
        assert archived["revision"] == revision
        assert archived["counts"]["tasks_released"] == 2
        assert archived["timing"]["wall_s"] > 0
        assert (tmp_path / run_id / "inputs.json").is_file()
        replay = client.post(f"/workspace/replay/{run_id}", json={"current": live})
        assert replay.status_code == 200, replay.text
        assert replay.json()["session_id"] != live
        client.post("/sim/control", json={"action": "seek", "t": 2})
        assert injected.json()["id"] in {t["id"] for t in client.get("/state").json()["tasks"]}

        start = client.post(
            "/workspace/comparisons",
            json={
                "revision": revision,
                "algorithms": [
                    "greedy_nearest",
                    "energy_aware_insertion",
                    "hungarian_rolling",
                    "sequential_auction",
                ],
                "intervention_run": run_id,
            },
        )
        assert start.status_code == 202, start.text
        key = start.json()["id"]
        cancel = client.post(f"/workspace/comparisons/{key}/cancel/sequential_auction")
        assert cancel.json()["rows"][-1]["status"] == "cancelled"
        retry = client.post(f"/workspace/comparisons/{key}/retry/sequential_auction")
        assert retry.json()["rows"][-1]["status"] == "queued"
        deadline = monotonic() + 60
        while True:
            batch = client.get(f"/workspace/comparisons/{key}").json()
            if all(row["status"] not in {"queued", "running"} for row in batch["rows"]):
                break
            assert monotonic() < deadline, batch
            sleep(0.1)
        inputs = []
        for row in batch["rows"]:
            assert row["status"] == "completed", row
            folder = tmp_path / row["run_id"]
            inputs.append(yaml.safe_load((folder / "scenario.yaml").read_text()))
            timing = json.loads((folder / "summary.json").read_text())["timing"]
            assert timing["wall_s"] >= timing["initial_plan_s"] > 0
            assert json.loads((folder / "inputs.json").read_text()) == json.loads(
                (tmp_path / run_id / "inputs.json").read_text()
            )
        assert len(inputs) == 4 and all(workload == inputs[0] for workload in inputs)
        assert client.get("/state").json()["run_id"] == run_id


def test_operator_cannot_enable_research_with_a_draft(tmp_path):
    initial = SimSession(load_config("configs/default.yaml"))
    with TestClient(create_app(initial, tmp_path, start_thread=False)) as client:
        draft = client.get("/workspace/templates/blank").json()["draft"]
        draft["algorithm"] = "greedy_nearest"
        assert client.post("/workspace/scenarios", json=draft).status_code == 409
        assert (
            client.post(
                "/workspace/comparisons",
                json={
                    "revision": "made-up",
                    "algorithms": ["greedy_nearest", "energy_aware_insertion"],
                },
            ).status_code
            == 409
        )
