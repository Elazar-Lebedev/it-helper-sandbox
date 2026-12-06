"""Segmentation audit: who can reach whom, and where the holes are.

Everything is computed from the real simulated network: each cell of the
matrix is a real probe (ICMP echo and TCP SYN) pushed through the switches,
trunks, routers and ACLs. A separate static check looks for risky
configuration (all-VLAN trunks, native VLAN mismatch, bridging devices...).

Policy (optional, from the scenario file)::

    {"levels": ["internet", "office", "dc", "ot2", "ot1"],
     "protected": ["ot1", "ot2"],
     "allow": [{"from": "ot2", "to": "ot1", "ports": [502]},
               {"from": "ot1", "to": "dc",  "ports": [53, 88, 389, 445]}]}

Hosts of the same level may talk freely. Any other pair is denied unless an
``allow`` entry names it. ``ports`` may include "icmp"; "any" allows all.
"""
from __future__ import annotations

from typing import Dict, List, Optional

DEFAULT_PORTS = [22, 23, 80, 135, 139, 443, 445, 3389]


def _allowed(policy: dict, src_level: Optional[str], dst_level: Optional[str]):
    """Return None (no entry), 'any', or a set of allowed ports/'icmp'."""
    if src_level is None or dst_level is None or src_level == dst_level:
        return "any"
    found = None
    for r in policy.get("allow", []):
        if r.get("from") == src_level and r.get("to") == dst_level:
            ports = r.get("ports", "any")
            if ports == "any":
                return "any"
            found = (found or set()) | set(ports)
    return found


def reachability(sb, policy: Optional[dict] = None, extra_ports=()) -> dict:
    net = sb.net
    policy = policy or {}
    hosts = [d for d in net.devices.values() if d.kind == "host" and d.primary.ip]
    ports_base = set(DEFAULT_PORTS) | set(extra_ports)
    for r in policy.get("allow", []):
        ports_base |= {p for p in r.get("ports", []) if isinstance(p, int)}
    net.compute_spanning_tree()
    net.compute_ospf()
    from . import bgp as bgp_mod, igp as igp_mod
    bgp_mod.compute(net)
    igp_mod.compute(net)
    cells, leaks, broken = [], [], []
    for s in hosts:
        for d in hosts:
            if s is d:
                continue
            ports = sorted(ports_base | set(getattr(d, "services", ())))
            res = {}
            net.last_drops = []
            icmp = net.ping(s.name, d.primary.ip)["received"] > 0
            drops = list(net.last_drops) if hasattr(net, "last_drops") else []
            for p in ports:
                res[p] = net.probe_tcp(s.name, d.primary.ip, p, fresh=False)
                if res[p] == "blocked" and not drops:
                    drops = list(net.last_drops)
            reach = icmp or any(v != "blocked" for v in res.values())
            sl, dl = getattr(s, "level", None), getattr(d, "level", None)
            allow = _allowed(policy, sl, dl) if policy.get("levels") else "any"
            cell = {"src": s.name, "dst": d.name, "src_level": sl, "dst_level": dl,
                    "icmp": icmp, "tcp": {str(p): v for p, v in res.items()}, "reach": reach,
                    "policy": "any" if allow == "any" else (sorted(map(str, allow)) if allow else "deny"),
                    "why_blocked": [] if reach else drops[:2]}
            cells.append(cell)
            if policy.get("levels") and allow != "any":
                bad = [str(p) for p, v in res.items() if v != "blocked" and (allow is None or p not in allow)]
                if icmp and (allow is None or "icmp" not in allow):
                    bad.append("icmp")
                if bad:
                    leaks.append({"src": s.name, "dst": d.name, "src_level": sl, "dst_level": dl, "open": bad})
                if allow:
                    miss = [str(p) for p in allow if p != "icmp" and res.get(p, "blocked") == "blocked"
                            and p in set(getattr(d, "services", ()))]
                    if miss:
                        broken.append({"src": s.name, "dst": d.name, "blocked": miss})
    return {"hosts": [{"name": h.name, "ip": h.primary.ip, "level": getattr(h, "level", None),
                       "os": getattr(h, "os", None)} for h in hosts],
            "cells": cells, "leaks": leaks, "broken": broken}


