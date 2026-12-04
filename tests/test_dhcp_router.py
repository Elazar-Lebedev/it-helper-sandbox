"""A primitive network: router + PCs. Change the router's IP, then PCs ask for an address again."""
import pytest

from app.engine.sandbox import Sandbox, SandboxError


def home_net(n=2):
    devs = [{"kind": "homerouter", "name": "R1", "x": 5, "y": 5}] + [{"kind": "host", "name": f"PC{i}", "x": 5 + i, "y": 9, "dhcp": True} for i in range(1, n + 1)]
    cabs = [{"a": "R1", "a_if": f"LAN{i}", "b": f"PC{i}", "b_if": "eth0"} for i in range(1, n + 1)]
    sb = Sandbox.from_spec({"devices": devs, "cables": cabs})
    assert sb.problems == []
    return sb


def ip(sb, n):
    return sb.net.devices[n].primary.ip


def test_home_router_ip_change_then_renew_gives_new_subnet():
    sb = home_net()
    for h in ("PC1", "PC2"):
        assert sb.renew(h)
    assert ip(sb, "PC1").startswith("192.168.0.") and ip(sb, "PC1") != ip(sb, "PC2")
    sb.set_ip("R1", "LAN1", "10.5.5.1", 24)
    # nothing changes by itself: the PC still has its old address until it asks again
    assert ip(sb, "PC1").startswith("192.168.0.")
    lease = sb.renew("PC1")
    assert lease and ip(sb, "PC1").startswith("10.5.5.") and sb.net.devices["PC1"].gateway == "10.5.5.1"
    assert sb.net.devices["PC1"].addr_source == "dhcp"
    assert sb.renew("PC2") and ip(sb, "PC2").startswith("10.5.5.") and ip(sb, "PC1") != ip(sb, "PC2")
    assert sb.net.ping("PC1", "10.5.5.1")["received"] > 0


def test_home_router_range_is_respected_and_validated():
    sb = home_net(3)
    sb.set_dhcp("R1", start="192.168.0.50", end="192.168.0.51")
    got = []
    for h in ("PC1", "PC2", "PC3"):
        sb.renew(h)
        got.append((ip(sb, h), sb.net.devices[h].addr_source))
    assert [g[0] for g in got[:2]] == ["192.168.0.50", "192.168.0.51"]
    assert got[2][1] == "apipa"          # pool of two addresses is exhausted
    for bad in [("10.0.0.5", "10.0.0.9"), ("192.168.0.9", "192.168.0.8"), ("x", "y")]:
        with pytest.raises(SandboxError):
            sb.set_dhcp("R1", start=bad[0], end=bad[1])


def test_home_router_dhcp_off_gives_apipa_and_back_on():
    sb = home_net(1)
    sb.set_dhcp("R1", enabled=False)
    assert sb.renew("PC1") is None and ip(sb, "PC1").startswith("169.254.")
    sb.set_dhcp("R1", enabled=True)
    assert sb.renew("PC1") and ip(sb, "PC1").startswith("192.168.0.")


def test_range_survives_ip_change_and_save_open():
    sb = home_net(1)
    sb.set_dhcp("R1", start="192.168.0.20", end="192.168.0.30")
    sb.set_ip("R1", "LAN1", "172.16.1.1", 24)
    assert sb.renew("PC1") and ip(sb, "PC1") == "172.16.1.20"
    sb2 = Sandbox.from_spec(sb.export_spec())
    assert sb2.renew("PC1") and ip(sb2, "PC1") == "172.16.1.20"
    d = next(e for e in sb2.export_spec()["devices"] if e["name"] == "R1")
    assert d["lan_ip"] == "172.16.1.1" and d["dhcp_range"] == ["172.16.1.20", "172.16.1.30"]


def router_net():
    sb = Sandbox.from_spec({"devices": [
        {"kind": "router", "name": "RT", "x": 5, "y": 5}, {"kind": "switch", "name": "SW", "x": 8, "y": 5},
        {"kind": "host", "name": "PC1", "x": 5, "y": 9, "dhcp": True}, {"kind": "host", "name": "PC2", "x": 9, "y": 9, "dhcp": True}],
        "cables": [{"a": "RT", "a_if": "GigabitEthernet0/0", "b": "SW", "b_if": "FastEthernet0/1"},
                   {"a": "SW", "a_if": "FastEthernet0/2", "b": "PC1", "b_if": "eth0"},
                   {"a": "SW", "a_if": "FastEthernet0/3", "b": "PC2", "b_if": "eth0"}]})
    assert sb.problems == []
    return sb


