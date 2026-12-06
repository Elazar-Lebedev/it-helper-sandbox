"""Managed switch: VLANs, access/trunk ports, management IP + gateway, ping, CLI, save/load."""
import json

import pytest

from app.engine.sandbox import Sandbox, SandboxError


def lab():
    sb = Sandbox()
    for k, n in [("mswitch", "MSW1"), ("mswitch", "MSW2"), ("host", "PC1"), ("switch", "PLAIN")]:
        sb.add_device({"kind": k, "name": n, "x": 3, "y": 3})
    sb.add_cable("MSW1", "FastEthernet0/0", "MSW2", "FastEthernet0/0", "cat5e")
    sb.add_cable("MSW1", "FastEthernet0/1", "PC1", "eth0", "cat5e")
    sb.net.devices["PC1"].primary.set_ip("10.0.10.11", "255.255.255.0")
    sb.net.devices["PC1"].dhcp_enabled = False
    for sw, ip in (("MSW1", "10.0.10.2"), ("MSW2", "10.0.10.3")):
        sb.add_vlan(sw, 10, "OT")
        sb.set_mgmt(sw, 10, ip, 24, "10.0.10.1")
    sb.set_switchport("MSW1", "FastEthernet0/1", "access", 10)
    sb.set_switchport("MSW1", "FastEthernet0/0", "trunk", 1, "10")
    sb.set_switchport("MSW2", "FastEthernet0/0", "trunk", 1, "10")
    return sb


def test_pc_pings_switch_and_switch_pings_across_trunk():
    sb = lab()
    assert sb.net.ping("PC1", "10.0.10.2", 2)["received"] == 2
    assert sb.net.ping("PC1", "10.0.10.3", 2)["received"] == 2  # second switch, over the trunk
    assert sb.ping_from("MSW1", "10.0.10.11")["received"] == 4
    assert sb.ping_from("MSW1", "10.0.10.3")["received"] == 4


def test_vlan_mismatch_and_trunk_filter_break_management():
    sb = lab()
    sb.set_switchport("MSW1", "FastEthernet0/1", "access", 20)   # PC in the wrong VLAN
    assert sb.net.ping("PC1", "10.0.10.2", 1)["received"] == 0
    sb = lab()
    sb.set_switchport("MSW1", "FastEthernet0/0", "trunk", 1, "20")  # VLAN 10 not allowed
    assert sb.ping_from("MSW1", "10.0.10.3")["received"] == 0


def test_outside_subnet_needs_gateway():
    sb = lab()
    sb.set_mgmt("MSW1", 10, "10.0.10.2", 24, "")
    assert "gateway" in sb.ping_from("MSW1", "8.8.8.8")["error"]


def test_cli_svi_gateway_ping_and_trunk_show():
    sb = Sandbox()
    sb.add_device({"kind": "mswitch", "name": "S", "x": 1, "y": 1})
    out = sb.cli("S", "enable", "configure terminal", "vlan 10", "name OT", "vlan 20", "interface vlan 10",
                 "ip address 10.0.10.2 255.255.255.0", "no shutdown", "exit", "ip default-gateway 10.0.10.1",
                 "interface FastEthernet0/0", "switchport mode trunk", "switchport trunk allowed vlan 10,20", "end",
                 "show vlan brief", "show interfaces trunk", "show ip interface brief")
    assert not any(o.startswith("%") for o in out), out
    assert "OT" in out[-3] and "10,20" in out[-2] and "Vlan10" in out[-1] and "10.0.10.2" in out[-1]


def test_plain_switch_is_unmanaged():
    sb = lab()
    assert sb.cli("PLAIN", "enable", "configure terminal", "interface vlan 10")[-1].startswith("%")
    with pytest.raises(SandboxError):
        sb.set_mgmt("PLAIN", 10, "10.0.10.9", 24, "")


def test_validation():
    sb = lab()
    with pytest.raises(SandboxError):
        sb.set_mgmt("MSW1", 10, "10.0.10.2", 24, "192.168.1.1")  # gateway outside subnet
    with pytest.raises(SandboxError):
        sb.set_switchport("MSW1", "FastEthernet0/3", "trunk", 5000)
    with pytest.raises(SandboxError):
        sb.del_vlan("MSW1", 10)  # still used


def test_save_and_load_roundtrip():
    sb = lab()
    sb2 = Sandbox.from_spec(json.loads(json.dumps(sb.export_spec())))
    assert sb2.problems == []
    assert sb2.net.devices["MSW1"].svi.ip == "10.0.10.2" and sb2.net.devices["MSW1"].gateway == "10.0.10.1"
    assert sb2.net.devices["MSW1"].vlans[10] == "OT"
    assert sb2.net.ping("PC1", "10.0.10.3", 1)["received"] == 1
    r = [d for d in sb2.refresh()["devices"] if d["name"] == "MSW1"][0]
    assert r["kind"] == "mswitch" and r["mgmt"]["vlan"] == 10


