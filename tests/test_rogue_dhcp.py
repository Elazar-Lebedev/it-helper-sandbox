"""Rogue DHCP server scenario: a second, unauthorised server answers clients.

Topology:   PC1 -- SW(0) ; SW(3) -- R1 (legit, 10.0.0.0/24)
                         ; SW(2) -- R2 (rogue, same subnet, evil gateway/DNS)
"""
from app.engine.models import DhcpPool
from app.engine import Network
from app.engine.cli import CLISession


def _run(net, dev, *cmds):
    s = CLISession(net.devices[dev], net)
    for c in cmds:
        s.execute(c)


def build(rogue_first=False):
    net = Network()
    pc = net.add_host("PC1")
    net.add_switch("SW", ports=4)
    legit = net.add_router("R1")
    rogue = net.add_router("R2")
    for r, ip, gw, dns in ((legit, "10.0.0.254", "10.0.0.254", "10.0.0.53"),
                           (rogue, "10.0.0.66", "10.0.0.66", "6.6.6.6")):
        i = r.interfaces["GigabitEthernet0/0"]
        i.set_ip(ip, "24")
        i.enabled = True
        r.dhcp_pools["LAN"] = DhcpPool(name="LAN", network="10.0.0.0", prefix=24,
                                       gateway=gw, dns=dns)
    pc.primary.enabled = True
    net.connect("PC1", "eth0", "SW", "FastEthernet0/0")
    legit_port, rogue_port = ("FastEthernet0/2", "FastEthernet0/3") if rogue_first else ("FastEthernet0/3", "FastEthernet0/2")
    net.connect("SW", legit_port, "R1", "GigabitEthernet0/0")
    net.connect("SW", rogue_port, "R2", "GigabitEthernet0/0")
    return net, legit_port, rogue_port


def test_rogue_server_hijacks_client_without_snooping():
    # With no protection the client takes whatever ACK arrives last; one of the
    # two servers wins and the client may end up with the attacker's gateway.
    seen = set()
    for first in (False, True):
        net, _, _ = build(rogue_first=first)
        lease = net.dhcp_request("PC1")
        assert lease is not None
        seen.add(lease["gateway"])
    assert "10.0.0.66" in seen  # the rogue gateway is accepted in at least one ordering


def test_snooping_blocks_rogue_and_client_gets_legit_lease():
    for first in (False, True):
        net, legit_port, rogue_port = build(rogue_first=first)
        _run(net, "SW", "enable", "configure terminal", "ip dhcp snooping",
             "ip dhcp snooping vlan 1", f"interface {legit_port}", "ip dhcp snooping trust", "end")
        lease = net.dhcp_request("PC1")
        assert lease and lease["gateway"] == "10.0.0.254" and lease["dns"] == "10.0.0.53"
        log = net.devices["SW"].security_log
        assert any("rogue DHCP" in e["detail"] and e["interface"] == rogue_port for e in log)
