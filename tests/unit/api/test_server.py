"""Ops console API (PRD 9.13, Phase 8A): REST, stream deltas, operator actions, fixtures."""

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from uavsim.api import schemas as sch
from uavsim.api import server
from uavsim.api.fixtures import FIXTURES, fixture
from uavsim.api.server import create_app, openapi_schema
from uavsim.api.sim_control import (
    MAX_CHECKPOINTS,
    REPLAY_SPEED,
    AlertBook,
    SimSession,
    met,
    reserve_text,
)
from uavsim.api.stream import Differ, build_state
from uavsim.core.config import load_config
from uavsim.core.types import Event, EventType
from uavsim.sim.runner import run, with_overrides

REPO_ROOT = Path(__file__).resolve().parents[3]


def _cfg(**kw):
    return with_overrides(
        load_config(REPO_ROOT / "configs/default.yaml", REPO_ROOT), "greedy_nearest", **kw
    )


@pytest.fixture(scope="module")
def live():
    s = SimSession(_cfg())
    s.advance_to(60.0)
    return s


@pytest.fixture
def client(live, tmp_path):
    app = create_app(live, runs_dir=tmp_path, start_thread=False)
    with TestClient(app) as c:
        yield c


def test_state_and_world_are_schema_valid(client, live):
    st = sch.State.model_validate(client.get("/state").json())
    assert st.mode == "live" and st.clock.t == pytest.approx(live.t)
    assert {u.id for u in st.uavs} == set(live.engine.agents)
    assert st.stations and all(u.reserve_wh > 0 for u in st.uavs if u.alive)
    w = sch.WorldStatic.model_validate(client.get("/world").json())
    assert w.buildings


def test_plan_lists_every_planned_uav(client, live):
    p = sch.Plan.model_validate(client.get("/plan").json())
    assert {u.uav_id for u in p.uavs} == {a.id for a in live.engine._order if a.plan}


def test_add_task_on_the_map_is_released_and_planned(client, live):
    r = client.post("/tasks", json={"type": "SAR", "priority": 5, "pos": [5200, 5100]})
    assert r.status_code == 201
    tid = r.json()["id"]
    t0 = live.t
    live.advance_to(live.t + 2)
    task = next(t for t in build_state(live).tasks if t.id == tid)
    assert task.priority == 5 and task.polygon
    # Urgent: the next tick runs a LOCAL_INSERT cycle (the fleet responds at once).
    assert any(k == "LOCAL_INSERT" for t, k in live.engine.replanner.decisions if t >= t0)


def test_add_task_outside_the_map_is_rejected(client):
    r = client.post("/tasks", json={"type": "SAR", "priority": 3, "pos": [-5, 10]})
    assert r.status_code == 409


def test_priority_change_and_undoable_cancel(client, live):
    tid = next(t.id for t in build_state(live).tasks if t.status in ("PENDING", "ASSIGNED"))
    assert client.patch(f"/tasks/{tid}", json={"priority": 2}).status_code == 200
    live.advance_to(live.t + 1)
    assert live.engine.world.tasks[tid].priority == 2
    r = client.patch(f"/tasks/{tid}", json={"cancel": True}).json()
    assert r["undo_until_wall_s"] > time.time()
    assert next(t for t in build_state(live).tasks if t.id == tid).cancel_pending
    assert client.post(f"/actions/{r['id']}/undo").status_code == 200
    live._pending.clear()
    live.advance_to(live.t + 1)
    assert not live.engine.ledger.records[tid].cancelled


def test_ground_keeps_the_uav_out_of_planning_until_released(client, live):
    uid = next(a.id for a in live.engine._order if a.alive and a.plan is not None and a.airborne)
    r = client.post(f"/uavs/{uid}/ground")
    assert r.status_code == 200
    live.advance_to(live.t + 20)
    a = live.engine.agents[uid]
    assert uid in live.engine.grounded
    assert a.plan is None or a.rtb
    assert not any(a.current_task_id() for _ in [0])
    assert client.post(f"/uavs/{uid}/ground").status_code == 409  # already grounded
    client.post(f"/actions/{r.json()['id']}/undo")
    assert uid not in live.engine.grounded