def test_cisco_style_router_dhcp_pool_follows_ip_change():
    sb = router_net()
    sb.set_ip("RT", "GigabitEthernet0/0", "192.168.1.1", 24)
    assert sb.renew("PC1") is None            # no DHCP server configured yet
    sb.set_dhcp("RT", enabled=True, iface="GigabitEthernet0/0", start="192.168.1.100", end="192.168.1.110")
    assert sb.renew("PC1") and ip(sb, "PC1") == "192.168.1.100"
    assert sb.renew("PC2") and ip(sb, "PC2") == "192.168.1.101"
    sb.set_ip("RT", "GigabitEthernet0/0", "10.20.0.1", 24)
    assert sb.renew("PC1") and ip(sb, "PC1").startswith("10.20.0.")
    assert sb.net.devices["PC1"].gateway == "10.20.0.1"
    sb.set_dhcp("RT", enabled=False, iface="GigabitEthernet0/0")
    assert sb.renew("PC2") is None
    with pytest.raises(SandboxError):
        sb.set_dhcp("RT", enabled=True, iface="GigabitEthernet0/1")  # no IP on that interface


def test_static_ip_on_host_stops_dhcp():
    sb = home_net(1)
    sb.renew("PC1")
    sb.set_ip("PC1", "eth0", "192.168.0.77", 24)
    h = sb.net.devices["PC1"]
    assert h.addr_source == "static" and h.dhcp_enabled is False


def test_user_scenario_through_the_http_api():
    """Primitive network from the Home+Internet example: renew, change router IP, renew again, ping."""
    import json, pathlib
    from fastapi.testclient import TestClient
    from app.main import app
    c, h = TestClient(app), {"X-Workspace": "dhcp-http-test"}
    spec = json.loads((pathlib.Path(__file__).resolve().parent.parent / "examples/sandbox/home_internet.json").read_text())
    assert c.post("/api/sandbox/load", json=spec, headers=h).status_code == 200
    r = c.post("/api/dhcp", json={"host": "PC1"}, headers=h).json()
    assert r["source"] == "dhcp" and r["ip"].startswith("192.168.0.")
    assert c.post("/api/ping", json={"src": "PC1", "dst": "8.8.8.8"}, headers=h).json()["received"] > 0
    res = c.post("/api/sandbox/ip", json={"device": "ROUTER", "interface": "LAN1", "ip": "10.5.5.1", "prefix": 24}, headers=h)
    assert res.status_code == 200
    r = c.post("/api/dhcp", json={"host": "PC1"}, headers=h).json()
    assert r["source"] == "dhcp" and r["ip"].startswith("10.5.5.") and r["lease"]["gateway"] == "10.5.5.1"
    assert c.post("/api/ping", json={"src": "PC1", "dst": "10.5.5.1"}, headers=h).json()["received"] > 0
    assert c.post("/api/ping", json={"src": "PC1", "dst": "8.8.8.8"}, headers=h).json()["received"] > 0
    res = c.post("/api/sandbox/dhcp_config", json={"device": "ROUTER", "start": "10.5.5.50", "end": "10.5.5.60", "enabled": True}, headers=h)
    assert res.status_code == 200
    assert c.post("/api/dhcp", json={"host": "PC2"}, headers=h).json()["ip"] == "10.5.5.50"
    bad = c.post("/api/sandbox/dhcp_config", json={"device": "ROUTER", "start": "1.1.1.1", "end": "1.1.1.9"}, headers=h)
    assert bad.status_code == 400 and bad.json()["code"] == "range_outside"
    rn = c.post("/api/sandbox/rename", json={"device": "PC1", "name": "Boss-PC"}, headers=h)
    assert rn.status_code == 200 and any(d["name"] == "Boss-PC" for d in rn.json()["report"]["devices"])


def chain_net():
    """INET1 - R1 - SW1 - PC1, PC2 (Cat5e), the topology from the bug report."""
    sb = Sandbox()
    for k, n, x, y in [("internet", "INET1", 1, 1), ("router", "R1", 5, 1), ("switch", "SW1", 9, 1), ("host", "PC1", 13, 1), ("host", "PC2", 11, 5)]:
        sb.add_device({"kind": k, "name": n, "x": x, "y": y})
    for a, ai, b, bi in [("R1", "GigabitEthernet0/0", "INET1", "eth0"), ("R1", "GigabitEthernet0/1", "SW1", "FastEthernet0/0"),
                         ("SW1", "FastEthernet0/1", "PC1", "eth0"), ("SW1", "FastEthernet0/2", "PC2", "eth0")]:
        sb.add_cable(a, ai, b, bi, "cat5e")
    for h in ("PC1", "PC2"):
        sb.net.devices[h].dhcp_enabled = True
    assert [x for x in sb.refresh()["problems"] if not str(x.get("code", "")).startswith("inet_")] == []
    return sb


