import json, pathlib
from fastapi.testclient import TestClient
from app.main import app
from app.engine import sandbox

EX = pathlib.Path(__file__).parent.parent / "examples" / "sandbox"
c = TestClient(app)


def spec(n):
    return json.loads((EX / n).read_text())


def test_cable_limit_and_fiber():
    net, pos, rep = sandbox.build(spec("office.json"))
    by = {x["a"]: x for x in rep["cables"]}
    assert by["FAR-PC"]["ok"] is False and "exceeds" in by["FAR-PC"]["reason"]
    assert by["R1"]["medium"] == "fiber" and by["R1"]["ok"]


def test_fiber_survives_distance_copper_does_not():
    s = spec("office.json")
    s["devices"][1]["x"] = 300  # R1 300 m away: copper dead, multimode fiber fine
    _, _, rep = sandbox.build(s)
    assert rep["cables"][0]["ok"]
    s["devices"][1]["x"] = 5
    s["devices"][3]["x"] = 300  # PC2 300 m away on Cat6: dead
    _, _, rep = sandbox.build(s)
    assert not [x for x in rep["cables"] if x["a"] == "PC2"][0]["ok"]


def test_wall_weakens_wifi():
    _, _, rep = sandbox.build(spec("office.json"))
    w = {x["client"]: x for x in rep["wifi"]}
    assert w["LAPTOP-BEHIND-WALL"]["rssi"] < w["LAPTOP-LOBBY"]["rssi"] - 12


def test_api_rogue_dhcp_scenario():
    r = c.post("/api/sandbox/load", json=spec("rogue_dhcp.json"), headers={"x-workspace": "t1"})
    assert r.status_code == 200
    gws = set()
    for _ in range(1):
        out = c.post("/api/dhcp", json={"host": "PC1"}, headers={"x-workspace": "t1"}).json()
        assert out["lease"]
        gws.add(out["lease"]["gateway"])
    assert gws <= {"10.0.0.254", "10.0.0.66"}


def test_assistant_optional(monkeypatch):
    monkeypatch.delenv("SANDBOX_ASSISTANT", raising=False)
    assert c.post("/api/assistant", json={"question": "hi"}, headers={"x-workspace": "t2"}).status_code == 501


H = {"x-workspace": "t3"}


def _blank():
    r = c.post("/api/sandbox/load", json=spec("blank.json"), headers=H)
    assert r.status_code == 200
    for k, x, y in (("host", 5, 5), ("host", 50, 5), ("switch", 25, 20)):
        assert c.post("/api/sandbox/device", json={"kind": k, "x": x, "y": y}, headers=H).status_code == 200


def test_port_menu_and_media_rules():
    _blank()
    ports = c.get("/api/sandbox/ports/SW1", headers=H).json()
    assert sum(p["medium"] == "fiber" for p in ports) == 2
    assert [p["medium"] for p in c.get("/api/sandbox/ports/PC1", headers=H).json()] == ["copper"]
    # fibre cable into a PC copper port is rejected
    r = c.post("/api/sandbox/cable", json={"a": "PC1", "a_if": "eth0", "b": "SW1", "b_if": "FastEthernet0/7", "type": "fiber_mm"}, headers=H)
    assert r.status_code == 400 and "copper" in r.json()["detail"]
    # copper into fibre port rejected
    r = c.post("/api/sandbox/cable", json={"a": "PC1", "a_if": "eth0", "b": "SW1", "b_if": "FastEthernet0/7", "type": "cat6"}, headers=H)
    assert r.status_code == 400
    ok = c.post("/api/sandbox/cable", json={"a": "PC1", "a_if": "eth0", "b": "SW1", "b_if": "FastEthernet0/0", "type": "cat6"}, headers=H)
    assert ok.status_code == 200
    again = c.post("/api/sandbox/cable", json={"a": "PC1", "a_if": "eth0", "b": "SW1", "b_if": "FastEthernet0/1", "type": "cat6"}, headers=H)
    assert again.status_code == 400 and "already in use" in again.json()["detail"]
    assert any(p["name"] == "FastEthernet0/0" and p["occupied"] for p in c.get("/api/sandbox/ports/SW1", headers=H).json())


def test_routed_cable_length_follows_bends():
    _blank()
    base = {"a": "PC1", "a_if": "eth0", "b": "SW1", "b_if": "FastEthernet0/0", "type": "cat6"}
    straight = c.post("/api/sandbox/cable", json=base, headers=H).json()["report"]["cables"][0]["length_m"]
    c.post("/api/sandbox/cable/delete", json={"device": "PC1", "interface": "eth0"}, headers=H)
    bent = c.post("/api/sandbox/cable", json={**base, "route": [{"x": 5, "y": 34}, {"x": 60, "y": 34}]}, headers=H).json()["report"]["cables"][0]
    assert bent["length_m"] > 100 and not bent["ok"] and straight < 40  # the detour breaks the 100 m limit
    # moving a device updates the routed length
    moved = c.post("/api/sandbox/move", json={"name": "SW1", "x": 5, "y": 6}, headers=H).json()["report"]["cables"][0]
    assert moved["length_m"] > bent["length_m"] - 40