def static_findings(sb, policy: Optional[dict] = None) -> List[dict]:
    """Risky configuration spotted without sending traffic."""
    net, out = sb.net, []
    policy = policy or {}
    protected = set(policy.get("protected", []))
    # VLAN -> levels of hosts on its access ports (only direct neighbours)
    vlan_levels: Dict[tuple, set] = {}
    for d in net.devices.values():
        if d.kind != "switch":
            continue
        for i in d.interfaces.values():
            if i.link and i.mode == "access":
                o = i.link.other_end(i)
                lvl = getattr(o.device, "level", None)
                if lvl:
                    vlan_levels.setdefault((d.name, i.vlan), set()).add(lvl)
    all_vlan_levels: Dict[int, set] = {}
    for (_, v), ls in vlan_levels.items():
        all_vlan_levels.setdefault(v, set()).update(ls)
    for d in net.devices.values():
        if d.kind == "switch":
            for i in d.interfaces.values():
                if i.link is None:
                    if i.enabled and i.mode == "access" and (all_vlan_levels.get(i.vlan, set()) & protected):
                        out.append({"code": "open_port_in_protected_vlan", "severity": "warn",
                                    "device": d.name, "port": i.name, "vlan": i.vlan})
                    continue
                if i.mode in ("trunk", "hybrid"):
                    o = i.link.other_end(i)
                    if i.mode == "trunk" and i.allowed_vlans is None:
                        out.append({"code": "trunk_allows_all", "severity": "warn",
                                    "device": d.name, "port": i.name})
                    if o.device.kind == "switch" and i.mode == "trunk" and o.mode == "trunk" and o.vlan != i.vlan and d.name < o.device.name:
                        out.append({"code": "native_vlan_mismatch", "severity": "bad", "device": d.name,
                                    "port": i.name, "peer": f"{o.device.name}:{o.name}",
                                    "vlans": [i.vlan, o.vlan]})
                    if o.device.kind == "switch" and o.mode == "access":
                        out.append({"code": "trunk_mode_mismatch", "severity": "warn", "device": d.name,
                                    "port": i.name, "peer": f"{o.device.name}:{o.name}"})
                elif i.vlan in protected_vlans(all_vlan_levels, protected):
                    o = i.link.other_end(i)
                    if o.device.kind in ("homerouter", "ap"):
                        out.append({"code": "bridge_in_protected_vlan", "severity": "bad",
                                    "device": o.device.name, "switch": d.name, "port": i.name, "vlan": i.vlan})
        elif d.kind == "router":
            for i in d.interfaces.values():
                if not i.ip or not i.is_up:
                    continue
                net_ = i.network
                lv = {getattr(h, "level", None) for h in net.devices.values()
                      if h.kind == "host" and h.primary.ip and _in(h.primary.ip, net_)}
                if (lv & protected) and not (i.acl_in or i.acl_out) and not i.zone:
                    out.append({"code": "unfiltered_gateway", "severity": "warn",
                                "device": d.name, "port": i.name, "subnet": str(net_)})
    for d in net.devices.values():
        if d.kind == "homerouter" and any(i.link and i.name.startswith("LAN") and
                                          i.link.other_end(i).device.kind == "switch" for i in d.interfaces.values()):
            out.append({"code": "consumer_router_on_lan", "severity": "warn", "device": d.name})
    return out


def protected_vlans(all_vlan_levels, protected):
    return {v for v, ls in all_vlan_levels.items() if ls & protected}


def _in(ip, net_):
    import ipaddress
    try:
        return ipaddress.ip_address(ip) in net_
    except Exception:
        return False


def run(sb, policy: Optional[dict] = None) -> dict:
    r = reachability(sb, policy)
    r["findings"] = static_findings(sb, policy)
    r["summary"] = {"hosts": len(r["hosts"]), "leaks": len(r["leaks"]),
                    "broken": len(r["broken"]), "findings": len(r["findings"])}
    return r
