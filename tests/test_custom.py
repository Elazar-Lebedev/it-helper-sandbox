import json

import pytest

from app.engine.sandbox import Sandbox, SandboxError


def rep(sb):
    return {d["name"]: d for d in sb.refresh()["devices"]}


SENSOR = {"label": "Vibration sensor", "icon": "sensor", "role": "endpoint",
          "ports": {"rj45": {"count": 1, "speed": "100M"}}, "poe": {"powered": {"class_w": 6.49, "draw_w": 2.0}}}
CORE = {"label": "My 24p core", "icon": "switch", "role": "switch",
        "ports": {"rj45": {"count": 6, "speed": "1G"}, "fiber": {"count": 2, "speed": "10G"}},
        "poe": {"source": {"budget_w": 40}}, "bluetooth": True}


def test_custom_poe_endpoint_gets_power_from_custom_poe_switch():
    sb = Sandbox.from_spec({"devices": [
        {"kind": "custom", "name": "CSW", "custom": CORE, "x": 5, "y": 5},
        {"kind": "custom", "name": "S1", "custom": SENSOR, "x": 8, "y": 8}],
        "cables": [{"a": "CSW", "a_if": "FastEthernet0/0", "b": "S1", "b_if": "eth0"}]})
    assert sb.problems == []
    r = rep(sb)
    assert r["S1"]["kind"] == "custom" and r["S1"]["custom"]["icon"] == "sensor"
    assert r["S1"]["power"]["state"] == "on" and r["S1"]["power"]["class_w"] == 6.49
    assert r["CSW"]["poe"]["budget_w"] == 40.0
    ports = {p["name"]: p for p in sb.ports("CSW")}
    assert len(ports) == 8
    assert [p["medium"] for p in ports.values()].count("fiber") == 2
    assert [p["speed"] for p in ports.values()].count("10G") == 2 and ports["FastEthernet0/0"]["speed"] == "1G"


def test_custom_endpoint_needs_power_not_plain_switch():
    sb = Sandbox.from_spec({"devices": [
        {"kind": "switch", "name": "SW", "x": 1, "y": 1},
        {"kind": "custom", "name": "S1", "custom": SENSOR, "x": 2, "y": 2}],
        "cables": [{"a": "SW", "a_if": "FastEthernet0/0", "b": "S1", "b_if": "eth0"}]})
    assert rep(sb)["S1"]["power"]["reason"] == "no_poe"


def test_custom_fibre_endpoint_has_a_fibre_port():
    sb = Sandbox.from_spec({"devices": [{"kind": "custom", "name": "F1", "x": 1, "y": 1, "custom": {
        "label": "Fibre box", "icon": "server", "ports": {"fiber": {"count": 1, "speed": "10G"}}}}]})
    assert sb.ports("F1")[0]["medium"] == "fiber"


def test_custom_wifi_client_and_ap_work_with_the_radio_model():
    sb = Sandbox.from_spec({"devices": [
        {"kind": "custom", "name": "AP9", "x": 5, "y": 5, "custom": {"label": "Ceiling AP", "icon": "ap", "wifi": "ap",
                                                                      "poe": {"powered": {"class_w": 15.4, "draw_w": 9}}}},
        {"kind": "custom", "name": "TAB", "x": 8, "y": 5, "custom": {"label": "Tablet", "icon": "tablet", "wifi": "client"},
         "profiles": {"office": ""}}]})
    r = sb.refresh()
    assert r["wifi"][0]["ok"] is False  # AP is on PoE and not cabled: no power, no radio
    assert next(d for d in r["devices"] if d["name"] == "AP9")["power"]["reason"] == "no_cable"


@pytest.mark.parametrize("bad,code", [
    ({"label": "", "icon": "pc"}, "custom_name"),
    ({"label": "x", "icon": "nope"}, "custom_icon"),
    ({"label": "x", "icon": "pc", "role": "wizard"}, "custom_role"),
    ({"label": "x", "icon": "pc", "ports": {"rj45": {"count": 0}}}, "custom_no_ports"),
    ({"label": "x", "icon": "pc", "role": "switch", "ports": {"rj45": {"count": 1}}}, "custom_few_ports"),
    ({"label": "x", "icon": "pc", "ports": {"rj45": {"count": 1, "speed": "7G"}}}, "custom_speed"),
    ({"label": "x", "icon": "pc", "ports": {"rj45": {"count": 99}}}, "custom_ports"),
    ({"label": "x", "icon": "pc", "wifi": "client", "ports": {"rj45": {"count": 1}}}, "custom_wifi_wired"),
    ({"label": "x", "icon": "pc", "poe": {"source": {"budget_w": 10}}}, "poe_source_kind"),
])
def test_custom_validation_errors(bad, code):
    sb = Sandbox()
    with pytest.raises(SandboxError) as e:
        sb.add_device({"kind": "custom", "custom": bad})
    assert e.value.code == code


def test_custom_survives_save_and_open_and_api():
    from fastapi.testclient import TestClient
    from app.main import app
    c, h = TestClient(app), {"X-Workspace": "custom-test"}
    spec = {"floorplan": {"width_m": 30, "height_m": 20}, "devices": [
        {"kind": "custom", "name": "CSW", "custom": CORE, "x": 5, "y": 5}]}
    c.post("/api/sandbox/load", json=spec, headers=h)
    r = c.post("/api/sandbox/device", json={"kind": "custom", "custom": SENSOR, "x": 9, "y": 9}, headers=h).json()
    name = next(d["name"] for d in r["report"]["devices"] if d["kind"] == "custom" and d["name"] != "CSW")
    assert name.startswith("DEV")
    c.post("/api/sandbox/cable", json={"a": "CSW", "a_if": "FastEthernet0/1", "b": name, "b_if": "eth0"}, headers=h)
    saved = c.get("/api/sandbox/export", headers=h).json()
    json.dumps(saved)
    r2 = c.post("/api/sandbox/load", json=saved, headers=h).json()
    d = {x["name"]: x for x in r2["report"]["devices"]}
    assert d[name]["custom"]["label"] == "Vibration sensor" and d[name]["power"]["state"] == "on"
    assert d["CSW"]["poe"]["budget_w"] == 40.0
    bad = c.post("/api/sandbox/device", json={"kind": "custom", "custom": {"label": "", "icon": "pc"}}, headers=h)
    assert bad.status_code == 400 and bad.json()["code"] == "custom_name"


def test_custom_check_endpoint():
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    assert c.post("/api/sandbox/custom/check", json=SENSOR).json()["label"] == "Vibration sensor"
    r = c.post("/api/sandbox/custom/check", json={"label": "", "icon": "pc"})
    assert r.status_code == 400 and r.json()["code"] == "custom_name"


def test_i18n_has_custom_error_codes():
    import json, pathlib
    d = pathlib.Path("app/static/sandbox/i18n")
    en, ru = (json.loads((d / f"{x}.json").read_text()) for x in ("en", "ru"))
    assert set(en) == set(ru)
    for k in ["custom_name", "custom_icon", "custom_role", "custom_wifi", "custom_ports", "custom_speed", "custom_wifi_wired", "custom_ap_role", "custom_no_ports", "custom_few_ports", "custom_pd_port"]:
        assert "err." + k in en
