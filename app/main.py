"""FastAPI application: REST API for the simulator plus the static SPA."""

from __future__ import annotations

import asyncio
import json
import os

from typing import Any
from fastapi import Body, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
import mimetypes
# Windows takes MIME types from the registry, where .js/.css/.json can be wrong or missing
for _ext, _mt in ((".js", "text/javascript"), (".css", "text/css"), (".json", "application/json"), (".svg", "image/svg+xml")):
    mimetypes.add_type(_mt, _ext)
from pydantic import BaseModel

from .engine import automation, dissect, labs, pcap, templates, tutor, wan, wireless
from .workspace import WorkspaceStore

STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")

app = FastAPI(title="NetSim", version="0.1.0")
store = WorkspaceStore()


def ws(workspace: str | None) -> "object":
    return store.get(workspace or "default")


class DeviceIn(BaseModel):
    kind: str
    name: str
    ports: int | None = None
    x: float = 0
    y: float = 0


class LinkIn(BaseModel):
    dev_a: str
    if_a: str
    dev_b: str
    if_b: str


class CliIn(BaseModel):
    device: str
    command: str


class PingIn(BaseModel):
    src: str
    dst: str
    count: int = 4


class PositionIn(BaseModel):
    name: str
    x: float
    y: float


class TutorIn(BaseModel):
    question: str = ""


class LabSpecIn(BaseModel):
    spec: dict


class GradeIn(BaseModel):
    checks: list = []


class TemplateIn(BaseModel):
    id: str


class PushIn(BaseModel):
    device: str
    config: list = []


class IntentIn(BaseModel):
    device: str
    intent: dict = {}


class RenderIn(BaseModel):
    template: str = ""
    variables: dict = {}
    device: str | None = None
    push: bool = False


class ValidateIn(BaseModel):
    assertions: list = []


class WifiDeviceIn(BaseModel):
    name: str
    kind: str  # ap | wifi-client | wlc
    x: float = 0.0
    y: float = 0.0


class SsidIn(BaseModel):
    device: str  # AP or WLC name
    ssid: str
    auth: str = "open"  # open | wpa2-psk | wpa3-sae
    psk: str | None = None
    vlan: int = 1
    wmm: bool = True
    hidden: bool = False


class WifiProfileIn(BaseModel):
    client: str
    ssid: str
    psk: str = ""


class CapwapIn(BaseModel):
    ap: str
    wlc: str


class WifiActionIn(BaseModel):
    client: str
    ssid: str | None = None
    x: float | None = None
    y: float | None = None


class PppIn(BaseModel):
    auth: str = "none"
    client: dict | None = None
    server_users: dict | None = None
    pppoe: bool = False


class QosClassifyIn(BaseModel):
    packet: dict = {}
    classes: list = []


class QosPoliceIn(BaseModel):
    packets: list = []  # [[time, size_bytes], ...]
    cir_bps: int = 1_000_000
    bc_bytes: int = 1500


class QosScheduleIn(BaseModel):
    queues: list = []
    rounds: int = 1


class SdwanIn(BaseModel):
    paths: list = []  # [{system_ip,color,encap?,loss,latency,jitter,up,preference}]
    sla: dict = {}
    preferred_colors: list | None = None


class VxlanIn(BaseModel):
    vteps: list = []        # [{name, ip, vnis:[...]}]
    advertise: list = []    # [{vtep, vni, mac}]
    forward: dict | None = None  # {src_vtep, vni, dst_mac}


class MplsIn(BaseModel):
    path: list = []
    fec: str = ""
    php: bool = True


class SrIn(BaseModel):
    sid_list: list = []
    node_sids: dict = {}