def test_alerts_persist_until_acknowledged(client, live):
    live.alerts.raise_("station_offline", "S1", live.t)
    a = next(x for x in client.get("/state").json()["alerts"] if x["subject"] == "S1")
    assert not a["acked"]
    live.alerts.clear_condition("station_offline", "S1")  # condition ends: alert stays
    assert any(x["id"] == a["id"] for x in client.get("/state").json()["alerts"])
    assert client.post(f"/alerts/{a['id']}/ack").json()["acked"]
    assert client.post("/alerts/NOPE/ack").status_code == 404


def test_acknowledged_critical_task_only_alerts_again_after_condition_clears():
    s = SimSession(_cfg())
    s.engine.grounded.update(s.engine.agents)
    task = s.engine.world.tasks["SAR-01"]

    def alerts():
        return [a for a in s.alerts.listing() if a.subject == task.id]

    s.advance_to(s.cfg.replanning.batch_interval_s - 1)
    assert not alerts()
    s.step()
    (first,) = alerts()
    assert first.kind == "critical_unassigned"
    s.ack(first.id)
    s.step()
    assert alerts() == [first] and first.acked
    task.priority = 4
    s.step()
    task.priority = 5
    s.step()
    second, previous = alerts()
    assert previous == first and not second.acked


def test_recurring_condition_keeps_one_unacknowledged_alert():
    book = AlertBook()
    book.raise_("station_offline", "S1", 1)
    book.clear_condition("station_offline", "S1")
    book.raise_("station_offline", "S1", 2)
    (first,) = book.listing()
    book.ack(first.id)
    book.raise_("station_offline", "S1", 3)
    assert book.listing() == [first]
    book.clear_condition("station_offline", "S1")
    book.raise_("station_offline", "S1", 4)
    assert [a.t for a in book.listing()] == [4, 1]


def test_new_replan_failure_after_acknowledgement():
    book = AlertBook()
    book.raise_("replan_failure", "SCOUT-01", 1)
    book.raise_("replan_failure", "SCOUT-01", 2)
    (first,) = book.listing()
    book.ack(first.id)
    book.raise_("replan_failure", "SCOUT-01", 3)
    assert [a.t for a in book.listing()] == [3, 1]


def test_operator_actions_and_seek_are_refused_in_replay(tmp_path):
    s = SimSession(_cfg(), mode="replay")
    app = create_app(s, runs_dir=tmp_path, start_thread=False)
    with TestClient(app) as c:
        assert (
            c.post("/tasks", json={"type": "SAR", "priority": 5, "pos": [1, 1]}).status_code == 409
        )
        assert c.post("/uavs/SCOUT-01/ground").status_code == 409
        assert (
            c.post(
                "/sim/control", json={"action": "algorithm", "algorithm": "greedy_nearest"}
            ).status_code
            == 409
        )


def test_live_seek_is_refused(client):
    assert client.post("/sim/control", json={"action": "seek", "t": 10}).status_code == 409


def test_play_pause_speed(client, live):
    assert client.post("/sim/control", json={"action": "play"}).json()["playing"]
    assert client.post("/sim/control", json={"action": "speed", "speed": 8}).json()["speed"] == 8
    assert not client.post("/sim/control", json={"action": "pause"}).json()["playing"]
    assert client.post("/sim/control", json={"action": "speed", "speed": 0}).status_code == 422


def test_replay_seek_backwards_matches_forward_run():
    """Replay re-simulates deterministically; a backward seek restores a checkpoint."""
    s = SimSession(_cfg(), mode="replay", checkpoint_every_s=30.0)
    s.advance_to(90.0)
    pos_fwd = {a.id: a.uav.pos for a in s.engine._order}
    s.seek(40.0)
    assert s.t == pytest.approx(40.0)
    s.seek(90.0)
    assert {a.id: a.uav.pos for a in s.engine._order} == pos_fwd