def test_custom_switch_managed_flag_and_port_count():
    sb = Sandbox()
    c = Sandbox.normalize_custom({"label": "Core 24", "role": "switch", "managed": True,
                                  "ports": {"rj45": {"count": 24}, "fiber": {"count": 2}}})
    plain = Sandbox.normalize_custom({"label": "Dumb 16", "role": "switch", "ports": {"rj45": {"count": 16}}})
    assert c["managed"] and not plain["managed"]
    assert not Sandbox.normalize_custom({"label": "PC", "role": "endpoint", "managed": True})["managed"]
    sb.add_device({"kind": "custom", "name": "CORE", "custom": c, "x": 1, "y": 1})
    sb.add_device({"kind": "custom", "name": "DUMB", "custom": plain, "x": 2, "y": 2})
    assert len(sb.net.devices["CORE"].interfaces) == 26 and sb.net.devices["CORE"].svi is not None
    assert len(sb.net.devices["DUMB"].interfaces) == 16 and sb.net.devices["DUMB"].svi is None
    sb.set_mgmt("CORE", 1, "10.0.0.2", 24, "")
    sb2 = Sandbox.from_spec(json.loads(json.dumps(sb.export_spec())))
    assert sb2.problems == [] and sb2.net.devices["CORE"].svi.ip == "10.0.0.2"
    r = [d for d in sb2.refresh()["devices"] if d["name"] == "CORE"][0]
    assert r["mgmt"]["ip"] == "10.0.0.2" and len(r["ports"]) == 26


def test_load_rejects_non_scenario_with_readable_400():
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    r = c.post("/api/sandbox/load", json=[{"id": "blank", "name": "x"}])
    assert r.status_code == 400 and "scenario" in r.json()["detail"]
    h = c.get("/sandbox")
    assert h.headers["cache-control"].startswith("no-")
    assert "sandbox.js?v=" in h.text
    assert c.get("/static/sandbox/i18n/ru.json").headers["cache-control"].startswith("no-cache")


def hyb():
    """PC (VLAN 10 untagged) and a tagging camera on a hybrid port; second switch via hybrid trunk."""
    sb = Sandbox()
    for k, n in [("mswitch", "A"), ("mswitch", "B"), ("host", "PC1"), ("host", "PC2")]:
        sb.add_device({"kind": k, "name": n, "x": 1, "y": 1})
    sb.add_cable("A", "FastEthernet0/0", "B", "FastEthernet0/0", "cat5e")
    sb.add_cable("A", "FastEthernet0/1", "PC1", "eth0", "cat5e")
    sb.add_cable("B", "FastEthernet0/1", "PC2", "eth0", "cat5e")
    for h, ip in (("PC1", "10.0.10.11"), ("PC2", "10.0.10.12")):
        sb.net.devices[h].dhcp_enabled = False
        sb.net.devices[h].primary.set_ip(ip, "255.255.255.0")
    for sw, ip in (("A", "10.0.10.2"), ("B", "10.0.10.3")):
        sb.set_mgmt(sw, 10, ip, 24, "")
        sb.set_switchport(sw, "FastEthernet0/0", "hybrid", 1, "", "10", "")      # VLAN 10 tagged on the uplink
    sb.set_switchport("A", "FastEthernet0/1", "hybrid", 10, "", "", "10")        # PC: untagged 10, pvid 10
    sb.set_switchport("B", "FastEthernet0/1", "access", 10)
    return sb


def test_hybrid_tagged_uplink_untagged_edge_works():
    sb = hyb()
    assert sb.net.ping("PC1", "10.0.10.12", 2)["received"] == 2   # across the hybrid uplink
    assert sb.net.ping("PC1", "10.0.10.3", 2)["received"] == 2    # to the far switch management IP
    assert sb.ping_from("A", "10.0.10.3")["received"] == 4


def test_hybrid_vlan_not_a_member_is_blocked():
    sb = hyb()
    sb.set_switchport("A", "FastEthernet0/0", "hybrid", 1, "", "20", "")   # VLAN 10 no longer on the uplink
    assert sb.net.ping("PC1", "10.0.10.12", 1)["received"] == 0
    sb = hyb()
    sb.set_switchport("A", "FastEthernet0/1", "hybrid", 10, "", "10", "")  # VLAN 10 now TAGGED toward the PC
    assert sb.net.ping("PC1", "10.0.10.12", 1)["received"] == 0            # a plain PC cannot read tags
    with pytest.raises(SandboxError):
        sb.set_switchport("A", "FastEthernet0/2", "hybrid", 1, "", "10", "10")  # both tagged and untagged


def test_hybrid_cli_and_roundtrip():
    sb = Sandbox()
    sb.add_device({"kind": "mswitch", "name": "S", "x": 1, "y": 1})
    out = sb.cli("S", "enable", "configure terminal", "interface FastEthernet0/3", "switchport mode hybrid",
                 "switchport hybrid pvid 10", "switchport hybrid untagged vlan 10", "switchport hybrid tagged vlan 20,30",
                 "switchport hybrid tagged vlan add 40", "switchport hybrid untagged vlan add 20", "end",
                 "show interfaces switchport", "show vlan brief")
    assert not any(o.startswith("%") for o in out), out
    i = sb.net.devices["S"].interfaces["FastEthernet0/3"]
    assert i.mode == "hybrid" and i.vlan == 10 and i.untagged == {10, 20} and i.tagged == {30, 40}
    assert "hybrid" in out[-2] and "tagged 30,40" in out[-2]
    assert sb.cli("S", "enable", "configure terminal", "interface FastEthernet0/3", "switchport mode foo")[-1].startswith("%")
    sb2 = Sandbox.from_spec(json.loads(json.dumps(sb.export_spec())))
    j = sb2.net.devices["S"].interfaces["FastEthernet0/3"]
    assert sb2.problems == [] and (j.mode, j.vlan, j.untagged, j.tagged) == ("hybrid", 10, {10, 20}, {30, 40})
    r = [d for d in sb2.refresh()["devices"] if d["name"] == "S"][0]
    assert [p for p in r["ports"] if p["name"] == "FastEthernet0/3"][0]["tagged"] == [30, 40]
