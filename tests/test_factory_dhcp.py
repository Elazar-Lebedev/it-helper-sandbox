"""The factory story: a cheap home router with DHCP on is plugged into a switch.
After a power cycle clients end up with wrong addresses or APIPA. Nothing here is
special-cased: it falls out of normal DHCP behaviour (all servers on the L2 segment answer,
the client takes the first Offer, boot order decides who is up)."""
from app.engine import sandbox

LAN = {"floorplan": {"width_m": 60, "height_m": 30}, "devices": [
    {"name": "SW1", "kind": "switch", "ports": 8, "x": 20, "y": 10},
    {"name": "SRV-R", "kind": "router", "x": 5, "y": 5, "boot_s": 70,
     "interfaces": {"GigabitEthernet0/0": {"ip": "10.0.0.254", "prefix": 24}},
     "dhcp_pools": {"LAN": {"network": "10.0.0.0", "prefix": 24, "gateway": "10.0.0.254", "dns": "10.0.0.53"}}},
    {"name": "PC1", "kind": "host", "x": 10, "y": 20}, {"name": "PC2", "kind": "host", "x": 14, "y": 20},
    {"name": "PC3", "kind": "host", "x": 18, "y": 20}, {"name": "PC4", "kind": "host", "x": 22, "y": 20},
], "cables": [
    {"a": "SRV-R", "a_if": "GigabitEthernet0/0", "b": "SW1", "b_if": "FastEthernet0/0", "type": "cat6"},
    {"a": "PC1", "a_if": "eth0", "b": "SW1", "b_if": "FastEthernet0/1", "type": "cat6"},
    {"a": "PC2", "a_if": "eth0", "b": "SW1", "b_if": "FastEthernet0/2", "type": "cat6"},
    {"a": "PC3", "a_if": "eth0", "b": "SW1", "b_if": "FastEthernet0/3", "type": "cat6"},
    {"a": "PC4", "a_if": "eth0", "b": "SW1", "b_if": "FastEthernet0/4", "type": "cat6"}]}


def lan(with_rogue):
    sb = sandbox.Sandbox.from_spec(LAN)
    if with_rogue:  # someone plugs a TP-Link into a wall port
        sb.add_device({"kind": "homerouter", "name": "TPLINK", "x": 30, "y": 25})
        sb.add_cable("TPLINK", "LAN1", "SW1", "FastEthernet0/5", "cat6")
    return sb


def addrs(sb):
    return {c["host"]: (c["ip"], c["source"], c["server"]) for c in sb.dhcp_view()["clients"]}


def test_home_router_has_dhcp_on_by_default():
    sb = lan(True)
    assert sb.net.devices["TPLINK"].dhcp_enabled is True
    assert any(s["device"] == "TPLINK" and s["consumer"] for s in sb.dhcp_servers())


def test_clean_network_everyone_gets_the_real_lease():
    sb = lan(False)
    tl = sb.power_cycle()
    a = addrs(sb)
    assert all(v[0].startswith("10.0.0.") and v[1] == "dhcp" and v[2] == "SRV-R" for v in a.values()), a
    assert not any(r["result"] == "apipa" and r["attempt"] > 3 for r in tl)


def test_power_cycle_with_rogue_home_router_breaks_clients():
    sb = lan(True)
    sb.power_cycle()
    a = addrs(sb)
    wrong = [h for h, (ip, src, srv) in a.items() if src == "apipa" or ip.startswith("192.168.0.")]
    assert wrong, a  # at least one client is off the real network
    # a wrong-lease client cannot reach the real server
    bad = next(h for h in wrong if a[h][1] == "dhcp")
    assert sb.net.ping(bad, "10.0.0.254")["received"] == 0
    # the admin view points at the culprit
    view = sb.dhcp_view()
    assert any(al["code"] == "consumer_router" and al["device"] == "TPLINK" for al in view["alerts"])
    assert any(al["code"] == "multi_server" for al in view["alerts"])
    assert any(al["code"] in ("mixed_subnets", "apipa", "clients_on_consumer") for al in view["alerts"])


def test_probe_shows_who_answers():
    sb = lan(True)
    names = {o["server_name"] for o in sb.probe("PC1")["offers"]}
    assert names == {"SRV-R", "TPLINK"}


def test_unplug_the_home_router_and_everything_recovers():
    sb = lan(True)
    sb.power_cycle()
    sb.remove_device("TPLINK")
    sb.power_cycle()
    assert all(v[0].startswith("10.0.0.") and v[2] == "SRV-R" for v in addrs(sb).values())


def test_dhcp_snooping_on_the_switch_blocks_the_home_router():
    sb = lan(True)
    sb.cli("SW1", "enable", "configure terminal", "ip dhcp snooping", "ip dhcp snooping vlan 1",
           "interface FastEthernet0/0", "ip dhcp snooping trust", "end")
    sb.power_cycle()
    assert all(v[0].startswith("10.0.0.") for v in addrs(sb).values())


def test_no_server_means_apipa_and_no_gateway():
    sb = lan(False)
    sb.remove_device("SRV-R")
    sb.power_cycle()
    for h, (ip, src, srv) in addrs(sb).items():
        assert ip.startswith("169.254.") and src == "apipa"
    assert sb.net.devices["PC1"].gateway is None


def test_home_router_answers_ping_on_lan():
    sb = lan(True)
    sb.net.devices["PC1"].primary.set_ip("192.168.0.50", "24")
    assert sb.net.ping("PC1", "192.168.0.1", 2)["received"] == 2
