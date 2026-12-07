import json
import pytest
from app.engine.sandbox import Sandbox, SandboxError


def test_zone_crud_and_clamp():
    sb = Sandbox()
    zid = sb.add_zone(2, 3, 10, 6, "Office")
    z = sb.floorplan["zones"][0]
    assert z["id"] == zid and z["name"] == "Office" and (z["w"], z["h"]) == (10, 6)
    sb.update_zone(zid, name="Line 1", w=20, color="#3AD1D1")
    assert z["name"] == "Line 1" and z["w"] == 20 and z["color"] == "#3ad1d1" and z["x"] == 2
    sb.update_zone(zid, x=55, w=20)                      # clamped to the 60 m plan
    assert z["x"] + z["w"] <= 60
    sb.update_zone(zid, name="  ")                      # empty name keeps the old one
    assert z["name"] == "Line 1"
    sb.del_zone(zid)
    assert sb.floorplan["zones"] == []


def test_zone_validation_and_default_name():
    sb = Sandbox()
    assert sb.floorplan.get("zones", []) == []
    for bad in [(1, 1, 0.5, 5), (70, 1, 5, 5), ("a", 1, 5, 5)]:
        with pytest.raises(SandboxError):
            sb.add_zone(*bad)
    with pytest.raises(SandboxError):
        sb.add_zone(1, 1, 5, 5, "x", "red")
    with pytest.raises(SandboxError):
        sb.del_zone("z99")
    a = sb.add_zone(1, 1, 5, 5); b = sb.add_zone(8, 1, 5, 5)
    assert [z["name"] for z in sb.floorplan["zones"]] == ["Zone 1", "Zone 2"] and a != b


def test_zones_do_not_touch_devices_and_roundtrip():
    sb = Sandbox()
    sb.add_device({"kind": "host", "name": "PC1", "x": 5, "y": 5})
    sb.add_zone(0, 0, 20, 20, "Office", "#35a7ff")
    sb.move("PC1", 40, 30) if hasattr(sb, "move") else None
    assert sb.floorplan["zones"][0]["x"] == 0                 # zones stay put
    spec = json.loads(json.dumps(sb.export_spec()))
    sb2 = Sandbox.from_spec(spec)
    assert sb2.floorplan["zones"] == sb.floorplan["zones"]
    assert sb2.refresh()["floorplan"]["zones"][0]["name"] == "Office"
    spec["floorplan"]["zones"].append({"id": "q", "name": "bad", "x": 1, "y": 1, "w": 0, "h": 0})
    sb3 = Sandbox.from_spec(spec)
    assert len(sb3.floorplan["zones"]) == 1 and any("zone" in p for p in sb3.problems)


def test_zone_api():
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app); h = {"x-workspace": "ztest"}
    c.post("/api/sandbox/load", json={"name": "t", "devices": [], "cables": []}, headers=h)
    r = c.post("/api/sandbox/zone", json={"x": 1, "y": 1, "w": 8, "h": 4, "name": "Line"}, headers=h).json()
    zid = r["report"]["floorplan"]["zones"][0]["id"]
    r = c.post("/api/sandbox/zone/update", json={"id": zid, "name": "Line A"}, headers=h).json()
    assert r["report"]["floorplan"]["zones"][0]["name"] == "Line A"
    assert c.post("/api/sandbox/zone", json={"x": 1, "y": 1, "w": 0, "h": 1}, headers=h).status_code == 400
    r = c.post("/api/sandbox/zone/delete", json={"id": zid}, headers=h).json()
    assert r["report"]["floorplan"]["zones"] == []
