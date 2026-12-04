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
PREFIX = {"host": "PC", "switch": "SW", "router": "R", "homerouter": "HOME", "ap": "AP", "wifi-client": "WIFI",
          "poeswitch": "PSW", "ipcam": "CAM", "ipphone": "PHONE", "custom": "DEV"}

# Power over Ethernet. class_w is what the switch reserves for the port (like a real
# switch, it reserves by class, not by what the device really draws); draw_w is the
# real consumption shown to the user. Source: IEEE 802.3af (15.4 W), at (30 W), bt (60 W).
POE_STANDARDS = {"af": 15.4, "at": 30.0, "bt": 60.0}
POE_DEFAULTS = {  # kind -> (class_w, draw_w)
    "ipcam": (12.95, 6.5), "ipphone": (6.49, 3.5), "ap": (30.0, 14.0), "custom": (15.4, 8.0),
}
POE_SWITCH_BUDGET_W = 120.0
POE_PORT_MAX_W = 30.0


def polyline_length(points: List[Tuple[float, float]]) -> float:
    return sum(math.hypot(points[i + 1][0] - points[i][0], points[i + 1][1] - points[i][1])
               for i in range(len(points) - 1))


def _ccw(p, q, r) -> bool:
    return (r[1] - p[1]) * (q[0] - p[0]) > (q[1] - p[1]) * (r[0] - p[0])


def _cross(a, b, c, d) -> bool:
    return _ccw(a, c, d) != _ccw(b, c, d) and _ccw(a, b, c) != _ccw(a, b, d)


class SandboxError(ValueError):
    """User-facing error. ``code`` + ``params`` let a UI translate it; ``str()`` is English."""

    def __init__(self, message: str, code: str = "error", **params):
        super().__init__(message)
        self.code, self.params = code, params