def test_replay_jump_includes_the_failure_at_the_selected_time():
    session = SimSession(_cfg(), mode="replay")
    uid = "SCOUT-03"
    session.engine.events.push(Event(1.0, EventType.UAV_FAILURE, {"uav": uid, "cause": "test"}))
    with TestClient(create_app(session, start_thread=False)) as c:
        assert c.post("/sim/control", json={"action": "seek", "t": 1}).json()["t"] == 1
        assert session.engine.agents[uid].alive
        result = c.post("/sim/control", json={"action": "jump", "t": 1})
        assert result.status_code == 200
        assert result.json()["t"] == 1 + session.engine.dt
        assert not session.engine.agents[uid].alive
        assert any(
            a.kind == "uav_failure" and a.subject == uid for a in build_state(session).alerts
        )


def test_replay_checkpoints_stay_bounded():
    s = SimSession(_cfg(), mode="replay", checkpoint_every_s=10.0)
    s.advance_to(200.0)
    assert 0 < len(s._checkpoints) <= MAX_CHECKPOINTS
    s.seek(15.0)  # backwards from a thinned set still lands exactly
    assert s.t == pytest.approx(15.0)


def test_runs_listing_and_load(tmp_path):
    res = run(_cfg(duration_s=30.0), out_dir=tmp_path)
    s = SimSession(_cfg())
    app = create_app(s, runs_dir=tmp_path, start_thread=False)
    with TestClient(app) as c:
        runs = c.get("/runs").json()
        assert [r["id"] for r in runs] == [res.run_dir.name]
        detail = c.get(f"/runs/{res.run_dir.name}").json()
        assert detail["seed"] == s.cfg.sim.seed
        assert c.get("/runs/nope").status_code == 404
        r = c.post("/sim/control", json={"action": "load", "run_id": res.run_dir.name})
        assert r.status_code == 200
        st = c.get("/state").json()
        assert st["mode"] == "replay" and st["run_id"] == res.run_dir.name
        assert st["clock"]["speed"] == REPLAY_SPEED  # plays as an animation, not at 1x


def test_stream_sends_full_state_then_deltas(client, live):
    with client.websocket_connect("/stream?rate=20") as ws:
        first = sch.Delta.model_validate_json(ws.receive_text())
        assert first.kind == "full" and first.state is not None
        live.advance_to(live.t + 5)
        second = sch.Delta.model_validate_json(ws.receive_text())
        assert second.kind == "delta" and second.seq == 2
        third = sch.Delta.model_validate_json(ws.receive_text())
        assert third.kind == "delta"


@pytest.mark.parametrize(("work", "delay"), [(0.04, 0.16), (0.25, 0.0)])
def test_stream_period_includes_frame_processing(client, monkeypatch, work, delay):
    times = iter([0.0, work])
    monkeypatch.setattr(server, "monotonic", lambda: next(times))
    waits = []

    async def stop_after_frame(seconds):
        waits.append(seconds)
        raise server.WebSocketDisconnect()

    monkeypatch.setattr(server, "sleep", stop_after_frame)
    with client.websocket_connect("/stream?fixture=nominal") as ws:
        ws.receive_text()
    assert waits == pytest.approx([delay])


def test_differ_sends_only_changed_entities():
    d = Differ()
    a = fixture("nominal")
    assert d.next(a).kind == "full"
    uavs = list(a.uavs)
    uavs[0] = uavs[0].model_copy(update={"soc_wh": 1.0})
    b = a.model_copy(update={"uavs": uavs, "tasks": a.tasks[1:]})
    m = d.next(b)
    assert [u["id"] for u in m.upserts["uavs"]] == [uavs[0].id]
    assert m.removes["tasks"] == [a.tasks[0].id]
    assert "uavs" not in m.removes
    assert m.order == {}  # removing and editing keep the order the client already has


