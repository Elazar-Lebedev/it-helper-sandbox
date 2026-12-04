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
    assert sb.net.ping("PC1", "10.5.5.1")["received"] == 1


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
