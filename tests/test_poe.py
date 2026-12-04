from app.engine.sandbox import Sandbox


def dev(sb, name):
    return next(d for d in sb.refresh()["devices"] if d["name"] == name)


def spec(budget=120, ports=8, cams=3, cam_kw=None, switch_kind="poeswitch"):
    devices = [{"kind": switch_kind, "name": "SW", "x": 10, "y": 10, "ports": ports}]
    if switch_kind == "poeswitch":
        devices[0]["poe_budget_w"] = budget
    cables = []
    for i in range(cams):
        devices.append({"kind": "ipcam", "name": f"C{i+1}", "x": 12 + i, "y": 12, **(cam_kw or {})})
        cables.append({"a": "SW", "a_if": f"FastEthernet0/{i}", "b": f"C{i+1}", "b_if": "eth0", "type": "cat6"})
    return {"devices": devices, "cables": cables}


def test_poe_powers_cameras_and_reports_budget():
    sb = Sandbox.from_spec(spec(budget=120, cams=3))
    sw = dev(sb, "SW")["poe"]
    assert sw["allocated_w"] == 38.85 and sw["free_w"] == 81.15 and sw["draw_w"] == 19.5
    c = dev(sb, "C1")["power"]
    assert c["state"] == "on" and c["source"] == "SW FastEthernet0/0" and c["draw_w"] == 6.5


def test_budget_exceeded_last_device_stays_off():
    sb = Sandbox.from_spec(spec(budget=30, cams=3))  # 12.95 each: two fit, third does not
    assert [dev(sb, f"C{i}")["power"]["state"] for i in (1, 2, 3)] == ["on", "on", "off"]
    assert dev(sb, "C3")["power"]["reason"] == "budget"
    assert dev(sb, "SW")["poe"]["allocated_w"] == 25.9


def test_plain_switch_gives_no_power():
    sb = Sandbox.from_spec(spec(switch_kind="switch", cams=1))
    p = dev(sb, "C1")["power"]
    assert p["state"] == "off" and p["reason"] == "no_poe"
    assert "poe" not in dev(sb, "SW")


def test_unpowered_device_has_no_link_and_cannot_ping():
    s = spec(budget=0, cams=1)
    s["devices"].append({"kind": "host", "name": "PC", "ip": "10.0.0.1"})
    s["devices"][1]["ip"] = "10.0.0.2"
    s["cables"].append({"a": "SW", "a_if": "FastEthernet0/1", "b": "PC", "b_if": "eth0"})
    sb = Sandbox.from_spec(s)
    rep = sb.refresh()
    assert rep["cables"][0]["power_off"] == "C1"
    assert sb.net.devices["C1"].primary.is_up is False
    s["devices"][0]["poe_budget_w"] = 60
    sb2 = Sandbox.from_spec(s)
    sb2.refresh()
    assert sb2.net.devices["C1"].primary.is_up is True


def test_port_limit_standard():
    s = spec(budget=200, cams=1, cam_kw={"poe_standard": "bt"})  # 60 W device on a 30 W port
    sb = Sandbox.from_spec(s)
    assert dev(sb, "C1")["power"]["reason"] == "port_limit"
    s["devices"][0]["poe_port_max_w"] = 60
    assert dev(Sandbox.from_spec(s), "C1")["power"]["state"] == "on"


def test_ap_on_poe_dies_without_power_and_clients_lose_wifi():
    devs = [{"kind": "poeswitch", "name": "SW", "poe_budget_w": 10, "x": 5, "y": 5},
            {"kind": "ap", "name": "AP1", "power": "poe", "x": 6, "y": 6},
            {"kind": "wifi-client", "name": "L1", "x": 8, "y": 6}]
    cab = [{"a": "SW", "a_if": "FastEthernet0/0", "b": "AP1", "b_if": "GigabitEthernet0/0", "type": "cat6"}]
    sb = Sandbox.from_spec({"devices": devs, "cables": cab})
    rep = sb.refresh()
    assert dev(sb, "AP1")["power"]["reason"] == "budget"
    assert rep["wifi"][0]["ok"] is False
    devs[0]["poe_budget_w"] = 60
    sb = Sandbox.from_spec({"devices": devs, "cables": cab})
    assert sb.refresh()["wifi"][0]["ok"] is True


def test_ap_default_is_adapter_not_poe():
    sb = Sandbox.from_spec({"devices": [{"kind": "ap", "name": "AP1", "x": 1, "y": 1}]})
    assert "power" not in dev(sb, "AP1")
    assert sb.net.devices["AP1"].powered is True


def test_phone_kind_and_unconnected_poe_device():
    sb = Sandbox.from_spec({"devices": [{"kind": "ipphone", "name": "P1", "x": 1, "y": 1}]})
    d = dev(sb, "P1")
    assert d["kind"] == "ipphone" and d["power"]["reason"] == "no_cable"


def test_api_power_toggle_and_budget():
    from fastapi.testclient import TestClient
    from app.main import app
    import json, pathlib
    c = TestClient(app)
    h = {"X-Workspace": "poe-test"}
    spec_ = json.loads((pathlib.Path(__file__).resolve().parent.parent / "examples/sandbox/poe_office.json").read_text())
    r = c.post("/api/sandbox/load", json=spec_, headers=h).json()
    ap = next(d for d in r["report"]["devices"] if d["name"] == "AP1")
    assert ap["power"]["state"] == "off"
    r = c.post("/api/sandbox/poe_budget", json={"device": "PSW1", "budget_w": 120}, headers=h).json()
    assert next(d for d in r["report"]["devices"] if d["name"] == "AP1")["power"]["state"] == "on"
    assert r["report"]["wifi"][0]["ok"] is True
    r = c.post("/api/sandbox/power", json={"device": "CAM1", "mode": "adapter"}, headers=h).json()
    cam = next(d for d in r["report"]["devices"] if d["name"] == "CAM1")
    assert "power" not in cam and next(d for d in r["report"]["devices"] if d["name"] == "PSW1")["poe"]["allocated_w"] == 62.39
    bad = c.post("/api/sandbox/poe_budget", json={"device": "CAM1", "budget_w": 10}, headers=h)
    assert bad.status_code == 400 and bad.json()["code"] == "poe_source_kind"