def test_differ_sends_the_order_only_when_the_client_cannot_infer_it():
    d = Differ()
    a = fixture("nominal")
    d.next(a)
    appended = a.tasks[-1].model_copy(update={"id": "ZZZ-NEW"})
    assert d.next(a.model_copy(update={"tasks": [*a.tasks, appended]})).order == {}
    first = a.tasks[0].model_copy(update={"id": "AAA-NEW"})
    tasks = [first, *a.tasks, appended]
    m = d.next(a.model_copy(update={"tasks": tasks}))
    assert m.order == {"tasks": [t.id for t in tasks]}


@pytest.mark.parametrize("name", sorted(FIXTURES))
def test_every_fixture_is_served(client, name):
    st = sch.State.model_validate(client.get("/state", params={"fixture": name}).json())
    assert st.mode == "fixture"
    with client.websocket_connect(f"/stream?fixture={name}") as ws:
        assert sch.Delta.model_validate_json(ws.receive_text()).kind == "full"


def test_fixture_sizes(client):
    assert len(fixture("stress_40").uavs) == 40 and len(fixture("stress_40").tasks) == 200
    assert fixture("empty").uavs == []
    assert fixture("disconnected").clock.status == "disconnected"
    assert client.get("/state", params={"fixture": "nope"}).status_code == 404


def test_openapi_has_every_endpoint_and_stream_types(client):
    doc = openapi_schema(client.app)
    paths = set(doc["paths"])
    for p in (
        "/state",
        "/plan",
        "/runs",
        "/runs/{run_id}",
        "/tasks",
        "/tasks/{task_id}",
        "/uavs/{uav_id}/ground",
        "/alerts/{alert_id}/ack",
        "/sim/control",
    ):
        assert p in paths
    assert {"Delta", "State", "WorldStatic"} <= set(doc["components"]["schemas"])


def test_replans_record_charge_stop_changes():
    """Operator task 3: which UAV's charge stop a replan moved, not only task owners."""
    s = SimSession(_cfg())
    s.advance_to(300.0)
    changes = [c for r in s.replans for c in r.charge_changes]
    assert changes, "the default scenario books a charge stop by T+5 min"
    assert all(c.before != c.after and c.uav_id in s.engine.agents for c in changes)


def test_reserve_risk_is_raised_before_the_reserve_is_breached():
    s = SimSession(_cfg())
    s.advance_to(5.0)
    a = next(x for x in s.engine._order if x.alive)
    reserve = s.reserve_wh(a.id)
    a.battery.soc_wh = reserve + 0.05 * a.uav.spec.battery_wh  # inside the 10 % margin
    s.step()
    alert = next(x for x in s.alerts.listing() if x.kind == "reserve_risk" and x.subject == a.id)
    assert "Wh over reserve" in alert.message or "under the" in alert.message
    assert a.id not in alert.message and "!" not in alert.message  # body never repeats the title


def test_reserve_text_and_met():
    assert met(2100.0) == "T+00:35:00"
    assert reserve_text(50, 44, 46, "B1") == ("Margin 6 Wh over reserve", "Return planned to B1.")
    assert reserve_text(60, 44, 30, None)[0] == "Plan ends at 30 Wh, under the 44 Wh reserve"
    assert reserve_text(40, 44, None, None) == (
        "4 Wh below reserve",
        "No charge stop planned. Ground it.",
    )


@pytest.mark.parametrize("name", ["nominal", "stress_40", "stations_busy"])
def test_fixture_alerts_match_their_data(name):
    st = fixture(name)
    open_crit = {k.id for k in st.tasks if k.priority >= 5 and k.status == "PENDING"}
    assert {a.subject for a in st.alerts if a.kind == "critical_unassigned"} == open_crit
    below = {u.id for u in st.uavs if u.alive and u.soc_wh < u.reserve_wh}
    assert below <= {a.subject for a in st.alerts if a.kind == "reserve_risk"}