class Sandbox:
    def __init__(self, floorplan: Optional[dict] = None):
        self.policy: Optional[dict] = None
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
        role = d["kind"]
        kind = {"poeswitch": "switch", "ipcam": "host", "ipphone": "host"}.get(role, role)
        name = d.get("name") or self.next_name(role)
        x, y = float(d.get("x", 0)), float(d.get("y", 0))
        if name in self.net.devices:
            raise SandboxError(f"device {name} already exists", "device_exists", device=name)
        if kind == "host":
            dev = self.net.add_host(name)
        elif kind == "switch":
            dev = self.net.add_switch(name, d.get("ports", DEFAULT_PORTS["switch"]))
        elif kind == "router":
            dev = self.net.add_router(name, d.get("ports", DEFAULT_PORTS["router"]))
        elif kind == "homerouter":
            dev = self.net.add_homerouter(name)
            dev.dhcp_enabled = bool(d.get("dhcp_enabled", True))  # consumer routers ship with DHCP ON
            dev.lan_ip = d.get("lan_ip", dev.lan_ip)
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
            raise SandboxError(f"unknown kind {kind}", "unknown_kind", kind=kind)
        self.pos[name] = {"x": x, "y": y}
        dev.role = role if role != kind else None
        self._setup_poe(dev, d, role)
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
        if "boot_s" in d:
            dev.boot_s = float(d["boot_s"])
        dev.level = d.get("level")
        dev.os = d.get("os")
        if kind == "host":
            dev.services = set(int(p) for p in d.get("services", []))
            dev.dhcp_enabled = bool(d.get("dhcp", not d.get("ip")))
            dev.addr_source = "none" if dev.dhcp_enabled else "static"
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

    def _setup_poe(self, dev, d: dict, role: str):
        """PoE source (switch) and powered-device (camera, phone, AP) settings."""
        if role == "poeswitch" or d.get("poe_budget_w") is not None:
            if dev.kind not in ("switch", "router"):
                raise SandboxError(f"{dev.name}: only a switch or router can supply PoE", "poe_source_kind", device=dev.name)
            dev.poe_src = {"budget_w": float(d.get("poe_budget_w", POE_SWITCH_BUDGET_W)),
                           "port_max_w": float(d.get("poe_port_max_w", POE_PORT_MAX_W)),
                           "ports": set(d["poe_ports"]) if d.get("poe_ports") else None}
        else:
            dev.poe_src = None
        mode = d.get("power") or ("poe" if role in ("ipcam", "ipphone") else "adapter")
        if mode not in ("poe", "adapter"):
            raise SandboxError(f"{dev.name}: power must be 'poe' or 'adapter'", "bad_power", device=dev.name)
        cw, dw = POE_DEFAULTS.get(role, (15.4, 8.0))
        if d.get("poe_standard") in POE_STANDARDS and "poe_class_w" not in d:
            cw = POE_STANDARDS[d["poe_standard"]]
        cw = float(d.get("poe_class_w", cw))
        dw = float(d.get("poe_draw_w", min(dw, cw)))
        dev.power = {"mode": mode, "class_w": cw, "draw_w": min(dw, cw)}
        dev.powered = True

    def _poe_pass(self, cables: List[dict]) -> dict:
        """Decide which powered devices get power. Mutates link.up of unpowered devices
        (no power means no link) and returns the per-device power report."""
        by_end: Dict[Tuple[str, str], dict] = {}
        for c in cables:
            by_end[(c["a"], c["a_if"])] = c
            by_end[(c["b"], c["b_if"])] = c
        state: Dict[str, dict] = {}
        for dev in self.net.devices.values():
            pw = getattr(dev, "power", None)
            if pw is None or dev.kind == "wifi-client" and pw["mode"] != "poe":
                continue
            state[dev.name] = {"mode": pw["mode"], "class_w": pw["class_w"], "draw_w": pw["draw_w"],
                               "state": "on", "source": None, "reason": None}
        # sources: allocate in port order until the budget is gone
        sources = {}
        for dev in self.net.devices.values():
            src = getattr(dev, "poe_src", None)
            if not src:
                continue
            left, used, drawn, ports = src["budget_w"], 0.0, 0.0, []
            for iname, i in dev.interfaces.items():
                if i.parent is not None or self.port_medium(dev, iname) != "copper":
                    continue
                if src["ports"] is not None and iname not in src["ports"]:
                    continue
                c = by_end.get((dev.name, iname))
                if c is None:
                    continue
                other, oif = (c["b"], c["b_if"]) if c["a"] == dev.name else (c["a"], c["a_if"])
                pd = self.net.devices[other]
                pw = getattr(pd, "power", None)
                if not pw or pw["mode"] != "poe":
                    continue
                e = {"port": iname, "device": other, "class_w": pw["class_w"], "draw_w": pw["draw_w"], "state": "on", "reason": None}
                if not c.get("_len_ok", True):
                    e.update(state="off", reason="link_down")
                elif pw["class_w"] > src["port_max_w"]:
                    e.update(state="off", reason="port_limit")
                elif pw["class_w"] > left + 1e-9:
                    e.update(state="off", reason="budget")
                else:
                    left -= pw["class_w"]; used += pw["class_w"]; drawn += pw["draw_w"]
                ports.append(e)
                state[other].update(state=e["state"], reason=e["reason"], source=f"{dev.name} {iname}")
            sources[dev.name] = {"budget_w": src["budget_w"], "port_max_w": src["port_max_w"],
                                 "allocated_w": round(used, 2), "draw_w": round(drawn, 2),
                                 "free_w": round(src["budget_w"] - used, 2), "ports": ports}
        for name, st in state.items():
            if st["mode"] != "poe" or st["source"]:
                continue
            c = next((c for c in cables if name in (c["a"], c["b"])), None)
            st.update(state="off", reason="no_cable" if c is None else "no_poe")
            if c is not None:
                o = c["b"] if c["a"] == name else c["a"]
                st["source"] = o
        for name, st in state.items():
            dev = self.net.devices[name]
            dev.powered = st["state"] == "on"
            if not dev.powered:
                for c in cables:
                    if name in (c["a"], c["b"]):
                        c["_link"].up = False
                        c["_power_off"] = name
        return {"devices": state, "sources": sources}

    def config(self, name, lines):
        """Run CLI configuration lines (as typed after 'configure terminal')."""
        s = CLISession(self.net.devices[name], self.net)
        s.execute("enable"); s.execute("configure terminal")
        for line in lines:
            if line.startswith(("interface", "router ", "ip access-list", "vlan")) and s.mode != "config":
                s.execute("exit")
            out = s.execute(line)
            if isinstance(out, str) and out.startswith("%"):
                self.problems.append({"device": name, "error": f"{line}: {out}"})
        s.execute("end")

    def trace(self, src: str, dst: str, port=None) -> dict:
        """One real probe src -> dst (ICMP, or TCP when a port is given) with the path and the drop reason."""
        for n in (src, dst):
            if n not in self.net.devices or self.net.devices[n].kind != "host":
                raise SandboxError("trace needs two hosts", "trace_hosts")
        ip = self.net.devices[dst].primary.ip
        if not ip:
            raise SandboxError("destination has no address", "no_address", device=dst)
        self.net.last_drops = []
        if port in (None, "", "icmp"):
            r = self.net.ping(src, ip)
            result = "reply" if r.get("received") else "blocked"
        else:
            result = self.net.probe_tcp(src, ip, int(port))
        path = []
        for c in self.net.last_capture:
            if not path or path[-1] != c.src_device:
                path.append(c.src_device)
        return {"src": src, "dst": dst, "dst_ip": ip, "port": port or "icmp", "result": result,
                "path": path, "drops": self.net.last_drops[:3]}

    def audit(self):
        from . import audit as audit_mod
        return audit_mod.run(self, self.policy)

    def cli(self, name, *cmds):
        s = CLISession(self.net.devices[name], self.net)
        return [s.execute(c) for c in cmds]

    def move(self, name: str, x: float, y: float):
        if name not in self.pos:
            raise SandboxError("no such device", "no_device")
        self.pos[name] = {"x": x, "y": y}
        dev = self.net.devices[name]
        if hasattr(dev, "x"):
            dev.x, dev.y = x, y

    def set_ip(self, name: str, iface: str, ip: str, prefix: int = 24, gateway: str = ""):
        dev = self.net.devices.get(name)
        i = dev.get_interface(iface) if dev else None
        if i is None:
            raise SandboxError("no such interface", "no_interface")
        try:
            i.set_ip(ip, str(prefix))
        except Exception as exc:  # bad address
            raise SandboxError(f"bad address: {exc}", "bad_address")
        if gateway and dev.kind == "host":
            dev.gateway = gateway

    def set_power(self, name: str, mode: str, class_w=None, draw_w=None):
        """Switch a device between PoE and its own adapter (or change its demand)."""
        dev = self.net.devices.get(name)
        if dev is None:
            raise SandboxError("no such device", "no_device", device=name)
        if mode not in ("poe", "adapter"):
            raise SandboxError("power must be 'poe' or 'adapter'", "bad_power", device=name)
        if not hasattr(dev, "power") or dev.kind == "wifi-client":
            raise SandboxError(f"{name} cannot be powered over Ethernet", "no_poe_device", device=name)
        dev.power["mode"] = mode
        if class_w is not None:
            dev.power["class_w"] = float(class_w)
            dev.power["draw_w"] = min(float(draw_w if draw_w is not None else dev.power["draw_w"]), float(class_w))

    def set_poe_budget(self, name: str, budget_w: float):
        dev = self.net.devices.get(name)
        if dev is None:
            raise SandboxError("no such device", "no_device", device=name)
        if budget_w < 0 or budget_w > 2000:
            raise SandboxError("budget must be 0 to 2000 W", "bad_budget", device=name)
        if getattr(dev, "poe_src", None):
            dev.poe_src["budget_w"] = float(budget_w)
        elif dev.kind in ("switch", "router"):
            dev.poe_src = {"budget_w": float(budget_w), "port_max_w": POE_PORT_MAX_W, "ports": None}
            dev.role = dev.role or ("poeswitch" if dev.kind == "switch" else None)
        else:
            raise SandboxError(f"{name} cannot supply PoE", "poe_source_kind", device=name)

    def remove_device(self, name: str):
        if name not in self.net.devices:
            raise SandboxError("no such device", "no_device")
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
            raise SandboxError("no such device", "no_device")
        out = []
        for iname, i in dev.interfaces.items():
            if i.parent is not None:
                continue  # router sub-interface: not a cable port
            if dev.kind == "wifi-client":
                continue  # radio, not a cable port
            if dev.kind == "homerouter" and iname == "WAN":
                pass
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
            raise SandboxError(f"unknown cable type {ctype}", "unknown_cable", type=ctype)
        if a == b:
            raise SandboxError("cannot connect a device to itself", "self_connect")
        for d, i in ((a, a_if), (b, b_if)):
            dev = self.net.devices.get(d)
            if dev is None:
                raise SandboxError(f"unknown device {d}", "no_device", device=d)
            ifc = dev.get_interface(i)
            if ifc is None or dev.kind == "wifi-client":
                raise SandboxError(f"{d} has no cable port {i}", "no_port", device=d, port=i)
            if ifc.link:
                raise SandboxError(f"{d} {ifc.name} is already in use", "port_in_use", device=d, port=ifc.name)
            if self.port_medium(dev, ifc.name) != info["medium"]:
                raise SandboxError(f"{d} {ifc.name} is a {self.port_medium(dev, ifc.name)} port; "
                                   f"{info['label']} needs a {info['medium']} port", "wrong_medium",
                                   device=d, port=ifc.name, port_medium=self.port_medium(dev, ifc.name),
                                   cable=ctype, cable_medium=info["medium"])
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
        raise SandboxError("no cable on that port", "no_cable")

    def cable_points(self, c) -> List[Tuple[float, float]]:
        pa, pb = self.pos[c["a"]], self.pos[c["b"]]
        return [(pa["x"], pa["y"])] + [(p["x"], p["y"]) for p in c["route"]] + [(pb["x"], pb["y"])]

    def wall_loss(self, a: dict, b: dict) -> float:
        total = 0.0
        for w in self.floorplan.get("walls", []):
            if _cross((a["x"], a["y"]), (b["x"], b["y"]), (w["x1"], w["y1"]), (w["x2"], w["y2"])):
                total += float(w.get("loss_db", 6))
        return total

    # --------------------------------------------------------------- DHCP
    def dhcp_servers(self) -> List[dict]:
        out = []
        for d in self.net.devices.values():
            if d.kind == "homerouter" and d.dhcp_enabled:
                out.append({"device": d.name, "kind": d.kind, "ip": d.lan_ip,
                            "subnet": f"{d.lan_ip}/{d.lan_prefix}", "consumer": True})
            elif d.kind == "router" and getattr(d, "dhcp_pools", None):
                for i in d.interfaces.values():
                    if i.ip and self.net._find_pool(d, i):
                        out.append({"device": d.name, "kind": d.kind, "ip": i.ip,
                                    "subnet": f"{i.network}", "consumer": False})
        return out

    def dhcp_view(self) -> dict:
        """Everything an admin needs to answer 'who is handing out addresses?'."""
        clients = []
        for d in self.net.devices.values():
            if d.kind != "host":
                continue
            lease = d.dhcp_lease or {}
            clients.append({"host": d.name, "ip": d.primary.ip, "prefix": d.primary.prefix,
                            "source": d.addr_source, "server": lease.get("server"),
                            "server_ip": lease.get("server_ip"), "gateway": d.gateway})
        servers = self.dhcp_servers()
        for sv in servers:
            sv["clients"] = sum(1 for c in clients if c["server"] == sv["device"])
        answering = sorted({o["server_name"] for r in self.net.dhcp_log for o in r["offers"]})
        alerts = []
        subnets = {c["ip"].rsplit(".", 1)[0] for c in clients if c["source"] == "dhcp" and c["ip"]}
        if len(answering) > 1:
            alerts.append({"code": "multi_server", "servers": answering})
        if len(subnets) > 1:
            alerts.append({"code": "mixed_subnets", "subnets": sorted(subnets)})
        apipa = [c["host"] for c in clients if c["source"] == "apipa"]
        if apipa:
            alerts.append({"code": "apipa", "hosts": apipa})
        for sv in servers:
            if sv["consumer"]:
                alerts.append({"code": "consumer_router", "device": sv["device"]})
                if sv["clients"]:
                    alerts.append({"code": "clients_on_consumer", "device": sv["device"],
                                   "hosts": [c["host"] for c in clients if c["server"] == sv["device"]]})
        return {"clients": clients, "servers": servers, "alerts": alerts, "log": self.net.dhcp_log[-60:]}

    def probe(self, host: str) -> dict:
        """Who answers a DHCP Discover from this host? (does not change the host)"""
        r = self.net.dhcp_discover(host)
        if r is None:
            raise SandboxError("host is not connected", "probe_failed")
        return {"host": host, "offers": r["offers"]}

    def power_cycle(self, names=None):
        for n in names or []:
            if n not in self.net.devices:
                raise SandboxError("no such device", "no_device", device=n)
        return self.net.power_cycle(names)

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
            c["_len_ok"] = ok
            c.pop("_power_off", None)
            c["_length"] = length
            c["_pts"] = pts
            cables.append(c)
        power = self._poe_pass(cables)
        cables = []
        for c in self.cables:
            length, pts, ok = c["_length"], c["_pts"], c["_len_ok"]
            e = {k: v for k, v in c.items() if not k.startswith("_") and k != "fixed_length"}
            e.update(length_m=length, ok=ok, points=[{"x": x, "y": y} for x, y in pts])
            if c.get("_power_off"):
                e["power_off"] = c["_power_off"]
            if not ok:
                e["reason_code"] = "too_long"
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
            e = {"name": dev.name, "kind": dev.kind, **self.pos[dev.name],
                 "level": getattr(dev, "level", None), "os": getattr(dev, "os", None)}
            if getattr(dev, "role", None):
                e["kind"] = dev.role
            if dev.name in power["devices"] and power["devices"][dev.name]["mode"] == "poe":
                e["power"] = power["devices"][dev.name]
            if dev.name in power["sources"]:
                e["poe"] = power["sources"][dev.name]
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
        sb.policy = spec.get("policy")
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
        for d in spec.get("devices", []):
            if d.get("config") and d.get("name") in sb.net.devices:
                sb.config(d["name"], d["config"])
        return sb


def build(spec: dict):
    sb = Sandbox.from_spec(spec)
    return sb.net, sb.pos, sb.refresh()
