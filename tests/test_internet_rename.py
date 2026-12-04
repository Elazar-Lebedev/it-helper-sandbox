import pytest

from app.engine.sandbox import Sandbox, SandboxError


def net():
    return Sandbox.from_spec({"devices": [
        {"kind": "internet", "name": "NET", "x": 5, "y": 1},
        {"kind": "homerouter", "name": "R1", "x": 5, "y": 5},
        {"kind": "host", "name": "PC1", "x": 3, "y": 9, "dhcp": True}],
        "cables": [{"a": "R1", "a_if": "WAN", "b": "NET", "b_if": "eth0"},
                   {"a": "R1", "a_if": "LAN1", "b": "PC1", "b_if": "eth0"}]})


def ok(sb, src, dst):
    return sb.net.ping(src, dst)["received"] > 0


def test_internet_answers_known_addresses_through_home_router():
    sb = net()
    assert sb.problems == []
    assert sb.renew("PC1")
    assert ok(sb, "PC1", "8.8.8.8") and ok(sb, "PC1", "1.1.1.1")
    assert not ok(sb, "PC1", "8.8.8.9")          # not in the Internet's address list
    assert ok(sb, "PC1", sb.net.devices["R1"].lan_ip)


def test_no_internet_without_wan_cable_or_with_no_gateway():
    sb = net()
    sb.renew("PC1")
    sb.remove_cable("R1", "WAN")
    assert not ok(sb, "PC1", "8.8.8.8")
    sb2 = net()
    sb2.renew("PC1")
    sb2.net.devices["PC1"].gateway = None
    assert not ok(sb2, "PC1", "8.8.8.8")


def test_cisco_router_needs_nat_for_private_lan():
    sb = Sandbox.from_spec({"devices": [
        {"kind": "internet", "name": "NET", "x": 5, "y": 1}, {"kind": "router", "name": "RT", "x": 5, "y": 5},
        {"kind": "host", "name": "PC1", "x": 3, "y": 9, "ip": "192.168.1.10", "prefix": 24, "gateway": "192.168.1.1"}],
        "cables": [{"a": "RT", "a_if": "GigabitEthernet0/0", "b": "NET", "b_if": "eth0"},
                   {"a": "RT", "a_if": "GigabitEthernet0/1", "b": "PC1", "b_if": "eth0"}]})
    sb.set_ip("RT", "GigabitEthernet0/0", "203.0.113.2", 24)
    sb.set_ip("RT", "GigabitEthernet0/1", "192.168.1.1", 24)
    sb.cli("RT", "enable", "configure terminal", "ip route 0.0.0.0 0.0.0.0 203.0.113.1", "end")
    assert not ok(sb, "PC1", "8.8.8.8")          # private source address is dropped by the provider
    sb.cli("RT", "enable", "configure terminal", "interface GigabitEthernet0/1", "ip nat inside", "exit",
           "interface GigabitEthernet0/0", "ip nat outside", "exit",
           "access-list 1 permit 192.168.1.0 0.0.0.255", "ip nat inside source list 1 interface GigabitEthernet0/0 overload", "end")
    assert ok(sb, "PC1", "8.8.8.8")


def test_internet_survives_save_open():
    sb = Sandbox.from_spec(net().export_spec())
    sb.renew("PC1")
    assert ok(sb, "PC1", "9.9.9.9")


def test_rename_keeps_cables_and_everything_working():
    sb = net()
    sb.renew("PC1")
    sb.rename_device("PC1", "Boss-PC")
    assert "Boss-PC" in sb.net.devices and "PC1" not in sb.net.devices and sb.pos["Boss-PC"]["x"] == 3
    assert any(c["b"] == "Boss-PC" for c in sb.cables)
    assert ok(sb, "Boss-PC", "8.8.8.8")
    sb.rename_device("R1", "Router-main")
    assert sb.renew("Boss-PC") and ok(sb, "Boss-PC", "8.8.8.8")
    rep = {d["name"] for d in sb.refresh()["devices"]}
    assert rep == {"NET", "Router-main", "Boss-PC"}
    assert "Boss-PC" in {d["name"] for d in Sandbox.from_spec(sb.export_spec()).refresh()["devices"]}


@pytest.mark.parametrize("new", ["", "a b", "x" * 25, "NET", "<b>"])
def test_rename_validation(new):
    with pytest.raises(SandboxError):
        net().rename_device("PC1", new)


def test_rename_switch_updates_cli_hostname():
    sb = Sandbox.from_spec({"devices": [{"kind": "switch", "name": "SW1", "x": 1, "y": 1}]})
    sb.rename_device("SW1", "Core")
    assert sb.net.devices["Core"].hostname == "Core"


def test_inet_lan_manual_route_nat_through_forms_and_hints():
    sb = Sandbox()
    for k, n, x, y in [("internet", "INET1", 1, 1), ("router", "R1", 5, 1), ("switch", "SW1", 9, 1), ("host", "PC1", 13, 1)]:
        sb.add_device({"kind": k, "name": n, "x": x, "y": y})
    for a, ai, b, bi in [("R1", "GigabitEthernet0/0", "INET1", "eth0"), ("R1", "GigabitEthernet0/1", "SW1", "FastEthernet0/0"),
                         ("SW1", "FastEthernet0/1", "PC1", "eth0")]:
        sb.add_cable(a, ai, b, bi, "cat5e")
    sb.set_ip("R1", "GigabitEthernet0/1", "192.168.50.1", 24)
    sb.set_dhcp("R1", enabled=True, iface="GigabitEthernet0/1", start="192.168.50.100", end="192.168.50.120")
    sb.net.devices["PC1"].dhcp_enabled = True
    assert sb.renew("PC1")
    codes = lambda: [p.get("code") for p in sb.refresh()["problems"]]
    assert not ok(sb, "PC1", "8.8.8.8") and "inet_no_ip" in codes()
    sb.set_ip("R1", "GigabitEthernet0/0", "203.0.113.2", 24)
    assert not ok(sb, "PC1", "8.8.8.8") and "inet_no_route" in codes()
    sb.set_route("R1", "0.0.0.0", 0, "203.0.113.1")
    assert not ok(sb, "PC1", "8.8.8.8") and "inet_no_nat" in codes()
    sb.set_nat("R1", "GigabitEthernet0/0", "outside")
    sb.set_nat("R1", "GigabitEthernet0/1", "inside")
    sb.add_nat_rule("R1", "1", "GigabitEthernet0/0", True)
    assert ok(sb, "PC1", "8.8.8.8") and not [c for c in codes() if c and c.startswith("inet_")]
    r1 = next(d for d in sb.refresh()["devices"] if d["name"] == "R1")
    assert r1["routes"][0]["via"] == "203.0.113.1" and r1["nat"]["rules"][0]["overload"]
    sb2 = Sandbox.from_spec(sb.export_spec())          # survives save/open
    sb2.renew("PC1")
    assert ok(sb2, "PC1", "8.8.8.8")
    with pytest.raises(SandboxError):
        sb.set_route("R1", "0.0.0.0", 0, "203.0.113.1")
