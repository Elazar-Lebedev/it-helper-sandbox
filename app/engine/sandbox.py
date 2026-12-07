"""IT-helper sandbox layer: floor plan + physical cabling on top of the engine.

The engine knows nothing about metres, cable types or port media. This module
keeps that physical model (positions, routed cables, walls, copper vs fibre
ports) and decides whether a physical link comes up before the normal ``Network``
sees it. The UI talks to it only through the HTTP API (``/api/sandbox/*``).
"""

from __future__ import annotations

import ipaddress
import math
from typing import Dict, List, Optional, Tuple

from . import Network, wireless
from .cli import CLISession
from .models import DhcpPool, Interface

CABLE_TYPES: Dict[str, dict] = {
    "cat5e":    {"medium": "copper", "max_m": 100,   "label": "Cat5e copper"},
    "cat6":     {"medium": "copper", "max_m": 100,   "label": "Cat6 copper"},
    "fiber_mm": {"medium": "fiber",  "max_m": 550,   "label": "Multimode fibre (1000BASE-SX)"},
    "fiber_sm": {"medium": "fiber",  "max_m": 10000, "label": "Single-mode fibre (1000BASE-LX)"},
}
ROUTING_FACTOR = 1.3  # a JSON cable with no drawn route: straight line x 1.3
DEFAULT_PORTS = {"switch": 8, "router": 3}
PREFIX = {"host": "PC", "switch": "SW", "router": "R", "homerouter": "HOME", "ap": "AP", "wifi-client": "WIFI",
          "poeswitch": "PSW", "mswitch": "MSW", "internet": "INET", "ipcam": "CAM", "ipphone": "PHONE", "custom": "DEV"}

# Power over Ethernet. class_w is what the switch reserves for the port (like a real
# switch, it reserves by class, not by what the device really draws); draw_w is the
# real consumption shown to the user. Source: IEEE 802.3af (15.4 W), at (30 W), bt (60 W).
POE_STANDARDS = {"af": 15.4, "at": 30.0, "bt": 60.0}
POE_DEFAULTS = {  # kind -> (class_w, draw_w)
    "ipcam": (12.95, 6.5), "ipphone": (6.49, 3.5), "ap": (30.0, 14.0), "custom": (15.4, 8.0),
}
CUSTOM_ICONS = ["pc", "laptop", "server", "nas", "printer", "camera", "phone", "display", "sensor", "plc",
                "switch", "router", "ap", "tablet", "scanner", "speaker"]