def rows(sb):
    r = next(d for d in sb.refresh()["devices"] if d["name"] == "R1")
    return {x["iface"]: x for x in r["dhcp_ifaces"]}


def test_router_switch_chain_dhcp_enabled_after_pcs_failed():
    sb = chain_net()
    assert sb.renew("PC1") is None and sb.renew("PC2") is None            # no server yet: APIPA
    assert ip(sb, "PC1").startswith("169.254.")
    sb.set_ip("R1", "GigabitEthernet0/1", "192.168.50.1", 24)
    assert rows(sb)["GigabitEthernet0/1"]["enabled"] is False              # off by default, visible in the report
    assert sb.renew("PC1") is None                                          # still nobody answers
    sb.set_dhcp("R1", enabled=True, iface="GigabitEthernet0/1", start="192.168.50.100", end="192.168.50.120")
    assert rows(sb)["GigabitEthernet0/1"]["start"] == "192.168.50.100"
    sb.power_cycle(["R1"])
    assert sb.renew("PC1") and ip(sb, "PC1") == "192.168.50.100"
    assert sb.renew("PC2") and ip(sb, "PC2") == "192.168.50.101"
    assert sb.net.ping("PC1", "192.168.50.1")["received"] > 0


def test_router_switch_chain_other_orders():
    # IP and pool on the Internet-side port do not serve the PCs behind the switch
    sb = chain_net()
    sb.set_ip("R1", "GigabitEthernet0/0", "203.0.113.2", 24)
    sb.set_ip("R1", "GigabitEthernet0/1", "192.168.50.1", 24)
    sb.set_dhcp("R1", enabled=True, iface="GigabitEthernet0/0", start="203.0.113.100", end="203.0.113.110")
    assert sb.renew("PC1") is None
    assert rows(sb)["GigabitEthernet0/1"]["enabled"] is False and rows(sb)["GigabitEthernet0/0"]["enabled"] is True
    sb.set_dhcp("R1", enabled=True, iface="GigabitEthernet0/1")             # no range: whole subnet
    assert sb.renew("PC1") and ip(sb, "PC1").startswith("192.168.50.")
    # change the range after the fact, then renew: new range is used for new clients
    sb.set_dhcp("R1", enabled=True, iface="GigabitEthernet0/1", start="192.168.50.200", end="192.168.50.210")
    assert sb.renew("PC2") and ip(sb, "PC2") == "192.168.50.200"


def test_pool_on_internet_side_port_raises_alert_and_clears_when_moved():
    sb = chain_net()
    sb.set_ip("R1", "GigabitEthernet0/0", "192.168.0.254", 24)     # the port that faces INET1
    sb.set_dhcp("R1", enabled=True, iface="GigabitEthernet0/0", start="192.168.0.11", end="192.168.0.253")
    assert sb.renew("PC1") is None
    codes = {(a["code"], a.get("iface")) for a in sb.dhcp_view()["alerts"]}
    assert ("pool_no_hosts", "GigabitEthernet0/0") in codes
    sb.set_ip("R1", "GigabitEthernet0/1", "192.168.50.1", 24)
    sb.set_dhcp("R1", enabled=True, iface="GigabitEthernet0/1", start="192.168.50.10", end="192.168.50.20")
    assert sb.renew("PC1") and ip(sb, "PC1").startswith("192.168.50.")
    assert not [a for a in sb.dhcp_view()["alerts"] if a["code"] == "pool_no_hosts" and a["iface"].endswith("0/1")]


def test_pool_on_unplugged_port_alert():
    sb = chain_net()
    sb.set_ip("R1", "GigabitEthernet0/2", "10.9.9.1", 24)
    sb.set_dhcp("R1", enabled=True, iface="GigabitEthernet0/2")
    assert any(a["code"] == "pool_no_link" for a in sb.dhcp_view()["alerts"])


def test_power_cycle_api_returns_fresh_report_and_version():
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app); h = {"X-Workspace": "pc-report"}
    c.post("/api/sandbox/load", json={"devices": [{"kind": "host", "name": "PC1", "x": 3, "y": 3}], "cables": []}, headers=h)
    r = c.post("/api/sandbox/power_cycle", json={}, headers=h).json()
    assert "report" in r and r["report"]["devices"]
    assert c.get("/api/version").json()["version"]
