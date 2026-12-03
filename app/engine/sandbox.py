"""IT-helper sandbox layer: floor plan + physical cabling on top of the engine.

The engine knows nothing about metres, cable types or port media. This module
keeps that physical model (positions, routed cables, walls, copper vs fibre
ports) and decides whether a physical link comes up before the normal ``Network``
sees it. The UI talks to it only through the HTTP API (``/api/sandbox/*``).
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

from . import Network, wireless
from .cli import CLISession
from .models import DhcpPool

CABLE_TYPES: Dict[str, dict] = {
    "cat5e":    {"medium": "copper", "max_m": 100,   "label": "Cat5e copper"},
    "cat6":     {"medium": "copper", "max_m": 100,   "label": "Cat6 copper"},
    "fiber_mm": {"medium": "fiber",  "max_m": 550,   "label": "Multimode fibre (1000BASE-SX)"},
    "fiber_sm": {"medium": "fiber",  "max_m": 10000, "label": "Single-mode fibre (1000BASE-LX)"},
}
ROUTING_FACTOR = 1.3  # a JSON cable with no drawn route: straight line x 1.3
DEFAULT_PORTS = {"switch": 8, "router": 3}
PREFIX = {"host": "PC", "switch": "SW", "router": "R", "ap": "AP", "wifi-client": "WIFI"}


def polyline_length(points: List[Tuple[float, float]]) -> float:
    return sum(math.hypot(points[i + 1][0] - points[i][0], points[i + 1][1] - points[i][1])
               for i in range(len(points) - 1))


def _ccw(p, q, r) -> bool:
    return (r[1] - p[1]) * (q[0] - p[0]) > (q[1] - p[1]) * (r[0] - p[0])


def _cross(a, b, c, d) -> bool:
    return _ccw(a, c, d) != _ccw(b, c, d) and _ccw(a, b, c) != _ccw(a, b, d)


class SandboxError(ValueError):
    pass


class Sandbox:
    def __init__(self, floorplan: Optional[dict] = None):
        self.net = Network()
        self.pos: Dict[str, dict] = {}
        self.cables: List[dict] = []
        self.problems: List[dict] = []
        self.floorplan = floorplan or {"width_m": 60, "height_m": 35, "walls": []}

    # ------------------------------------------------------------ devices
    def next_name(self, kind: str) -> str:
        n = 1
        while f"{PREFIX[kind]}{n}" in self.net.devices:
            n += 1
        return f"{PREFIX[kind]}{n}"

    def add_device(self, d: dict):
        name, kind = d.get("name") or self.next_name(d["kind"]), d["kind"]
        x, y = float(d.get("x", 0)), float(d.get("y", 0))
        if name in self.net.devices:
            raise SandboxError(f"device {name} already exists")
        if kind == "host":
            dev = self.net.add_host(name)
        elif kind == "switch":
            dev = self.net.add_switch(name, d.get("ports", DEFAULT_PORTS["switch"]))
        elif kind == "router":
            dev = self.net.add_router(name, d.get("ports", DEFAULT_PORTS["router"]))
        elif kind == "ap":
            dev = self.net.add_ap(name, x, y)
            dev.band = d.get("band", "2.4")
            dev.channel = d.get("channel", dev.channel)
            dev.tx_power = d.get("tx_power", dev.tx_power)
            for ssid, cfg in d.get("ssids", {"office": {"auth": "open"}}).items():
                dev.ssids[ssid] = {"auth": cfg.get("auth", "open"), "psk": cfg.get("psk", ""),
                                   "vlan": cfg.get("vlan", 1), "hidden": False, "wmm": True}
        elif kind == "wifi-client":
            dev = self.net.add_wifi_client(name, x, y)
            for ssid, psk in d.get("profiles", {}).items():
                dev.profiles[ssid] = psk
        else:
            raise SandboxError(f"unknown kind {kind}")
        self.pos[name] = {"x": x, "y": y}
        # SFP (fibre) ports: last two on a switch, last one on a router, unless overridden
        names = list(dev.interfaces)
        if "fiber_ports" in d:
            dev.fiber_ports = set(d["fiber_ports"])
        elif kind == "switch":
            dev.fiber_ports = set(names[-2:]) if len(names) > 2 else set()
        elif kind == "router":
            dev.fiber_ports = set(names[-1:]) if len(names) > 2 else set()
        else:
            dev.fiber_ports = set()
        if kind == "host":
            dev.primary.enabled = True
            if d.get("ip"):
                dev.primary.set_ip(d["ip"], str(d.get("prefix", 24)))
            if d.get("gateway"):
                dev.gateway = d["gateway"]
        for iname, icfg in d.get("interfaces", {}).items():
            i = dev.get_interface(iname)
            if i is None:
                self.problems.append({"device": name, "error": f"no interface {iname}"})
                continue
            i.enabled = icfg.get("enabled", True)
            if icfg.get("ip"):
                i.set_ip(icfg["ip"], str(icfg.get("prefix", 24)))
            if icfg.get("dhcp_snoop_trust"):
                i.dhcp_snoop_trust = True
        for pname, p in d.get("dhcp_pools", {}).items():
            dev.dhcp_pools[pname] = DhcpPool(name=pname, network=p["network"], prefix=p["prefix"],
                                             gateway=p.get("gateway"), dns=p.get("dns"))
        if d.get("dhcp_snooping") and kind == "switch":
            self.cli(name, "enable", "configure terminal", "ip dhcp snooping",
                     "ip dhcp snooping vlan 1", "end")
        return dev

    def cli(self, name, *cmds):
        s = CLISession(self.net.devices[name], self.net)
        return [s.execute(c) for c in cmds]

    def move(self, name: str, x: float, y: float):
        if name not in self.pos:
            raise SandboxError("no such device")
        self.pos[name] = {"x": x, "y": y}
        dev = self.net.devices[name]
        if hasattr(dev, "x"):
            dev.x, dev.y = x, y

    def set_ip(self, name: str, iface: str, ip: str, prefix: int = 24, gateway: str = ""):
        dev = self.net.devices.get(name)
        i = dev.get_interface(iface) if dev else None
        if i is None:
            raise SandboxError("no such interface")
        try:
            i.set_ip(ip, str(prefix))
        except Exception as exc:  # bad address
            raise SandboxError(f"bad address: {exc}")
        if gateway and dev.kind == "host":
            dev.gateway = gateway

    def remove_device(self, name: str):
        if name not in self.net.devices:
            raise SandboxError("no such device")
        for c in [c for c in self.cables if name in (c["a"], c["b"])]:
            self.remove_cable(c["a"], c["a_if"])
        del self.net.devices[name]
        self.pos.pop(name, None)

    # -------------------------------------------------------------- ports
    @staticmethod
    def port_medium(dev, iface: str) -> str:
        return "fiber" if iface in getattr(dev, "fiber_ports", ()) else "copper"

    def ports(self, name: str) -> List[dict]:
        dev = self.net.devices.get(name)
        if dev is None:
            raise SandboxError("no such device")
        out = []
        for iname, i in dev.interfaces.items():
            if dev.kind == "wifi-client":
                continue  # radio, not a cable port
            peer = None
            if i.link:
                o = i.link.other_end(i)
                peer = f"{o.device.name}:{o.name}"
            out.append({"name": iname, "medium": self.port_medium(dev, iname),
                        "occupied": i.link is not None, "peer": peer})
        return out

    # ------------------------------------------------------------- cables
    def add_cable(self, a, a_if, b, b_if, ctype="cat6", route=None, length_m=None):
        info = CABLE_TYPES.get(ctype)
        if info is None:
            raise SandboxError(f"unknown cable type {ctype}")
        if a == b:
            raise SandboxError("cannot connect a device to itself")
        for d, i in ((a, a_if), (b, b_if)):
            dev = self.net.devices.get(d)
            if dev is None:
                raise SandboxError(f"unknown device {d}")
            ifc = dev.get_interface(i)
            if ifc is None or dev.kind == "wifi-client":
                raise SandboxError(f"{d} has no cable port {i}")
            if ifc.link:
                raise SandboxError(f"{d} {ifc.name} is already in use")
            if self.port_medium(dev, ifc.name) != info["medium"]:
                raise SandboxError(f"{d} {ifc.name} is a {self.port_medium(dev, ifc.name)} port; "
                                   f"{info['label']} needs a {info['medium']} port")
        a_if = self.net.devices[a].get_interface(a_if).name
        b_if = self.net.devices[b].get_interface(b_if).name
        link = self.net.connect(a, a_if, b, b_if)
        link.a.enabled = link.b.enabled = True
        entry = {"a": a, "a_if": a_if, "b": b, "b_if": b_if, "type": ctype,
                 "medium": info["medium"], "max_m": info["max_m"],
                 "route": [{"x": float(p["x"]), "y": float(p["y"])} for p in (route or [])],
                 "fixed_length": length_m}
        entry["_link"] = link
        self.cables.append(entry)
        self.refresh()
        return entry

    def remove_cable(self, a, a_if):
        for c in self.cables:
            if (c["a"] == a and c["a_if"] == a_if) or (c["b"] == a and c["b_if"] == a_if):
                l = c["_link"]
                l.a.link = l.b.link = None
                self.net.links = [x for x in self.net.links if x is not l]
                self.cables.remove(c)
                return
        raise SandboxError("no cable on that port")

    def cable_points(self, c) -> List[Tuple[float, float]]:
        pa, pb = self.pos[c["a"]], self.pos[c["b"]]
        return [(pa["x"], pa["y"])] + [(p["x"], p["y"]) for p in c["route"]] + [(pb["x"], pb["y"])]

    def wall_loss(self, a: dict, b: dict) -> float:
        total = 0.0
        for w in self.floorplan.get("walls", []):
            if _cross((a["x"], a["y"]), (b["x"], b["y"]), (w["x1"], w["y1"]), (w["x2"], w["y2"])):
                total += float(w.get("loss_db", 6))
        return total

    # ------------------------------------------------------------- report
    def refresh(self) -> dict:
        cables = []
        for c in self.cables:
            pts = self.cable_points(c)
            if c["fixed_length"] is not None:
                length = float(c["fixed_length"])
            elif c["route"]:
                length = round(polyline_length(pts), 1)  # drawn route: exact path length
            else:
                length = round(polyline_length(pts) * ROUTING_FACTOR, 1)
            ok = length <= c["max_m"]
            c["_link"].up = ok
            e = {k: v for k, v in c.items() if not k.startswith("_") and k != "fixed_length"}
            e.update(length_m=length, ok=ok, points=[{"x": x, "y": y} for x, y in pts])
            if not ok:
                e["reason"] = (f"{CABLE_TYPES[c['type']]['label']} run of {length} m exceeds the "
                               f"{c['max_m']} m limit; link is down")
            cables.append(e)
        aps = [d for d in self.net.devices.values() if d.kind == "ap"]
        wifi = []
        for dev in self.net.devices.values():
            if dev.kind != "wifi-client":
                continue
            dev.wall_loss = {ap.name: self.wall_loss(self.pos[dev.name], self.pos[ap.name]) for ap in aps}
            res = wireless.associate(self.net, dev.name)
            wifi.append({"client": dev.name, "ok": res.get("ok", False), "ap": res.get("ap"),
                         "rssi": res.get("rssi"), "error": res.get("error")})
        placed = []
        for dev in self.net.devices.values():
            e = {"name": dev.name, "kind": dev.kind, **self.pos[dev.name]}
            if dev.kind == "ap":
                e["coverage_m"] = wireless.coverage_radius(dev)
                e["band"] = dev.band
            placed.append(e)
        return {"devices": placed, "cables": cables, "wifi": wifi, "problems": self.problems,
                "floorplan": self.floorplan}

    # --------------------------------------------------------------- load
    @classmethod
    def from_spec(cls, spec: dict) -> "Sandbox":
        sb = cls(spec.get("floorplan"))
        sb.floorplan.setdefault("walls", [])
        for d in spec.get("devices", []):
            try:
                sb.add_device(d)
            except SandboxError as exc:
                sb.problems.append({"device": d.get("name"), "error": str(exc)})
        for c in spec.get("cables", []):
            try:
                sb.add_cable(c["a"], c["a_if"], c["b"], c["b_if"], c.get("type", "cat6"),
                             c.get("route"), c.get("length_m"))
            except (SandboxError, ValueError, KeyError) as exc:
                sb.problems.append({"cable": f'{c.get("a")}-{c.get("b")}', "error": str(exc)})
        return sb


def build(spec: dict):
    sb = Sandbox.from_spec(spec)
    return sb.net, sb.pos, sb.refresh()
