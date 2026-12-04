"""VLANs, trunk allowed lists, router-on-a-stick, ACLs and TCP probes."""
from app.engine.simulator import Network


def cfg(net, dev, *cmds):
    from app.engine.cli import CLISession
    s = CLISession(net.devices[dev], net)
    s.execute("enable"); s.execute("configure terminal")
    for c in cmds:
        if c.startswith("interface"):
            s.execute("exit") if s.mode != "config" else None
        s.execute(c)
    s.execute("end")


def build():
    n = Network()
    sw = n.add_switch("SW1", 8)
    sw2 = n.add_switch("SW2", 8)
    r = n.add_router("R1", 2)
    for h, ip, gw in (("A1", "10.0.10.10", "10.0.10.1"), ("A2", "10.0.10.11", "10.0.10.1"),
                      ("B1", "10.0.20.10", "10.0.20.1")):
        host = n.add_host(h)
        host.primary.enabled = True
        host.primary.set_ip(ip, "24")
        host.gateway = gw
    n.connect("A1", "eth0", "SW1", "FastEthernet0/0")
    n.connect("A2", "eth0", "SW2", "FastEthernet0/0")
    n.connect("B1", "eth0", "SW2", "FastEthernet0/1")
    n.connect("SW1", "FastEthernet0/7", "SW2", "FastEthernet0/7")
    n.connect("SW1", "FastEthernet0/6", "R1", "GigabitEthernet0/0")
    for d in (n.devices["R1"],):
        d.interfaces["GigabitEthernet0/0"].enabled = True
    cfg(n, "SW1", "vlan 10", "vlan 20", "interface fa0/0", "switchport access vlan 10",
        "interface fa0/7", "switchport mode trunk", "interface fa0/6", "switchport mode trunk")
    cfg(n, "SW2", "vlan 10", "vlan 20", "interface fa0/0", "switchport access vlan 10",
        "interface fa0/1", "switchport access vlan 20", "interface fa0/7", "switchport mode trunk")
    cfg(n, "R1", "interface g0/0.10", "ip address 10.0.10.1 255.255.255.0",
        "interface g0/0.20", "ip address 10.0.20.1 255.255.255.0")
    return n


def test_same_vlan_across_trunk_and_isolation():
    n = build()
    assert n.ping("A1", "10.0.10.11")["received"] == 1  # same VLAN over trunk


def test_inter_vlan_routing_via_subinterfaces():
    n = build()
    assert n.ping("A1", "10.0.20.10")["received"] == 1


def test_trunk_allowed_list_blocks_vlan():
    n = build()
    cfg(n, "SW1", "interface fa0/7", "switchport trunk allowed vlan 20")
    assert n.ping("A1", "10.0.10.11")["received"] == 0
    cfg(n, "SW1", "interface fa0/7", "switchport trunk allowed vlan add 10")
    assert n.ping("A1", "10.0.10.11")["received"] == 1


def test_no_router_means_vlans_isolated():
    n = build()
    n.devices["R1"].interfaces["GigabitEthernet0/0"].enabled = False
    assert n.ping("A1", "10.0.20.10")["received"] == 0


def test_tcp_probe_open_closed_and_acl_block():
    n = build()
    n.devices["B1"].services = {445}
    assert n.probe_tcp("A1", "10.0.20.10", 445) == "open"
    assert n.probe_tcp("A1", "10.0.20.10", 80) == "closed"
    cfg(n, "R1", "access-list 110 deny tcp 10.0.10.0 0.0.0.255 any eq 445",
        "access-list 110 permit ip any any", "interface g0/0.10", "ip access-group 110 in")
    assert n.probe_tcp("A1", "10.0.20.10", 445) == "blocked"
    assert n.probe_tcp("A1", "10.0.20.10", 80) == "closed"


# ---- factory segmentation scenario + audit ------------------------------
import json
import pathlib

from app.engine.sandbox import Sandbox

EX = pathlib.Path(__file__).resolve().parent.parent / "examples" / "sandbox"


def load(name):
    sb = Sandbox.from_spec(json.loads((EX / f"{name}.json").read_text()))
    assert sb.problems == []
    return sb


def test_clean_factory_has_no_leaks_and_works():
    r = load("factory_ot").audit()
    assert r["leaks"] == [] and r["broken"] == [] and r["findings"] == []


def test_factory_with_holes_is_found():
    r = load("factory_ot_holes").audit()
    leak_pairs = {(l["src"], l["dst"]) for l in r["leaks"]}
    assert ("XP-1", "INET") in leak_pairs and ("XP-2", "PC-OFFICE") in leak_pairs
    codes = {f["code"] for f in r["findings"]}
    assert {"bridge_in_protected_vlan", "trunk_allows_all", "consumer_router_on_lan"} <= codes


def test_legacy_xp_cannot_reach_internet_but_domain_works():
    sb = load("factory_ot")
    assert sb.trace("XP-1", "INET", 80)["result"] == "blocked"
    assert sb.trace("XP-1", "INET")["result"] == "blocked"
    assert sb.trace("XP-1", "DC1", 445)["result"] == "open"
    assert sb.trace("HMI1", "XP-1", 502)["result"] == "open"
    assert sb.trace("PC-OFFICE", "XP-1", 445)["result"] == "blocked"
    assert sb.trace("INET", "XP-1", 445)["result"] == "blocked"


def test_trace_names_the_blocking_acl():
    t = load("factory_ot").trace("XP-1", "INET", 80)
    assert any(d["why"] == "acl_in" and d["acl"] == "OT1_IN" for d in t["drops"])


def test_broken_service_reported_when_trunk_drops_ot_vlan():
    sb = load("factory_ot")
    sb.config("SW-OT", ["interface fa0/0", "switchport trunk allowed vlan 30"])
    r = sb.audit()
    assert any(b["src"] == "XP-1" and b["dst"] == "DC1" for b in r["broken"])
    t = sb.trace("XP-1", "DC1", 445)
    assert t["result"] == "blocked" and t["drops"][0]["why"] == "trunk_vlan"


def test_audit_endpoints():
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    h = {"x-workspace": "t-audit"}
    spec = json.loads((EX / "factory_ot_holes.json").read_text())
    assert c.post("/api/sandbox/load", json=spec, headers=h).status_code == 200
    a = c.get("/api/sandbox/audit", headers=h).json()
    assert a["summary"]["leaks"] > 0
    t = c.post("/api/sandbox/trace", json={"src": "XP-1", "dst": "INET", "port": 80}, headers=h).json()
    assert t["result"] != "blocked"
    assert c.post("/api/sandbox/trace", json={"src": "R1", "dst": "INET"}, headers=h).status_code == 400