SPEEDS = ["10M", "100M", "1G", "2.5G", "5G", "10G", "25G", "40G", "100G"]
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
        custom = None
        if role == "custom":
            custom = self.normalize_custom(d.get("custom") or {}, d.get("name") or "")
            d = self._custom_to_spec(d, custom)
        kind = {"poeswitch": "switch", "mswitch": "switch", "ipcam": "host", "ipphone": "host"}.get(role, role)
        if custom:
            kind = d["_base"]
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
        elif kind == "internet":
            dev = self.net.add_internet(name)
            if d.get("ip"):
                dev.primary.set_ip(d["ip"], str(d.get("prefix", 24)))
            if d.get("answers"):
                dev.answers = dict(d["answers"])
        elif kind == "homerouter":
            dev = self.net.add_homerouter(name)
            dev.dhcp_enabled = bool(d.get("dhcp_enabled", True))  # consumer routers ship with DHCP ON
            dev.lan_ip = d.get("lan_ip", dev.lan_ip)
            dev.lan_prefix = int(d.get("lan_prefix", dev.lan_prefix))
            if d.get("dhcp_range"):
                base = int(ipaddress.ip_network(f"{dev.lan_ip}/{dev.lan_prefix}", strict=False).network_address)
                dev.pool_start = int(ipaddress.ip_address(d["dhcp_range"][0])) - base
                dev.pool_end = int(ipaddress.ip_address(d["dhcp_range"][1])) - base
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
        if role == "mswitch" or (custom and custom.get("managed") and kind == "switch"):
            dev.svi = Interface("Vlan1", enabled=True)
            dev.svi.device = dev
        dev.role = role if role != kind else None
        dev.custom = custom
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
        if custom:
            dev.fiber_ports = set(d["fiber_ports"]) if "fiber_ports" in d else self._custom_fiber(dev, custom)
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
                                             gateway=p.get("gateway"), dns=p.get("dns"),
                                             range_start=(p.get("range") or [None, None])[0],
                                             range_end=(p.get("range") or [None, None])[1])
        if d.get("dhcp_snooping") and kind == "switch":
            self.cli(name, "enable", "configure terminal", "ip dhcp snooping",
                     "ip dhcp snooping vlan 1", "end")
        return dev

    @staticmethod
    def normalize_custom(c: dict, name: str = "") -> dict:
        """Validate a custom-device definition ("stack") and fill defaults."""
        def bad(msg, code, **p):
            raise SandboxError(msg, code, **p)
        label = str(c.get("label") or name or "").strip()
        if not label or len(label) > 40:
            bad("custom device needs a name of 1 to 40 characters", "custom_name")
        icon = c.get("icon", "pc")
        if icon not in CUSTOM_ICONS:
            bad(f"unknown icon {icon}", "custom_icon", icon=icon)
        role = c.get("role", "endpoint")
        if role not in ("endpoint", "switch", "router"):
            bad(f"unknown role {role}", "custom_role", role=role)
        wifi = c.get("wifi", "none")
        if wifi not in ("none", "client", "ap"):
            bad(f"unknown wifi mode {wifi}", "custom_wifi", wifi=wifi)
        ports = c.get("ports") or {}
        rj = ports.get("rj45") or {}
        fb = ports.get("fiber") or {}
        n_fb = int(fb.get("count", 0))
        n_rj = int(rj.get("count", 1 if role == "endpoint" and not n_fb and wifi == "none" else 0))
        if not (0 <= n_rj <= 48 and 0 <= n_fb <= 8):
            bad("port counts: RJ-45 0 to 48, fibre 0 to 8", "custom_ports")
        for sp in (rj.get("speed", "1G"), fb.get("speed", "1G")):
            if sp not in SPEEDS:
                bad(f"unknown speed {sp}", "custom_speed", speed=sp)
        if wifi == "client" and (n_rj or n_fb):
            bad("a Wi-Fi client has no cable ports in this simulator", "custom_wifi_wired")
        if wifi == "ap":
            if role != "endpoint":
                bad("an access point cannot also be a switch or router here", "custom_ap_role")
            n_rj, n_fb = 1, 0
        elif wifi == "none":
            if role == "endpoint":
                if n_rj + n_fb < 1:
                    bad("add at least one network port", "custom_no_ports")
                n_rj, n_fb = (1, 0) if n_rj else (0, 1)  # an endpoint has one NIC: copper or fibre
            elif n_rj + n_fb < 2:
                bad("a switch or router needs at least 2 ports", "custom_few_ports")
        poe = c.get("poe") or {}
        src = poe.get("source")
        if src:
            if role == "endpoint" or wifi != "none":
                bad("only a switch or router can supply PoE", "poe_source_kind", device=label)
            src = {"budget_w": float(src.get("budget_w", POE_SWITCH_BUDGET_W)), "port_max_w": float(src.get("port_max_w", POE_PORT_MAX_W))}
        pd = poe.get("powered")
        if pd:
            if wifi == "client" or n_rj == 0:
                bad("only a device with an RJ-45 port can take PoE", "custom_pd_port")
            pd = {"class_w": float(pd.get("class_w", 15.4)), "draw_w": float(pd.get("draw_w", 8.0))}
            pd["draw_w"] = min(pd["draw_w"], pd["class_w"])
        return {"label": label, "icon": icon, "role": role, "wifi": wifi,
                "ports": {"rj45": {"count": n_rj, "speed": rj.get("speed", "1G")},
                          "fiber": {"count": n_fb, "speed": fb.get("speed", "1G")}},
                "poe": {"source": src, "powered": pd},
                "bluetooth": bool(c.get("bluetooth", False)),
                "managed": bool(c.get("managed", False)) and role == "switch" and wifi == "none"}

    @staticmethod
    def _custom_to_spec(d: dict, c: dict) -> dict:
        d = dict(d)
        total = c["ports"]["rj45"]["count"] + c["ports"]["fiber"]["count"]
        if c["wifi"] == "client":
            d["_base"] = "wifi-client"
        elif c["wifi"] == "ap":
            d["_base"] = "ap"
        else:
            d["_base"] = {"endpoint": "host", "switch": "switch", "router": "router"}[c["role"]]
            if d["_base"] != "host":
                d["ports"] = total
        src = c["poe"]["source"]
        if src:
            d.setdefault("poe_budget_w", src["budget_w"])
            d.setdefault("poe_port_max_w", src["port_max_w"])
        if c["poe"]["powered"]:
            d.setdefault("power", "poe")
            d.setdefault("poe_class_w", c["poe"]["powered"]["class_w"])
            d.setdefault("poe_draw_w", c["poe"]["powered"]["draw_w"])
        d["_c"] = c
        return d

    @staticmethod
    def _custom_fiber(dev, c: dict):
        names = [n for n, i in dev.interfaces.items() if i.parent is None]
        nfb = c["ports"]["fiber"]["count"]
        if dev.kind == "host":
            return set(names[:1]) if nfb else set()
        return set(names[-nfb:]) if nfb else set()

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
        if i is None and dev is not None and dev.kind == "homerouter":
            i = object()
        if i is None:
            raise SandboxError("no such interface", "no_interface")
        try:
            net = ipaddress.ip_network(f"{ip}/{prefix}", strict=False)
            if dev.kind not in ("homerouter", "router"):
                i.set_ip(ip, str(prefix))
        except Exception as exc:  # bad address
            raise SandboxError(f"bad address: {exc}", "bad_address")
        if dev.kind == "homerouter":
            if net.prefixlen > 30 or ipaddress.ip_address(ip) in (net.network_address, net.broadcast_address):
                raise SandboxError("bad address", "bad_address")
            dev.lan_ip, dev.lan_prefix = ip, int(prefix)
            # keep the pool offsets when they still fit the new subnet, else fall back to a default range
            if dev.pool_end >= net.num_addresses - 1 or dev.pool_start < 1:
                dev.pool_start, dev.pool_end = ((100, 199) if net.num_addresses > 256
                                                else (max(2, net.num_addresses // 2), net.num_addresses - 2))
            dev.dhcp_leases.clear()
        elif dev.kind == "router":
            old = self.net._find_pool(dev, i) if i.ip else None
            oldnet = i.network
            i.set_ip(ip, str(prefix))
            if old is not None:   # the DHCP pool of this interface follows the router's new address
                if old.range_start:   # keep the range offsets when they fit the new subnet
                    o1 = int(ipaddress.ip_address(old.range_start)) - int(oldnet.network_address)
                    o2 = int(ipaddress.ip_address(old.range_end)) - int(oldnet.network_address)
                    if 1 <= o1 <= o2 < net.num_addresses - 1:
                        old.range_start = str(ipaddress.ip_address(int(net.network_address) + o1))
                        old.range_end = str(ipaddress.ip_address(int(net.network_address) + o2))
                    else:
                        old.range_start = old.range_end = None
                old.network, old.prefix = str(net.network_address), net.prefixlen
                if old.gateway:
                    old.gateway = ip
                dev.dhcp_leases[:] = [l for l in dev.dhcp_leases if l["pool"] != old.name]
        if gateway and dev.kind == "host":
            dev.gateway = gateway
        if dev.kind == "host":
            dev.dhcp_enabled = False
            dev.addr_source = "static"
            dev.dhcp_lease = None

    @staticmethod
    def _hr_range(dev):
        base = int(ipaddress.ip_network(f"{dev.lan_ip}/{dev.lan_prefix}", strict=False).network_address)
        return str(ipaddress.ip_address(base + dev.pool_start)), str(ipaddress.ip_address(base + dev.pool_end))

    def set_dhcp(self, name: str, enabled=None, start="", end="", iface="", gateway="", dns=""):
        """Home router: DHCP on/off and address range. Router: DHCP pool on one interface."""
        dev = self.net.devices.get(name)
        if dev is None or dev.kind not in ("homerouter", "router"):
            raise SandboxError("this device has no DHCP server", "no_dhcp_device", device=name)
        def ipv(x):
            try:
                return ipaddress.ip_address(x)
            except ValueError:
                raise SandboxError(f"bad address {x}", "bad_address")
        if dev.kind == "homerouter":
            net = ipaddress.ip_network(f"{dev.lan_ip}/{dev.lan_prefix}", strict=False)
            if start or end:
                a, b = ipv(start), ipv(end)
                if a not in net or b not in net or a in (net.network_address, net.broadcast_address) or b in (net.network_address, net.broadcast_address):
                    raise SandboxError("range must be inside the router subnet", "range_outside", subnet=str(net))
                if int(a) > int(b):
                    raise SandboxError("range start is after its end", "range_order")
                dev.pool_start, dev.pool_end = int(a) - int(net.network_address), int(b) - int(net.network_address)
                dev.dhcp_leases[:] = [l for l in dev.dhcp_leases if int(a) <= int(ipaddress.ip_address(l["ip"])) <= int(b)]
            if enabled is not None:
                dev.dhcp_enabled = bool(enabled)
            return
        i = dev.get_interface(iface)
        if i is None or not i.ip:
            raise SandboxError("give the interface an IP address first", "no_iface_ip")
        pool = self.net._find_pool(dev, i)
        if enabled is False:
            if pool is not None:
                del dev.dhcp_pools[pool.name]
                dev.dhcp_leases[:] = [l for l in dev.dhcp_leases if l["pool"] != pool.name]
            return
        if pool is None:
            pname = "SB-" + iface.replace("GigabitEthernet", "Gi").replace("/", "-")
            pool = DhcpPool(name=pname, network=str(i.network.network_address), prefix=i.network.prefixlen, gateway=i.ip)
            dev.dhcp_pools[pname] = pool
        if start or end:
            a, b = ipv(start), ipv(end)
            if a not in i.network or b not in i.network:
                raise SandboxError("range must be inside the interface subnet", "range_outside", subnet=str(i.network))
            if int(a) > int(b):
                raise SandboxError("range start is after its end", "range_order")
            pool.range_start, pool.range_end = str(a), str(b)
        if gateway:
            pool.gateway = str(ipv(gateway))
        if dns:
            pool.dns = str(ipv(dns))

    def renew(self, host: str):
        dev = self.net.devices.get(host)
        if dev is None or dev.kind != "host":
            raise SandboxError("pick a PC", "probe_failed")
        return self.net.dhcp_request(host)

    # ------------------------------------------------- static routes / NAT
    @staticmethod
    def _route_entry(network: str, prefix, next_hop: str) -> tuple:
        try:
            net = ipaddress.ip_network(f"{network}/{prefix}", strict=False)
            nh = ipaddress.ip_address(next_hop)
        except ValueError as exc:
            raise SandboxError(f"bad address: {exc}", "bad_address")
        return (str(net.network_address), net.prefixlen, str(nh))

    # ------------------------------------------------------ managed switch
    def _mswitch(self, name: str):
        dev = self.net.devices.get(name)
        if dev is None or getattr(dev, "svi", None) is None:
            raise SandboxError("this works on a Managed switch only", "no_mswitch", device=name)
        return dev

    def set_mgmt(self, name: str, vlan=1, ip: str = "", prefix=24, gateway: str = ""):
        """Management VLAN, IP address and default gateway of a managed switch."""
        dev = self._mswitch(name)
        try:
            vlan = int(vlan)
            if not 1 <= vlan <= 4094:
                raise ValueError
        except (TypeError, ValueError):
            raise SandboxError("VLAN id must be 1 to 4094", "bad_vlan")
        ip, gateway = (ip or "").strip(), (gateway or "").strip()
        try:
            if ip:
                net = ipaddress.ip_network(f"{ip}/{int(prefix)}", strict=False)
                ipaddress.ip_address(ip)
            if gateway:
                gw = ipaddress.ip_address(gateway)
                if ip and gw not in net:
                    raise SandboxError("the gateway must be inside the management subnet", "gw_outside", gateway=gateway)
        except SandboxError:
            raise
        except Exception as exc:
            raise SandboxError(f"bad address: {exc}", "bad_address")
        dev.svi.vlan, dev.svi.name = vlan, f"Vlan{vlan}"
        dev.vlans.setdefault(vlan, f"VLAN{vlan:04d}")
        if ip:
            dev.svi.set_ip(ip, str(int(prefix)))
        else:
            dev.svi.ip = dev.svi.prefix = None
        dev.gateway = gateway or None
        dev.mgmt_arp.clear()

    def ping_from(self, name: str, dst: str):
        self._mswitch(name)
        return self.net.switch_ping(name, (dst or "").strip(), count=4)

    def _switch(self, name: str):
        dev = self.net.devices.get(name)
        if dev is None or dev.kind != "switch":
            raise SandboxError("VLANs live on a switch", "no_switch", device=name)
        return dev

    # ---- zones: purely visual labelled rectangles on the floor plan (no network meaning)
    def _zone_vals(self, x, y, w, h, name, color):
        import re
        try:
            x, y, w, h = (round(float(v), 1) for v in (x, y, w, h))
        except (TypeError, ValueError):
            raise SandboxError("Zone position and size must be numbers", "zone_bad")
        fw, fh = float(self.floorplan.get("width_m", 60)), float(self.floorplan.get("height_m", 35))
        x0, y0 = max(0.0, min(x, fw)), max(0.0, min(y, fh))
        x1, y1 = max(0.0, min(x + w, fw)), max(0.0, min(y + h, fh))
        if x1 - x0 < 1 or y1 - y0 < 1:
            raise SandboxError("A zone must be at least 1 m by 1 m and inside the floor plan", "zone_small")
        name = " ".join(str(name or "").split())[:40]
        color = str(color or "").strip()
        if color and not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            raise SandboxError("Zone colour must look like #35a7ff", "zone_color")
        return round(x0, 1), round(y0, 1), round(x1 - x0, 1), round(y1 - y0, 1), name, color.lower()

    def add_zone(self, x, y, w, h, name="", color=""):
        zs = self.floorplan.setdefault("zones", [])
        if len(zs) >= 100:
            raise SandboxError("At most 100 zones", "zone_many")
        x, y, w, h, name, color = self._zone_vals(x, y, w, h, name, color)
        n = 1 + max([int(z["id"][1:]) for z in zs if str(z.get("id", "")).startswith("z") and z["id"][1:].isdigit()] or [0])
        zs.append({"id": f"z{n}", "name": name or f"Zone {n}", "x": x, "y": y, "w": w, "h": h, "color": color})
        return f"z{n}"

    def _zone(self, zid):
        z = next((z for z in self.floorplan.get("zones", []) if z.get("id") == zid), None)
        if not z:
            raise SandboxError(f"No zone {zid}", "zone_missing", id=zid)
        return z

    def update_zone(self, zid, **kw):
        z = self._zone(zid)
        v = {k: kw.get(k, z.get(k, "")) if kw.get(k) is not None else z.get(k, "") for k in ("x", "y", "w", "h", "name", "color")}
        x, y, w, h, name, color = self._zone_vals(v["x"], v["y"], v["w"], v["h"], v["name"] or z["name"], v["color"])
        z.update(x=x, y=y, w=w, h=h, name=name or z["name"], color=color)

    def del_zone(self, zid):
        z = self._zone(zid)
        self.floorplan["zones"].remove(z)

    def add_vlan(self, name: str, vid, vname: str = ""):
        dev = self._switch(name)
        try:
            vid = int(vid)
            if not 1 <= vid <= 4094:
                raise ValueError
        except (TypeError, ValueError):
            raise SandboxError("VLAN id must be 1 to 4094", "bad_vlan")
        vname = (vname or "").strip().replace(" ", "_")[:32] or f"VLAN{vid:04d}"
        dev.vlans[vid] = vname if vid != 1 else "default"

    def del_vlan(self, name: str, vid):
        dev = self._switch(name)
        vid = int(vid)
        if vid == 1:
            raise SandboxError("VLAN 1 cannot be deleted", "vlan1")
        if any(i.vlan == vid for i in dev.interfaces.values()) or (getattr(dev, "svi", None) and dev.svi.vlan == vid):
            raise SandboxError("this VLAN is still used by a port or the management interface", "vlan_in_use", vlan=vid)
        dev.vlans.pop(vid, None)

    def set_switchport(self, name: str, iface: str, mode: str = "access", vlan=1, allowed: str = "", tagged: str = "", untagged: str = ""):
        """Access / trunk mode of one switch port. For a trunk `vlan` is the native VLAN and
        `allowed` the allowed list ('' = all), e.g. '10,20,30-40'."""
        dev = self._switch(name)
        i = dev.get_interface(iface)
        if i is None:
            raise SandboxError("no such interface", "no_interface")
        if mode not in ("access", "trunk", "hybrid"):
            raise SandboxError("mode must be access, trunk or hybrid", "bad_mode")
        try:
            vlan = int(vlan)
            if not 1 <= vlan <= 4094:
                raise ValueError
            ids = None
            if mode == "trunk" and (allowed or "").strip():
                ids = set()
                for tok in allowed.replace(" ", "").split(","):
                    if "-" in tok:
                        a, b = tok.split("-", 1)
                        ids |= set(range(int(a), int(b) + 1))
                    elif tok:
                        ids.add(int(tok))
                if not ids or any(not 1 <= v <= 4094 for v in ids):
                    raise ValueError
        except (TypeError, ValueError):
            raise SandboxError("VLAN ids must be numbers from 1 to 4094 (for example 10,20,30-40)", "bad_vlan")
        def parse(text):
            out = set()
            for tok in (text or "").replace(" ", "").split(","):
                if "-" in tok:
                    a, b = tok.split("-", 1)
                    out |= set(range(int(a), int(b) + 1))
                elif tok:
                    out.add(int(tok))
            if any(not 1 <= v <= 4094 for v in out):
                raise ValueError
            return out
        try:
            tg, ut = (parse(tagged), parse(untagged)) if mode == "hybrid" else (set(), set())
        except (TypeError, ValueError):
            raise SandboxError("VLAN ids must be numbers from 1 to 4094 (for example 10,20,30-40)", "bad_vlan")
        if tg & ut:
            raise SandboxError("a VLAN cannot be tagged and untagged on the same port", "tag_both", vlan=sorted(tg & ut)[0])
        i.mode, i.vlan = mode, vlan
        i.tagged, i.untagged = tg, ut
        for v in tg | ut:
            dev.vlans.setdefault(v, f"VLAN{v:04d}")
        i.allowed_vlans = ids if mode == "trunk" else None
        dev.vlans.setdefault(vlan, f"VLAN{vlan:04d}")
        for v in (ids or ()):
            dev.vlans.setdefault(v, f"VLAN{v:04d}")

    def set_route(self, name: str, network: str, prefix=24, next_hop: str = ""):
        """Add (or re-point) a static route. 0.0.0.0/0 is the default route."""
        dev = self.net.devices.get(name)
        if dev is None or dev.kind != "router":
            raise SandboxError("static routes live on a router", "no_router", device=name)
        entry = self._route_entry(network, prefix, next_hop)
        if entry in dev.static_routes:
            raise SandboxError("this route already exists", "route_exists")
        dev.static_routes = [r for r in dev.static_routes if (r[0], r[1]) != (entry[0], entry[1])] + [entry]

    def del_route(self, name: str, network: str, prefix=24, next_hop: str = ""):
        dev = self.net.devices.get(name)
        if dev is None or dev.kind != "router":
            raise SandboxError("static routes live on a router", "no_router", device=name)
        entry = self._route_entry(network, prefix, next_hop)
        if entry not in dev.static_routes:
            raise SandboxError("no such route", "no_route")
        dev.static_routes.remove(entry)

    def set_nat(self, name: str, iface: str, role: str = ""):
        """Mark an interface NAT inside/outside (empty = neither)."""
        dev = self.net.devices.get(name)
        if dev is None or dev.kind != "router":
            raise SandboxError("NAT lives on a router", "no_router", device=name)
        i = dev.get_interface(iface)
        if i is None:
            raise SandboxError("no such interface", "no_interface")
        if role not in ("inside", "outside", "", None):
            raise SandboxError("role must be inside or outside", "bad_nat_role")
        i.nat_role = role or None

    def add_nat_rule(self, name: str, acl: str, interface: str, overload: bool = False):
        """ip nat inside source list <acl> interface <iface> [overload]. A new ACL gets one
        'permit any' line (the usual quick choice); an existing ACL is left untouched."""
        from .acl import AclEntry
        dev = self.net.devices.get(name)
        if dev is None or dev.kind != "router":
            raise SandboxError("NAT lives on a router", "no_router", device=name)
        acl = str(acl).strip()
        if not acl:
            raise SandboxError("give the rule an ACL name or number", "bad_acl")
        if dev.get_interface(interface) is None:
            raise SandboxError("no such interface", "no_interface")
        rule = {"acl": acl, "pool": None, "interface": interface, "overload": bool(overload)}
        if rule in dev.nat_dynamic:
            raise SandboxError("this NAT rule already exists", "nat_exists")
        if acl not in dev.acls:
            dev.acls[acl] = {"kind": "standard", "entries": [AclEntry(action="permit", proto="_std")]}
        dev.nat_dynamic.append(rule)

    def del_nat_rule(self, name: str, acl: str, interface: str):
        dev = self.net.devices.get(name)
        if dev is None or dev.kind != "router":
            raise SandboxError("NAT lives on a router", "no_router", device=name)
        for r in list(dev.nat_dynamic):
            if r["acl"] == str(acl).strip() and r.get("interface") == interface:
                dev.nat_dynamic.remove(r)
                return
        raise SandboxError("no such NAT rule", "no_nat_rule")

    def _internet_findings(self) -> List[dict]:
        """Why a PC cannot reach the Internet, for every router port cabled to an Internet
        cloud: no IP on the uplink, wrong subnet, missing/wrong default route, NAT missing.
        Explanation only - nothing is changed here. A home router does all this by itself."""
        out = []
        for c in self.cables:
            a, b = self.net.devices.get(c["a"]), self.net.devices.get(c["b"])
            if not a or not b:
                continue
            if a.kind == "router" and b.kind == "internet":
                rd, nd, ifn = a, b, c["a_if"]
            elif b.kind == "router" and a.kind == "internet":
                rd, nd, ifn = b, a, c["b_if"]
            else:
                continue
            i = rd.get_interface(ifn)
            peer_ip = nd.primary.ip
            net = ipaddress.ip_network(f"{peer_ip}/{int(nd.primary.prefix or 24)}", strict=False)
            if i is None or not i.ip:
                out.append({"code": "inet_no_ip", "device": rd.name, "iface": ifn, "peer": nd.name,
                            "subnet": str(net)})
                continue
            if ipaddress.ip_address(i.ip) not in net:
                out.append({"code": "inet_bad_ip", "device": rd.name, "iface": ifn, "peer": nd.name,
                            "ip": f"{i.ip}/{i.prefix}", "subnet": str(net)})
                continue
            dr = [r for r in rd.static_routes if r[0] == "0.0.0.0" and int(r[1]) == 0]
            if not dr:
                out.append({"code": "inet_no_route", "device": rd.name, "iface": ifn, "peer": nd.name,
                            "gw": peer_ip})
            elif all(r[2] != peer_ip for r in dr):
                out.append({"code": "inet_bad_gw", "device": rd.name, "iface": ifn, "peer": nd.name,
                            "gw": dr[0][2], "expected": peer_ip})
            if i.nat_role != "outside" or not (rd.nat_dynamic or rd.nat_static):
                out.append({"code": "inet_no_nat", "device": rd.name, "iface": ifn, "peer": nd.name})
            else:
                for i2 in rd.interfaces.values():
                    if i2 is not i and i2.ip and i2.parent is None and i2.nat_role != "inside":
                        out.append({"code": "inet_no_nat_inside", "device": rd.name, "iface": i2.name})
        return out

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

    def rename_device(self, old: str, new: str):
        """Change only the name of a device on the plan (cables, positions, policy follow)."""
        new = (new or "").strip()
        if old not in self.net.devices:
            raise SandboxError("no such device", "no_device", device=old)
        if not new or len(new) > 24 or any(ch.isspace() for ch in new) or any(ch in new for ch in '<>&"\'/\\'):
            raise SandboxError("name: 1 to 24 characters, no spaces", "bad_name")
        if new == old:
            return
        if new in self.net.devices:
            raise SandboxError(f"device {new} already exists", "device_exists", device=new)
        dev = self.net.devices[old]
        self.net.devices = {(new if k == old else k): v for k, v in self.net.devices.items()}
        dev.name = new
        if getattr(dev, "hostname", None) == old:
            dev.hostname = new
        self.pos = {(new if k == old else k): v for k, v in self.pos.items()}
        for c in self.cables:
            if c["a"] == old:
                c["a"] = new
            if c["b"] == old:
                c["b"] = new
        if self.policy and old in self.policy.get("protected", []):
            self.policy["protected"] = [new if n == old else n for n in self.policy["protected"]]
        for rec in self.net.dhcp_log:
            if rec.get("host") == old:
                rec["host"] = new
            if rec.get("chosen") == old:
                rec["chosen"] = new
            for o in rec.get("offers", []):
                if o.get("server_name") == old:
                    o["server_name"] = new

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
            cu = getattr(dev, "custom", None)
            med = self.port_medium(dev, iname)
            speed = cu["ports"]["fiber" if med == "fiber" else "rj45"]["speed"] if cu else None
            out.append({"name": iname, "medium": med, "speed": speed,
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
        # A router pool nobody can ask usually means the IP/range went onto the wrong port
        # (classic: the pool sits on the port that faces the Internet, the PCs are on another).
        pools = [(d, i) for d in self.net.devices.values() if d.kind == "router"
                 for i in d.interfaces.values() if i.ip and self.net._find_pool(d, i)]
        if pools and any(d.kind in ("host", "wifi-client") for d in self.net.devices.values()):
            for d, i in pools:
                pool = self.net._find_pool(d, i)
                if any(l["pool"] == pool.name for l in d.dhcp_leases):
                    continue   # someone already holds a lease from this pool: it is reachable
                peer = self._cable_peer(d.name, i.name)
                if peer is None:
                    alerts.append({"code": "pool_no_link", "device": d.name, "iface": i.name})
                elif not self._l2_hosts(d.name, i.name):
                    alerts.append({"code": "pool_no_hosts", "device": d.name, "iface": i.name, "peer": peer})
        return {"clients": clients, "servers": servers, "alerts": alerts, "log": self.net.dhcp_log[-60:]}

    def _cable_peer(self, name: str, iface: str) -> Optional[str]:
        """The device at the other end of the cable on this interface, or None when unplugged."""
        for c in self.cables:
            if c["a"] == name and c["a_if"] == iface:
                return c["b"]
            if c["b"] == name and c["b_if"] == iface:
                return c["a"]
        return None

    def _l2_hosts(self, name: str, iface: str) -> List[str]:
        """Computers reachable from this interface at layer 2: across live cables through
        switches/APs, stopping at routers. Used to tell 'the pool is on a port that has
        no computers behind it'."""
        hosts: List[str] = []
        seen_dev, seen_if, stack = set(), set(), [(name, iface)]
        while stack:
            dn, ifn = stack.pop()
            if (dn, ifn) in seen_if:
                continue
            seen_if.add((dn, ifn))
            cab = next((c for c in self.cables
                        if (c["a"] == dn and c["a_if"] == ifn) or (c["b"] == dn and c["b_if"] == ifn)), None)
            if cab is None or not getattr(cab.get("_link"), "up", True):
                continue
            if cab["a"] == dn:
                other, other_if = cab["b"], cab["b_if"]
            else:
                other, other_if = cab["a"], cab["a_if"]
            if other in seen_dev:
                continue
            seen_dev.add(other)
            d = self.net.devices.get(other)
            if d is None:
                continue
            if d.kind in ("host", "wifi-client"):
                hosts.append(d.name)
            elif d.kind in ("switch", "poeswitch", "ap", "homerouter"):
                # cross only inside the same L2 bridge: a home router's WAN port (vlan 999)
                # is isolated from its LAN ports, VLAN-tagged ports from untagged ones
                ovlan = getattr(d.get_interface(other_if), "vlan", None)
                stack.extend((other, i.name) for i in d.interfaces.values()
                             if i.name != other_if and getattr(i, "vlan", None) == ovlan)
        # wireless clients associated to a reached AP are behind that port too
        reached_aps = seen_dev & {d.name for d in self.net.devices.values() if d.kind == "ap"}
        if reached_aps:
            for d in self.net.devices.values():
                if d.kind == "wifi-client" and d.name not in hosts:
                    res = wireless.associate(self.net, d.name)
                    if res.get("ok") and res.get("ap") in reached_aps:
                        hosts.append(d.name)
        return hosts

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
            if getattr(dev, "custom", None):
                e["custom"] = dev.custom
            if dev.name in power["devices"] and power["devices"][dev.name]["mode"] == "poe":
                e["power"] = power["devices"][dev.name]
            if dev.name in power["sources"]:
                e["poe"] = power["sources"][dev.name]
            if dev.kind == "ap":
                e["coverage_m"] = wireless.coverage_radius(dev)
                e["band"] = dev.band
            if dev.kind == "homerouter":
                a, b = self._hr_range(dev)
                e["dhcp"] = {"enabled": bool(dev.dhcp_enabled), "ip": dev.lan_ip, "prefix": dev.lan_prefix, "start": a, "end": b}
            if dev.kind == "router":
                rows = []
                for n, i in dev.interfaces.items():
                    if i.ip and i.parent is None:
                        pool = self.net._find_pool(dev, i)
                        rows.append({"iface": n, "ip": i.ip, "prefix": i.prefix, "enabled": pool is not None,
                                     "start": (pool.range_start if pool else None), "end": (pool.range_end if pool else None)})
                e["dhcp_ifaces"] = rows
                e["routes"] = [{"network": n, "prefix": p, "via": h} for n, p, h in dev.static_routes]
                e["nat"] = {"roles": {i.name: i.nat_role for i in dev.interfaces.values() if i.nat_role},
                            "rules": [dict(r) for r in dev.nat_dynamic],
                            "static": [[a2, b2] for a2, b2 in dev.nat_static]}
            if dev.kind == "switch" and getattr(dev, "svi", None) is not None:
                svi = dev.svi
                e["mgmt"] = {"vlan": svi.vlan, "ip": svi.ip, "prefix": svi.prefix, "gateway": dev.gateway}
                e["vlans"] = [{"id": v, "name": n} for v, n in sorted(dev.vlans.items())]
                e["ports"] = [{"name": i.name, "mode": i.mode, "vlan": i.vlan,
                               "allowed": None if i.allowed_vlans is None else sorted(i.allowed_vlans),
                               "tagged": sorted(i.tagged), "untagged": sorted(i.untagged)}
                              for i in dev.interfaces.values()]
            if dev.kind == "host":
                e["addr_source"] = dev.addr_source
            if dev.kind == "internet":
                e["ip"] = dev.primary.ip
                e["answers"] = dict(dev.answers)
            placed.append(e)
        return {"devices": placed, "cables": cables, "wifi": wifi,
                "problems": self.problems + self._internet_findings(), "floorplan": self.floorplan}

    # ------------------------------------------------------------- export
    def export_spec(self) -> dict:
        """Current scenario as a spec that ``from_spec`` accepts (save / open)."""
        devices = []
        for dev in self.net.devices.values():
            role = getattr(dev, "role", None)
            e = {"name": dev.name, "kind": role or dev.kind, **self.pos[dev.name]}
            if getattr(dev, "custom", None):
                e["custom"] = dev.custom
            if dev.level is not None:
                e["level"] = dev.level
            if dev.os is not None:
                e["os"] = dev.os
            if dev.kind in ("switch", "router"):
                e["ports"] = len([i for i in dev.interfaces.values() if i.parent is None])
            if dev.kind == "homerouter":
                e["dhcp_enabled"] = bool(dev.dhcp_enabled)
                e["lan_ip"] = dev.lan_ip
                e["lan_prefix"] = dev.lan_prefix
                e["dhcp_range"] = list(self._hr_range(dev))
            if dev.kind == "internet":
                e["ip"], e["prefix"] = dev.primary.ip, int(dev.primary.prefix or 24)
                e["answers"] = dict(dev.answers)
            if dev.kind == "host":
                e["dhcp"] = bool(dev.dhcp_enabled)
                if not dev.dhcp_enabled and dev.primary.ip:
                    e["ip"], e["prefix"] = dev.primary.ip, int(dev.primary.prefix or 24)
                    if dev.gateway:
                        e["gateway"] = dev.gateway
                if dev.services:
                    e["services"] = sorted(dev.services)
            if dev.kind == "ap":
                e.update(band=dev.band, channel=dev.channel, tx_power=dev.tx_power,
                         ssids={k: dict(v) for k, v in dev.ssids.items()})
            if dev.kind == "wifi-client":
                e["profiles"] = dict(dev.profiles)
            if hasattr(dev, "boot_s"):
                e["boot_s"] = dev.boot_s
            e["fiber_ports"] = sorted(getattr(dev, "fiber_ports", ()))
            pw = getattr(dev, "power", None)
            if pw and (pw["mode"] == "poe" or role in ("ipcam", "ipphone", "custom")):
                e.update(power=pw["mode"], poe_class_w=pw["class_w"], poe_draw_w=pw["draw_w"])
            src = getattr(dev, "poe_src", None)
            if src:
                e.update(poe_budget_w=src["budget_w"], poe_port_max_w=src["port_max_w"])
                if src["ports"] is not None:
                    e["poe_ports"] = sorted(src["ports"])
            if getattr(dev, "dhcp_pools", None):
                e["dhcp_pools"] = {n: {"network": p.network, "prefix": p.prefix, "gateway": p.gateway, "dns": p.dns,
                                       **({"range": [p.range_start, p.range_end]} if p.range_start else {})}
                                   for n, p in dev.dhcp_pools.items()}
            if dev.kind in ("switch", "router"):
                lines = CLISession(dev, self.net)._running_config_lines()
                lines = [l for l in lines if l not in ("enable", "configure terminal") and l != f"hostname {dev.name}"]
                if lines:
                    e["config"] = lines
            devices.append(e)
        cables = [{"a": c["a"], "a_if": c["a_if"], "b": c["b"], "b_if": c["b_if"], "type": c["type"],
                   **({"route": c["route"]} if c["route"] else {}),
                   **({"length_m": c["fixed_length"]} if c["fixed_length"] is not None else {})}
                  for c in self.cables]
        out = {"name": "Saved scenario", "floorplan": self.floorplan, "devices": devices, "cables": cables}
        if self.policy:
            out["policy"] = self.policy
        return out

    # --------------------------------------------------------------- load
    @classmethod
    def from_spec(cls, spec: dict) -> "Sandbox":
        sb = cls(spec.get("floorplan"))
        sb.floorplan.setdefault("walls", [])
        zs, sb.floorplan["zones"] = sb.floorplan.get("zones") or [], []
        for z in zs:   # re-validate saved zones; a bad one becomes a problem entry, not a crash
            try:
                zid = sb.add_zone(z.get("x"), z.get("y"), z.get("w"), z.get("h"), z.get("name"), z.get("color"))
                if isinstance(z.get("id"), str) and z["id"] not in [q["id"] for q in sb.floorplan["zones"]]:
                    sb.floorplan["zones"][-1]["id"] = z["id"]
            except SandboxError as exc:
                sb.problems.append({"zone": z.get("name"), "error": str(exc)})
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