@app.get("/api/topology")
def get_topology(x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        return w.topology()


@app.post("/api/devices")
def add_device(body: DeviceIn, x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        try:
            if body.kind == "host":
                w.net.add_host(body.name)
            elif body.kind == "switch":
                w.net.add_switch(body.name, body.ports or 4)
            elif body.kind == "router":
                w.net.add_router(body.name, body.ports or 2)
            else:
                raise HTTPException(400, f"unknown kind {body.kind}")
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        w.positions[body.name] = {"x": body.x, "y": body.y}
        return w.topology()


@app.delete("/api/devices/{name}")
def delete_device(name: str, x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        dev = w.net.devices.pop(name, None)
        if dev is None:
            raise HTTPException(404, "no such device")
        w.net.links = [
            ln for ln in w.net.links
            if ln.a.device.name != name and ln.b.device.name != name
        ]
        for d in w.net.devices.values():
            for i in d.interfaces.values():
                if i.link and (i.link.a.device.name == name or i.link.b.device.name == name):
                    i.link = None
        w.positions.pop(name, None)
        w.sessions.pop(name, None)
        return w.topology()


@app.post("/api/links")
def add_link(body: LinkIn, x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        try:
            w.net.connect(body.dev_a, body.if_a, body.dev_b, body.if_b)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        return w.topology()


@app.post("/api/links/delete")
def delete_link(body: LinkIn, x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        keep = []
        for ln in w.net.links:
            match = (
                ln.a.device.name == body.dev_a and ln.a.name == body.if_a
                and ln.b.device.name == body.dev_b and ln.b.name == body.if_b
            )
            if match:
                ln.a.link = None
                ln.b.link = None
            else:
                keep.append(ln)
        w.net.links = keep
        return w.topology()


@app.patch("/api/positions")
def set_position(body: PositionIn, x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        if body.name in w.net.devices:
            w.positions[body.name] = {"x": body.x, "y": body.y}
        return {"ok": True}


@app.post("/api/cli")
def run_cli(body: CliIn, x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        if body.device not in w.net.devices:
            raise HTTPException(404, "no such device")
        sess = w.session(body.device)
        output = sess.execute(body.command)
        return {"output": output, "prompt": sess.prompt}


@app.get("/api/cli/{device}/prompt")
def cli_prompt(device: str, x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        if device not in w.net.devices:
            raise HTTPException(404, "no such device")
        return {"prompt": w.session(device).prompt}


@app.post("/api/ping")
def run_ping(body: PingIn, x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        return w.net.ping(body.src, body.dst, body.count)


@app.post("/api/traceroute")
def run_traceroute(body: PingIn, x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        return w.net.traceroute(body.src, body.dst)


@app.post("/api/reset")
def reset(x_workspace: str | None = Header(default=None)):
    w = store.reset(x_workspace or "default")
    with w.lock:
        return w.topology()


@app.post("/api/sample")
def sample(x_workspace: str | None = Header(default=None)):
    w = store.reset(x_workspace or "default")
    with w.lock:
        w.load_sample()
        return w.topology()


@app.get("/api/capture/stream")
async def stream_capture(workspace: str | None = None, gap: int = 110):
    """Server-Sent Events stream of the most recent capture, one frame per tick.

    EventSource cannot set request headers, so the workspace rides as a query
    param. Each frame is emitted as a dissected JSON object; a final ``end``
    event closes the stream. This is the "live" Packet-Tracer-style feed: the
    frames were computed by the engine, then paced out over the wire.
    """
    w = ws(workspace)
    with w.lock:
        frames = dissect.capture_list(list(w.net.last_capture))
    delay = max(0.0, min(gap, 2000) / 1000.0)

    async def gen():
        for f in frames:
            yield f"data: {json.dumps(f)}\n\n"
            await asyncio.sleep(delay)
        yield "event: end\ndata: {}\n\n"

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/capture.pcap")
def download_pcap(x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        data = pcap.to_pcap(w.net.last_capture)
    return Response(
        content=data,
        media_type="application/vnd.tcpdump.pcap",
        headers={"Content-Disposition": "attachment; filename=netsim-capture.pcap"},
    )


@app.post("/api/tutor")
def ask_tutor(body: TutorIn, x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        return tutor.explain(w.net, body.question)


@app.post("/api/lab/apply")
def apply_lab(body: LabSpecIn, x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        return w.apply_lab(body.spec)


@app.get("/api/templates")
def get_templates():
    return {"templates": templates.list_templates()}


@app.post("/api/templates/apply")
def apply_template(body: TemplateIn, x_workspace: str | None = Header(default=None)):
    tpl = templates.get_template(body.id)
    if tpl is None:
        raise HTTPException(404, "no such template")
    w = store.reset(x_workspace or "default")
    with w.lock:
        result = w.apply_lab(tpl["spec"])
    return {
        "id": tpl["id"],
        "name": tpl["name"],
        "objective": tpl["objective"],
        "checks": tpl["spec"].get("checks", []),
        "topology": result["topology"],
        "errors": result["errors"],
    }


@app.get("/api/lab/export")
def export_lab(x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        return w.export_lab()


@app.post("/api/lab/grade")
def grade_lab(body: GradeIn, x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        return labs.grade_lab(w.net, body.checks)


def _run_config(w, device: str, lines: list) -> dict:
    """netmiko-style: enter config mode, run lines, leave. Returns per-line output."""
    if device not in w.net.devices:
        raise HTTPException(404, "no such device")
    sess = w.session(device)
    outputs = []
    errors = []
    for cmd in ["enable", "configure terminal", *lines, "end"]:
        out = sess.execute(cmd)
        if cmd not in ("enable", "configure terminal", "end"):
            outputs.append({"command": cmd, "output": out})
            if out.startswith("%"):
                errors.append(f"'{cmd}' -> {out}")
    return {"applied": outputs, "errors": errors, "prompt": sess.prompt}


@app.post("/api/automation/push")
def automation_push(body: PushIn, x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        return _run_config(w, body.device, list(body.config))


@app.get("/api/automation/intent/{device}")
def automation_get_intent(device: str, x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        dev = w.net.devices.get(device)
        if dev is None:
            raise HTTPException(404, "no such device")
        return automation.device_intent(dev)


@app.post("/api/automation/intent")
def automation_apply_intent(body: IntentIn, x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        lines = automation.intent_to_cli(body.intent)
        result = _run_config(w, body.device, lines)
        result["generated_cli"] = lines
        result["intent"] = automation.device_intent(w.net.devices[body.device])
        return result


@app.post("/api/automation/render")
def automation_render(body: RenderIn, x_workspace: str | None = Header(default=None)):
    rendered = automation.render_template(body.template, body.variables)
    lines = [ln for ln in (line.rstrip() for line in rendered.splitlines()) if ln]
    out = {"rendered": rendered, "lines": lines}
    if body.push and body.device:
        w = ws(x_workspace)
        with w.lock:
            out["result"] = _run_config(w, body.device, lines)
    return out


@app.post("/api/automation/snapshot")
def automation_snapshot(x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        w.baseline = automation.snapshot(w.net)
        return {"baseline": w.baseline}


@app.get("/api/automation/drift")
def automation_drift(x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        if w.baseline is None:
            raise HTTPException(409, "no baseline snapshot; POST /api/automation/snapshot first")
        current = automation.snapshot(w.net)
        drift = automation.diff_snapshots(w.baseline, current)
        return {"drift": drift, "in_sync": not drift}


@app.post("/api/automation/validate")
def automation_validate(body: ValidateIn, x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        return automation.validate(w.net, body.assertions)


@app.post("/api/wireless/device")
def wireless_add_device(body: WifiDeviceIn, x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        try:
            if body.kind == "ap":
                w.net.add_ap(body.name, body.x, body.y)
            elif body.kind == "wifi-client":
                w.net.add_wifi_client(body.name, body.x, body.y)
            elif body.kind == "wlc":
                w.net.add_wlc(body.name)
            else:
                raise HTTPException(400, f"unknown wireless kind {body.kind}")
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        w.positions[body.name] = {"x": body.x, "y": body.y}
        return {"ok": True, "topology": w.topology()}


@app.post("/api/wireless/ssid")
def wireless_add_ssid(body: SsidIn, x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        dev = w.net.devices.get(body.device)
        cfg = {"auth": body.auth, "psk": body.psk, "vlan": body.vlan,
               "wmm": body.wmm, "hidden": body.hidden}
        if isinstance(dev, wireless.AccessPoint):
            dev.ssids[body.ssid] = cfg
        elif isinstance(dev, wireless.WirelessLANController):
            dev.wlans[body.ssid] = cfg
        else:
            raise HTTPException(400, "device is not an AP or WLC")
        return {"ok": True, "ssid": body.ssid}


@app.post("/api/wireless/profile")
def wireless_add_profile(body: WifiProfileIn, x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        dev = w.net.devices.get(body.client)
        if not isinstance(dev, wireless.WirelessClient):
            raise HTTPException(400, "not a wireless client")
        dev.profiles[body.ssid] = body.psk
        return {"ok": True}


@app.post("/api/wireless/capwap")
def wireless_capwap(body: CapwapIn, x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        res = wireless.capwap_join(w.net, body.ap, body.wlc)
        if not res["ok"]:
            raise HTTPException(400, res["error"])
        return res


@app.post("/api/wireless/scan")
def wireless_scan(body: WifiActionIn, x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        dev = w.net.devices.get(body.client)
        if not isinstance(dev, wireless.WirelessClient):
            raise HTTPException(400, "not a wireless client")
        return {"results": wireless.scan(w.net, dev)}


@app.post("/api/wireless/associate")
def wireless_associate(body: WifiActionIn, x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        return wireless.associate(w.net, body.client, body.ssid)


@app.post("/api/wireless/move")
def wireless_move(body: WifiActionIn, x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        if body.x is None or body.y is None:
            raise HTTPException(400, "x and y are required")
        res = wireless.move(w.net, body.client, body.x, body.y)
        w.positions[body.client] = {"x": body.x, "y": body.y}
        return res


@app.get("/api/wireless/status")
def wireless_status(x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        return wireless.status(w.net)


@app.post("/api/wan/ppp")
def wan_ppp(body: PppIn):
    if body.pppoe:
        return wan.pppoe_session(body.auth, body.client, body.server_users)
    return wan.ppp_negotiate(body.auth, body.client, body.server_users)


@app.post("/api/wan/qos/classify")
def wan_qos_classify(body: QosClassifyIn):
    return {"class": wan.classify(body.packet, body.classes)}


@app.post("/api/wan/qos/police")
def wan_qos_police(body: QosPoliceIn):
    pkts = [(float(t), int(s)) for t, s in body.packets]
    return wan.police(pkts, body.cir_bps, body.bc_bytes)


@app.post("/api/wan/qos/schedule")
def wan_qos_schedule(body: QosScheduleIn):
    return {"order": wan.llq_schedule(body.queues, body.rounds)}


def _to_path(d: dict) -> wan.SdwanPath:
    tloc = wan.Tloc(d["system_ip"], d["color"], d.get("encap", "ipsec"))
    return wan.SdwanPath(tloc, loss=d.get("loss", 0.0), latency=d.get("latency", 0.0),
                         jitter=d.get("jitter", 0.0), up=d.get("up", True),
                         preference=d.get("preference", 0))


def _path_out(p: wan.SdwanPath | None) -> dict | None:
    if p is None:
        return None
    return {"system_ip": p.tloc.system_ip, "color": p.tloc.color,
            "encap": p.tloc.encap, "loss": p.loss, "latency": p.latency,
            "jitter": p.jitter, "preference": p.preference, "bfd": wan.bfd_state(p)}


@app.post("/api/wan/sdwan/route")
def wan_sdwan_route(body: SdwanIn):
    paths = [_to_path(d) for d in body.paths]
    res = wan.app_aware_route(paths, body.sla, body.preferred_colors)
    best = wan.omp_best_path(paths)
    return {"chosen": _path_out(res["chosen"]), "omp_best": _path_out(best),
            "sla_met": res["sla_met"], "fallback": res["fallback"],
            "eligible_colors": res["eligible_colors"]}


@app.post("/api/wan/vxlan")
def wan_vxlan(body: VxlanIn):
    fabric = wan.VxlanFabric()
    for v in body.vteps:
        fabric.add_vtep(v["name"], v["ip"], v.get("vnis", []))
    routes = [fabric.evpn_advertise(a["vtep"], a["vni"], a["mac"]) for a in body.advertise]
    out = {"evpn_routes": routes,
           "mac_table": [{"vni": k[0], "mac": k[1], "vtep": v}
                         for k, v in fabric.mac_table.items()]}
    if body.forward:
        out["forward"] = fabric.forward(body.forward["src_vtep"],
                                        body.forward["vni"], body.forward["dst_mac"])
    return out


@app.post("/api/wan/mpls")
def wan_mpls(body: MplsIn):
    return wan.ldp_lsp(body.path, body.fec, php=body.php)


@app.post("/api/wan/sr")
def wan_sr(body: SrIn):
    try:
        return wan.sr_resolve(body.sid_list, body.node_sids)
    except (KeyError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc


# ------------------------------------------------------------ sandbox (floor plan + cabling)
def _sb(w):
    sb = getattr(w, "sb", None)
    if sb is None or sb.net is not w.net:
        raise HTTPException(409, "load a scenario first")
    return sb


@app.post("/api/sandbox/load")
def sandbox_load(spec: Any = Body(...), x_workspace: str | None = Header(default=None)):
    """Load a scenario from JSON (devices, floor plan, cables) into the workspace."""
    from .engine import sandbox
    if not isinstance(spec, dict) or "devices" not in spec:
        raise HTTPException(400, "Not a scenario file: pick a scenario in the list and press Load.")
    w = ws(x_workspace)
    with w.lock:
        try:
            sb = sandbox.Sandbox.from_spec(spec)
        except (KeyError, ValueError) as exc:
            raise HTTPException(400, f"bad scenario: {exc}")
        w.net, w.sessions, w.baseline, w.sb = sb.net, {}, None, sb
        w.positions = {k: dict(v) for k, v in sb.pos.items()}
        return {"topology": w.topology(), "report": sb.refresh()}


def _sb_do(x_workspace, fn):
    from .engine.sandbox import SandboxError
    w = ws(x_workspace)
    with w.lock:
        sb = _sb(w)
        try:
            fn(sb)
        except SandboxError as exc:
            from fastapi.responses import JSONResponse
            return JSONResponse(status_code=400, content={"detail": str(exc), "code": exc.code, "params": exc.params})
        w.positions = {k: dict(v) for k, v in sb.pos.items()}
        w.sessions = {k: v for k, v in w.sessions.items() if k in w.net.devices}
        return {"topology": w.topology(), "report": sb.refresh()}


@app.post("/api/sandbox/device")
def sandbox_add_device(body: dict, x_workspace: str | None = Header(default=None)):
    return _sb_do(x_workspace, lambda sb: sb.add_device(body))


@app.post("/api/sandbox/move")
def sandbox_move(body: dict, x_workspace: str | None = Header(default=None)):
    return _sb_do(x_workspace, lambda sb: sb.move(body["name"], float(body["x"]), float(body["y"])))


@app.post("/api/sandbox/device/delete")
def sandbox_del_device(body: dict, x_workspace: str | None = Header(default=None)):
    return _sb_do(x_workspace, lambda sb: sb.remove_device(body["name"]))


@app.get("/api/sandbox/dhcp")
def sandbox_dhcp_view(x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        return _sb(w).dhcp_view()


@app.post("/api/sandbox/dhcp/probe")
def sandbox_dhcp_probe(body: dict, x_workspace: str | None = Header(default=None)):
    from .engine.sandbox import SandboxError
    from fastapi.responses import JSONResponse
    w = ws(x_workspace)
    with w.lock:
        try:
            return _sb(w).probe(body["host"])
        except SandboxError as exc:
            return JSONResponse(status_code=400, content={"detail": str(exc), "code": exc.code, "params": exc.params})


@app.post("/api/sandbox/power_cycle")
def sandbox_power_cycle(body: dict, x_workspace: str | None = Header(default=None)):
    from .engine.sandbox import SandboxError
    from fastapi.responses import JSONResponse
    w = ws(x_workspace)
    with w.lock:
        sb = _sb(w)
        try:
            timeline = sb.power_cycle(body.get("devices") or None)
        except SandboxError as exc:
            return JSONResponse(status_code=400, content={"detail": str(exc), "code": exc.code, "params": exc.params})
        return {"timeline": timeline, "dhcp": sb.dhcp_view(), "topology": w.topology(),
                "report": _sb(w).refresh()}


@app.get("/api/sandbox/audit")
def sandbox_audit(x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        return _sb(w).audit()


@app.post("/api/sandbox/trace")
def sandbox_trace(body: dict, x_workspace: str | None = Header(default=None)):
    from .engine.sandbox import SandboxError
    from fastapi.responses import JSONResponse
    w = ws(x_workspace)
    with w.lock:
        try:
            return _sb(w).trace(body["src"], body["dst"], body.get("port"))
        except SandboxError as exc:
            return JSONResponse(status_code=400, content={"detail": str(exc), "code": exc.code, "params": exc.params})


@app.post("/api/sandbox/ip")
def sandbox_set_ip(body: dict, x_workspace: str | None = Header(default=None)):
    return _sb_do(x_workspace, lambda sb: sb.set_ip(
        body["device"], body["interface"], body["ip"], int(body.get("prefix", 24)), body.get("gateway", "")))


@app.get("/api/sandbox/export")
def sandbox_export(x_workspace: str | None = Header(default=None)):
    """The current scenario as JSON (what the Save button downloads)."""
    w = ws(x_workspace)
    with w.lock:
        return _sb(w).export_spec()


@app.post("/api/sandbox/custom/check")
def sandbox_custom_check(body: dict):
    """Validate a custom-device definition (builder dialog); returns the normalized form."""
    from .engine.sandbox import Sandbox, SandboxError
    from fastapi.responses import JSONResponse
    try:
        return Sandbox.normalize_custom(body)
    except (SandboxError, ValueError, TypeError) as exc:
        code = getattr(exc, "code", "custom_ports")
        return JSONResponse(status_code=400, content={"detail": str(exc), "code": code, "params": getattr(exc, "params", {})})


@app.get("/api/sandbox/state")
def sandbox_state(x_workspace: str | None = Header(default=None)):
    """Current topology and report (used after actions that change hosts outside the sandbox calls)."""
    w = ws(x_workspace)
    with w.lock:
        return {"topology": w.topology(), "report": _sb(w).refresh()}


@app.post("/api/sandbox/rename")
def sandbox_rename(body: dict, x_workspace: str | None = Header(default=None)):
    """Rename a device that is already on the plan (name only)."""
    return _sb_do(x_workspace, lambda sb: sb.rename_device(body["device"], body.get("name", "")))


@app.post("/api/sandbox/route")
def sandbox_route_add(body: dict, x_workspace: str | None = Header(default=None)):
    """Add a static route on a router (0.0.0.0/0 = default route)."""
    return _sb_do(x_workspace, lambda sb: sb.set_route(
        body["device"], body["network"], body.get("prefix", 24), body.get("next_hop", "")))


@app.post("/api/sandbox/route/delete")
def sandbox_route_del(body: dict, x_workspace: str | None = Header(default=None)):
    return _sb_do(x_workspace, lambda sb: sb.del_route(
        body["device"], body["network"], body.get("prefix", 24), body.get("next_hop", "")))


@app.post("/api/sandbox/nat")
def sandbox_nat_role(body: dict, x_workspace: str | None = Header(default=None)):
    """Mark a router interface NAT inside/outside (empty = neither)."""
    return _sb_do(x_workspace, lambda sb: sb.set_nat(
        body["device"], body["interface"], body.get("role", "")))


@app.post("/api/sandbox/nat/rule")
def sandbox_nat_rule_add(body: dict, x_workspace: str | None = Header(default=None)):
    """ip nat inside source list <acl> interface <iface> [overload]; a new ACL gets 'permit any'."""
    return _sb_do(x_workspace, lambda sb: sb.add_nat_rule(
        body["device"], body.get("acl", ""), body["interface"], bool(body.get("overload"))))


@app.post("/api/sandbox/nat/rule/delete")
def sandbox_nat_rule_del(body: dict, x_workspace: str | None = Header(default=None)):
    return _sb_do(x_workspace, lambda sb: sb.del_nat_rule(
        body["device"], body.get("acl", ""), body["interface"]))


@app.post("/api/sandbox/dhcp_config")
def sandbox_dhcp_config(body: dict, x_workspace: str | None = Header(default=None)):
    """DHCP server settings: on/off and address range (home router), or one interface pool (router)."""
    return _sb_do(x_workspace, lambda sb: sb.set_dhcp(
        body["device"], body.get("enabled"), body.get("start", ""), body.get("end", ""),
        body.get("interface", ""), body.get("gateway", ""), body.get("dns", "")))


@app.post("/api/sandbox/mgmt")
def sandbox_mgmt(body: dict, x_workspace: str | None = Header(default=None)):
    """Managed switch: management VLAN, IP/prefix and default gateway."""
    return _sb_do(x_workspace, lambda sb: sb.set_mgmt(
        body["device"], body.get("vlan", 1), body.get("ip", ""), body.get("prefix", 24), body.get("gateway", "")))


@app.post("/api/sandbox/switch_ping")
def sandbox_switch_ping(body: dict, x_workspace: str | None = Header(default=None)):
    """Managed switch: ping from its management IP. Returns the ping result plus the fresh state."""
    out = {}
    def go(sb):
        out["ping"] = sb.ping_from(body["device"], body.get("dst", ""))
    r = _sb_do(x_workspace, go)
    if isinstance(r, dict):
        r["ping"] = out.get("ping")
    return r


@app.post("/api/sandbox/zone")
def sandbox_zone_add(body: dict, x_workspace: str | None = Header(default=None)):
    """Visual zone rectangle (metres) on the floor plan."""
    return _sb_do(x_workspace, lambda sb: sb.add_zone(body.get("x"), body.get("y"), body.get("w"), body.get("h"),
                                                       body.get("name", ""), body.get("color", "")))


@app.post("/api/sandbox/zone/update")
def sandbox_zone_upd(body: dict, x_workspace: str | None = Header(default=None)):
    return _sb_do(x_workspace, lambda sb: sb.update_zone(body["id"], **{k: body.get(k) for k in ("x", "y", "w", "h", "name", "color")}))


@app.post("/api/sandbox/zone/delete")
def sandbox_zone_del(body: dict, x_workspace: str | None = Header(default=None)):
    return _sb_do(x_workspace, lambda sb: sb.del_zone(body["id"]))


@app.post("/api/sandbox/vlan")
def sandbox_vlan_add(body: dict, x_workspace: str | None = Header(default=None)):
    return _sb_do(x_workspace, lambda sb: sb.add_vlan(body["device"], body["id"], body.get("name", "")))


@app.post("/api/sandbox/vlan/delete")
def sandbox_vlan_del(body: dict, x_workspace: str | None = Header(default=None)):
    return _sb_do(x_workspace, lambda sb: sb.del_vlan(body["device"], body["id"]))


@app.post("/api/sandbox/switchport")
def sandbox_switchport(body: dict, x_workspace: str | None = Header(default=None)):
    """Access/trunk mode, VLAN (native on a trunk) and allowed list of one switch port."""
    return _sb_do(x_workspace, lambda sb: sb.set_switchport(
        body["device"], body["interface"], body.get("mode", "access"), body.get("vlan", 1), body.get("allowed", ""),
        body.get("tagged", ""), body.get("untagged", "")))


@app.post("/api/sandbox/power")
def sandbox_power(body: dict, x_workspace: str | None = Header(default=None)):
    """PoE: set a device's power source ('poe' or 'adapter')."""
    return _sb_do(x_workspace, lambda sb: sb.set_power(body["device"], body["mode"]))


@app.post("/api/sandbox/poe_budget")
def sandbox_poe_budget(body: dict, x_workspace: str | None = Header(default=None)):
    """PoE: set a switch's total power budget in watts."""
    return _sb_do(x_workspace, lambda sb: sb.set_poe_budget(body["device"], float(body["budget_w"])))


@app.post("/api/sandbox/cable")
def sandbox_add_cable(body: dict, x_workspace: str | None = Header(default=None)):
    return _sb_do(x_workspace, lambda sb: sb.add_cable(
        body["a"], body["a_if"], body["b"], body["b_if"], body.get("type", "cat6"), body.get("route")))


@app.post("/api/sandbox/cable/delete")
def sandbox_del_cable(body: dict, x_workspace: str | None = Header(default=None)):
    return _sb_do(x_workspace, lambda sb: sb.remove_cable(body["device"], body["interface"]))


@app.get("/api/sandbox/ports/{device}")
def sandbox_ports(device: str, x_workspace: str | None = Header(default=None)):
    from .engine.sandbox import SandboxError
    w = ws(x_workspace)
    with w.lock:
        try:
            return _sb(w).ports(device)
        except SandboxError as exc:
            raise HTTPException(404, str(exc))


@app.get("/api/sandbox/examples")
def sandbox_examples():
    import json, pathlib
    d = pathlib.Path(__file__).resolve().parent.parent / "examples" / "sandbox"
    return [{"id": f.stem, "name": json.loads(f.read_text(encoding="utf-8")).get("name", f.stem)} for f in sorted(d.glob("*.json"))]


@app.get("/api/sandbox/examples/{ex_id}")
def sandbox_example(ex_id: str):
    import json, pathlib, re
    if not re.fullmatch(r"[A-Za-z0-9_-]+", ex_id):
        raise HTTPException(400, "bad id")
    f = pathlib.Path(__file__).resolve().parent.parent / "examples" / "sandbox" / f"{ex_id}.json"
    if not f.exists():
        raise HTTPException(404, "no such example")
    return json.loads(f.read_text(encoding="utf-8"))


@app.middleware("http")
async def _no_stale_cache(request, call_next):
    """The browser must always re-check pages and scripts: an old cached JS/translation next to a new
    page shows raw keys like hdr.ports."""
    resp = await call_next(request)
    if not request.url.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-cache, must-revalidate"
    return resp


@app.get("/sandbox")
def sandbox_page():
    from fastapi.responses import HTMLResponse
    from .version import VERSION
    html = (pathlib_static() / "sandbox" / "index.html").read_text(encoding="utf-8")
    html = html.replace("/static/sandbox/sandbox.css", f"/static/sandbox/sandbox.css?v={VERSION}")
    html = html.replace("/static/sandbox/sandbox.js", f"/static/sandbox/sandbox.js?v={VERSION}")
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})


@app.get("/api/version")
def build_version():
    """The build version shown in the sandbox header (the milestone tag)."""
    from .version import VERSION
    return {"version": VERSION}


@app.get("/api/sandbox/report")
def sandbox_report(x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        return _sb(w).refresh()


@app.post("/api/dhcp")
def dhcp_renew(body: dict, x_workspace: str | None = Header(default=None)):
    w = ws(x_workspace)
    with w.lock:
        host = w.net.devices.get(body.get("host", ""))
        lease = w.net.dhcp_request(body.get("host", ""))
        sec = [e for d in w.net.devices.values() if hasattr(d, "security_log") for e in d.security_log]
        return {"lease": lease, "source": getattr(host, "addr_source", None),
                "ip": host.primary.ip if host is not None and hasattr(host, "primary") else None,
                "offers": (w.net.dhcp_log[-1]["offers"] if w.net.dhcp_log else []), "security_log": sec}


@app.post("/api/assistant")
def assistant_ask(body: dict, x_workspace: str | None = Header(default=None)):
    from .assistant import load_assistant
    a = load_assistant()
    if a is None:
        raise HTTPException(501, "no assistant configured (set SANDBOX_ASSISTANT)")
    w = ws(x_workspace)
    with w.lock:
        ctx = {"topology": w.topology(), "report": _sb(w).refresh() if getattr(w, "sb", None) else {}}
    return {"answer": a.ask(str(body.get("question", "")), ctx)}


def pathlib_static():
    import pathlib
    return pathlib.Path(__file__).resolve().parent / "static"


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
