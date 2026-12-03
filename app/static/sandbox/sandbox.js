// Pure HTTP client: talks to the engine only through /api/*.  Replace freely.
const WID = "sandbox-" + (localStorage.getItem("sbx") || (localStorage.setItem("sbx", Math.random().toString(36).slice(2, 8)), localStorage.getItem("sbx")));
const $ = (id) => document.getElementById(id), NS = "http://www.w3.org/2000/svg", QS = new URLSearchParams(location.search);
const api = async (m, p, b) => { const r = await fetch("/api" + p, { method: m, headers: { "Content-Type": "application/json", "X-Workspace": WID }, body: b ? JSON.stringify(b) : undefined }); const j = await r.json().catch(() => ({})); if (!r.ok) throw new Error(j.detail || r.status); return j; };
const CT = { cat5e: { c: "#c9a227", n: "Cat5e copper", d: "RJ45, up to 100 m", m: "copper", max: 100 }, cat6: { c: "#35a7ff", n: "Cat6 copper", d: "RJ45, up to 100 m", m: "copper", max: 100 },
  fiber_mm: { c: "#ff9f43", n: "Multimode fibre", d: "SFP, up to 550 m", m: "fiber", max: 550 }, fiber_sm: { c: "#ff5de0", n: "Single-mode fibre", d: "SFP, up to 10 km", m: "fiber", max: 10000 } };
const ICON = {
  host: '<rect x="4" y="5" width="16" height="11" rx="1.5"/><path d="M9 20h6M12 16v4"/>', switch: '<rect x="2.5" y="8" width="19" height="8" rx="1.5"/><path d="M6 12h.01M10 12h.01M14 12h.01M18 12h.01"/>',
  router: '<circle cx="12" cy="12" r="8"/><path d="M12 7v10M7 12h10"/>', ap: '<path d="M5 10a10 10 0 0 1 14 0M8 13a6 6 0 0 1 8 0"/><circle cx="12" cy="17" r="1.5"/>',
  "wifi-client": '<rect x="7" y="3" width="10" height="18" rx="2"/><path d="M11 18h2"/>' };
const LABEL = { host: "PC", switch: "Switch", router: "Router", ap: "Access point", "wifi-client": "Wi-Fi client" };
let rep = null, topo = null, mode = "select", sel = null, selCable = null, cableType = localStorage.getItem("sbx-cable") || null, draft = null, pingSrc = null;
let W = 60, H = 35, scale = 10, ox = 20, oy = 20, drag = null, menuOpen = false;
const svgEl = (t, a = {}, p) => { const e = document.createElementNS(NS, t); for (const k in a) e.setAttribute(k, a[k]); if (p) p.appendChild(e); return e; };
const X = (m) => ox + m * scale, Y = (m) => oy + m * scale;
const dev = (n) => topo.devices.find((d) => d.name === n), pos = (n) => rep.devices.find((d) => d.name === n);
const toM = (e) => { const r = $("plan").getBoundingClientRect(); return { x: Math.round(((e.clientX - r.left - ox) / scale) * 10) / 10, y: Math.round(((e.clientY - r.top - oy) / scale) * 10) / 10 }; };
const plen = (pts) => pts.reduce((s, p, i) => i ? s + Math.hypot(p.x - pts[i - 1].x, p.y - pts[i - 1].y) : 0, 0);
const toast = (t) => { const e = $("toast"); e.textContent = t; e.hidden = false; clearTimeout(toast.t); toast.t = setTimeout(() => e.hidden = true, 4000); };
const log = (t) => { $("out").textContent += t + "\n"; $("out").scrollTop = 1e9; };

function boot() {
  $("pal").innerHTML = Object.keys(ICON).map((k) => `<div class="pal-i" data-k="${k}"><svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#7fc4ff" stroke-width="1.6">${ICON[k]}</svg>${LABEL[k]}</div>`).join("");
  $("legend").innerHTML = Object.entries(CT).map(([k, v]) => `<div class="lg"><i style="border-color:${v.c}"></i>${v.n} (${v.d.split(", ")[1]})</div>`).join("") + '<div class="lg"><i style="border-color:#ff5d6c;border-top-style:dashed"></i>Too long: link down</div>';
  document.querySelectorAll(".pal-i").forEach((el) => el.addEventListener("pointerdown", (e) => startPaletteDrag(e, el.dataset.k)));
  $("ctypes").innerHTML = Object.entries(CT).map(([k, v]) => `<div class="ct" data-t="${k}"><i style="border-color:${v.c}"></i><div>${v.n}<small>${v.d}</small></div></div>`).join("");
  document.querySelectorAll(".ct").forEach((el) => el.onclick = () => { cableType = el.dataset.t; localStorage.setItem("sbx-cable", cableType); $("modal").hidden = true; setMode("cable"); });
  $("mcancel").onclick = () => $("modal").hidden = true; $("cableBadge").onclick = () => $("modal").hidden = false;
  api("GET", "/sandbox/examples").then((l) => { $("scn").innerHTML = l.map((e) => `<option value="${e.id}">${e.name}</option>`).join(""); const q = QS.get("s"); if (q) { $("scn").value = q; load().then(demo); } });
  $("load").onclick = load;
  document.querySelectorAll("#modes button").forEach((b) => b.onclick = () => { if (b.dataset.m === "cable" && !cableType) { $("modal").hidden = false; return; } setMode(b.dataset.m); });
  $("cform").onsubmit = async (e) => { e.preventDefault(); const c = $("cin").value; $("cin").value = ""; if (!sel) return; try { const r = await api("POST", "/cli", { device: sel, command: c }); log(`${$("prompt").textContent}${c}\n${r.output}`); $("prompt").textContent = r.prompt; } catch (x) { toast(x.message); } };
  window.addEventListener("keydown", (e) => { if (e.key === "Escape") { cancelDraft(); closeMenu(); $("modal").hidden = true; } if ((e.key === "Backspace" || e.key === "Delete") && draft && document.activeElement.tagName !== "INPUT") { draft.wp.pop(); draw(); } });
  $("plan").addEventListener("pointermove", onMove); $("plan").addEventListener("pointerup", onUp); $("plan").addEventListener("contextmenu", (e) => { if (draft) { e.preventDefault(); cancelDraft(); } });
  window.addEventListener("resize", () => rep && draw());
  hint();
}
function setMode(m) { mode = m; pingSrc = null; cancelDraft(); closeMenu(); document.querySelectorAll("#modes button").forEach((x) => x.classList.toggle("on", x.dataset.m === m)); badge(); hint(); if (rep) draw(); }
function badge() { const b = $("cableBadge"); b.hidden = !cableType; if (cableType) { b.textContent = `Cable: ${CT[cableType].n} ✎`; b.style.borderColor = CT[cableType].c; b.style.color = CT[cableType].c; } }
function hint() { $("hint").textContent = rep ? { select: "Drag devices to move them. Click a device or cable to inspect it.",
  cable: draft ? "Click empty space to add a bend. Click a device to finish. Backspace removes the last bend. Esc cancels." : `Cable: ${CT[cableType]?.n}. Click a device to pick a free port.`,
  ping: pingSrc ? `Ping from ${pingSrc}: click the destination.` : "Ping: click the source, then the destination.", dhcp: "DHCP: click a PC to run discover, offer, request, ack." }[mode] : "Pick a scenario and press Load."; }

async function load() { const spec = await api("GET", "/sandbox/examples/" + $("scn").value); apply(await api("POST", "/sandbox/load", spec)); sel = selCable = null; $("out").textContent = ""; setMode("select"); }
function apply(r) { topo = r.topology; rep = r.report; W = rep.floorplan.width_m || 60; H = rep.floorplan.height_m || 35; draw(); issues(); inspect(); hint(); }
async function act(p, b) { try { apply(await api("POST", p, b)); return true; } catch (e) { toast(e.message); return false; } }

// ---------------------------------------------------------------- drawing
function draw() {
  const p = $("plan"); p.innerHTML = ""; const b = p.getBoundingClientRect();
  scale = Math.max(2, Math.min((b.width - 40) / W, (b.height - 70) / H)); ox = 20; oy = 20; $("scale").textContent = `Floor plan ${W} × ${H} m · grid = 5 m`;
  const g = svgEl("g", {}, p);
  const bg = svgEl("rect", { id: "floor", x: X(0), y: Y(0), width: W * scale, height: H * scale, fill: "#101b26", stroke: "#3b5068", "stroke-width": 2 }, g);
  bg.addEventListener("pointerdown", (e) => { if (draft && mode === "cable") { const m = toM(e); draft.wp.push({ x: Math.max(0, Math.min(W, m.x)), y: Math.max(0, Math.min(H, m.y)) }); draw(); hint(); } else { sel = selCable = null; inspect(); draw(); } });
  for (let m = 5; m < W; m += 5) svgEl("line", { x1: X(m), y1: Y(0), x2: X(m), y2: Y(H), stroke: "#1b2a39", "pointer-events": "none" }, g);
  for (let m = 5; m < H; m += 5) svgEl("line", { x1: X(0), y1: Y(m), x2: X(W), y2: Y(m), stroke: "#1b2a39", "pointer-events": "none" }, g);
  (rep.floorplan.walls || []).forEach((w) => svgEl("line", { x1: X(w.x1), y1: Y(w.y1), x2: X(w.x2), y2: Y(w.y2), stroke: "#8a9bb0", "stroke-width": 5, "stroke-linecap": "round", "pointer-events": "none" }, g));
  rep.devices.filter((d) => d.kind === "ap").forEach((a) => svgEl("circle", { cx: X(a.x), cy: Y(a.y), r: Math.min(a.coverage_m, 150) * scale, fill: "#35a7ff10", stroke: "#35a7ff55", "stroke-dasharray": "5 5", "pointer-events": "none" }, g));
  rep.wifi.forEach((w) => { if (w.ap) { const a = pos(w.ap), c = pos(w.client); svgEl("line", { x1: X(a.x), y1: Y(a.y), x2: X(c.x), y2: Y(c.y), stroke: "#35a7ff", "stroke-dasharray": "2 4", "pointer-events": "none" }, g); const t = svgEl("text", { x: (X(a.x) + X(c.x)) / 2, y: (Y(a.y) + Y(c.y)) / 2 - 5, class: "tip", "text-anchor": "middle", "pointer-events": "none" }, g); t.textContent = `${w.rssi} dBm`; } });
  rep.cables.forEach((c) => { const col = c.ok ? CT[c.type].c : "#ff5d6c", pts = c.points.map((q) => `${X(q.x)},${Y(q.y)}`).join(" ");
    const isSel = selCable && selCable.a === c.a && selCable.a_if === c.a_if;
    svgEl("polyline", { points: pts, fill: "none", stroke: col, "stroke-width": (c.medium === "fiber" ? 3.4 : 2.4) + (isSel ? 2 : 0), "stroke-dasharray": c.ok ? "" : "8 6", "stroke-linejoin": "round", "pointer-events": "none" }, g);
    const hit = svgEl("polyline", { points: pts, fill: "none", stroke: "transparent", "stroke-width": 12, style: "cursor:pointer" }, g); hit.addEventListener("pointerdown", (e) => { e.stopPropagation(); if (mode === "select") { selCable = c; sel = null; inspect(); draw(); } });
    c.route.forEach((w) => svgEl("circle", { cx: X(w.x), cy: Y(w.y), r: 3.5, fill: col, "pointer-events": "none" }, g));
    const mid = midpoint(c.points), t = svgEl("text", { x: X(mid.x), y: Y(mid.y) - 5, "text-anchor": "middle", class: "tip", "pointer-events": "none", style: c.ok ? "" : "fill:#ff8d99!important" }, g); t.textContent = `${c.length_m} m`; });
  if (draft) { const a = pos(draft.a), pts = [{ x: a.x, y: a.y }, ...draft.wp]; if (draft.cur) pts.push(draft.cur); const len = plen(pts), over = len > CT[cableType].max, col = over ? "#ff5d6c" : CT[cableType].c;
    svgEl("polyline", { points: pts.map((q) => `${X(q.x)},${Y(q.y)}`).join(" "), fill: "none", stroke: col, "stroke-width": 2.5, "stroke-dasharray": "6 4", "pointer-events": "none" }, g);
    draft.wp.forEach((w) => svgEl("circle", { cx: X(w.x), cy: Y(w.y), r: 4, fill: col, "pointer-events": "none" }, g));
    if (draft.cur) { const t = svgEl("text", { x: X(draft.cur.x) + 12, y: Y(draft.cur.y) - 10, class: "tip", "pointer-events": "none", style: `fill:${col}!important;font-size:12px` }, g); t.textContent = `${len.toFixed(1)} m${over ? " (over limit)" : ""}`; } }
  rep.devices.forEach((d) => { const n = svgEl("g", { class: "node" + (sel === d.name ? " sel" : ""), transform: `translate(${X(d.x)},${Y(d.y)})`, style: mode === "select" ? "cursor:grab" : "cursor:pointer" }, g);
    svgEl("rect", { class: "box", x: -17, y: -17, width: 34, height: 34, rx: 8 }, n);
    const i = svgEl("g", { transform: "translate(-12,-12)", fill: "none", stroke: "#7fc4ff", "stroke-width": 1.6, "stroke-linecap": "round", "stroke-linejoin": "round", "pointer-events": "none" }, n); i.innerHTML = ICON[d.kind] || ICON.host;
    const t = svgEl("text", { y: 31, "pointer-events": "none" }, n); t.textContent = d.name;
    n.addEventListener("pointerdown", (e) => onNodeDown(e, d)); });
}
function midpoint(pts) { const half = plen(pts) / 2; let acc = 0; for (let i = 1; i < pts.length; i++) { const s = Math.hypot(pts[i].x - pts[i - 1].x, pts[i].y - pts[i - 1].y); if (acc + s >= half) { const f = (half - acc) / (s || 1); return { x: pts[i - 1].x + f * (pts[i].x - pts[i - 1].x), y: pts[i - 1].y + f * (pts[i].y - pts[i - 1].y) }; } acc += s; } return pts[0]; }

// ------------------------------------------------------------ interaction
function onNodeDown(e, d) {
  e.stopPropagation(); closeMenu();
  if (mode === "select") { drag = { name: d.name, sx: e.clientX, sy: e.clientY, moved: false }; $("plan").setPointerCapture(e.pointerId); }
  else onDeviceClick(d.name, e);
}
function onMove(e) {
  if (drag) { if (!drag.moved && Math.hypot(e.clientX - drag.sx, e.clientY - drag.sy) < 4) return; drag.moved = true; const m = toM(e), p = pos(drag.name); p.x = Math.max(0, Math.min(W, m.x)); p.y = Math.max(0, Math.min(H, m.y));
    rep.cables.forEach((c) => { c.points[0] = { x: pos(c.a).x, y: pos(c.a).y }; c.points[c.points.length - 1] = { x: pos(c.b).x, y: pos(c.b).y }; c.length_m = +plen(c.points).toFixed(1); }); draw(); }
  else if (draft) { draft.cur = toM(e); draw(); }
}
async function onUp(e) {
  if (!drag) return; const d = drag; drag = null;
  if (d.moved) { const p = pos(d.name); await act("/sandbox/move", { name: d.name, x: p.x, y: p.y }); }
  else { sel = d.name; selCable = null; $("cdev").textContent = "· " + d.name; $("cin").disabled = false; try { $("prompt").textContent = (await api("GET", `/cli/${d.name}/prompt`)).prompt; } catch (_) {} inspect(); draw(); }
}
async function onDeviceClick(n, e) {
  if (mode === "ping") { if (!pingSrc) { pingSrc = n; hint(); return; } const ip = firstIp(n); if (!ip) { log(`${n} has no IP address`); } else { const r = await api("POST", "/ping", { src: pingSrc, dst: ip, count: 4 }); log(`ping ${pingSrc} → ${n} (${ip}): ${r.error ? r.error : `${r.received}/${r.sent} replies`}`); } pingSrc = null; hint(); }
  else if (mode === "dhcp") { try { dhcpResult(n, await api("POST", "/dhcp", { host: n })); } catch (x) { toast(x.message); } }
  else if (mode === "cable") {
    if (draft && n === draft.a) { toast("Pick a different device for the other end"); return; }
    const ports = await api("GET", `/sandbox/ports/${n}`), rect = $("stage").getBoundingClientRect();
    showMenu(n, ports, e.clientX - rect.left, e.clientY - rect.top, (port) => {
      if (!draft) { draft = { a: n, a_if: port, wp: [], cur: null }; hint(); draw(); }
      else { const d = draft; draft = null; act("/sandbox/cable", { a: d.a, a_if: d.a_if, b: n, b_if: port, type: cableType, route: d.wp }).then(() => { hint(); draw(); }); }
    });
  }
}
function showMenu(n, ports, x, y, pick) {
  const med = CT[cableType].m, m = $("menu"); menuOpen = true; const usable = ports.filter((p) => p.medium === med);
  m.innerHTML = `<h5>${n}: ${CT[cableType].n} needs a ${med === "fiber" ? "fibre (SFP)" : "copper (RJ45)"} port</h5>` + (usable.length ? "" : `<div class="pr dis">${n} has no ${med} ports</div>`) +
    ports.map((p, i) => { const ok = !p.occupied && p.medium === med; const why = p.occupied ? `in use → ${p.peer}` : p.medium !== med ? `${p.medium} port` : "free"; return `<div class="pr ${ok ? "" : "dis"}" data-i="${i}"><span>${p.name.replace("GigabitEthernet", "Gi").replace("FastEthernet", "Fa")}</span><span class="med ${p.medium}">${p.medium === "fiber" ? "fibre" : "copper"}</span><span class="st">${why}</span></div>`; }).join("");
  m.hidden = false; const st = $("stage").getBoundingClientRect(); m.style.left = Math.min(x + 14, st.width - 260) + "px"; m.style.top = Math.max(6, Math.min(y - 20, st.height - m.offsetHeight - 10)) + "px";
  m.querySelectorAll(".pr:not(.dis)").forEach((el) => el.onclick = (ev) => { ev.stopPropagation(); closeMenu(); pick(ports[+el.dataset.i].name); });
}
function closeMenu() { $("menu").hidden = true; menuOpen = false; }
function cancelDraft() { if (draft) { draft = null; hint(); if (rep) draw(); } }
document.addEventListener("pointerdown", (e) => { if (menuOpen && !e.target.closest("#menu") && !e.target.closest(".node")) closeMenu(); });

function startPaletteDrag(e, kind) {
  e.preventDefault(); if (!rep) { toast("Load a scenario first (Blank floor plan to start empty)"); return; }
  const gh = document.createElement("div"); gh.id = "ghost"; gh.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="#7fc4ff" stroke-width="1.6">${ICON[kind]}</svg>`; document.body.appendChild(gh);
  const mv = (ev) => { gh.style.left = ev.clientX - 17 + "px"; gh.style.top = ev.clientY - 17 + "px"; }; mv(e);
  const up = (ev) => { document.removeEventListener("pointermove", mv); document.removeEventListener("pointerup", up); gh.remove(); const r = $("plan").getBoundingClientRect();
    if (ev.clientX > r.left + ox && ev.clientX < r.right && ev.clientY > r.top + oy && ev.clientY < r.bottom) { const m = toM(ev); act("/sandbox/device", { kind, x: Math.max(0, Math.min(W, m.x)), y: Math.max(0, Math.min(H, m.y)) }); } };
  document.addEventListener("pointermove", mv); document.addEventListener("pointerup", up);
}

// --------------------------------------------------------------- panels
function firstIp(n) { const d = dev(n); const ifs = Array.isArray(d.interfaces) ? d.interfaces : Object.values(d.interfaces || {}); const i = ifs.find((x) => x.ip); return i && i.ip; }
function dhcpResult(n, r) {
  log(r.lease ? `DHCP ${n}: leased ${r.lease.ip}/${r.lease.prefix}, gateway ${r.lease.gateway}, DNS ${r.lease.dns}` : `DHCP ${n}: no lease`);
  api("GET", "/topology").then((t) => { topo = t; inspect(); });
  const box = $("issues"); box.querySelectorAll(".dh").forEach((e) => e.remove());
  const add = (c, t) => { const d = document.createElement("div"); d.className = "iss dh " + c; d.textContent = t; box.appendChild(d); };
  if (r.lease && r.lease.dns === "6.6.6.6") add("bad", `${n} accepted a lease from a ROGUE DHCP server (gateway ${r.lease.gateway}, DNS 6.6.6.6).`);
  else if (r.lease) add("ok", `${n} got the legitimate lease (gateway ${r.lease.gateway}).`);
  (r.security_log || []).forEach((e) => add("warn", `Switch blocked: ${e.detail} (${e.interface})`));
}
function issues() {
  const b = $("issues"); b.innerHTML = ""; const add = (c, t) => { const d = document.createElement("div"); d.className = "iss " + c; d.textContent = t; b.appendChild(d); };
  rep.cables.filter((c) => !c.ok).forEach((c) => add("bad", `${c.a} ↔ ${c.b}: ${c.reason}`));
  rep.wifi.forEach((w) => w.ok ? (w.rssi < -70 && add("warn", `${w.client}: weak Wi-Fi (${w.rssi} dBm on ${w.ap})`)) : add("bad", `${w.client}: no Wi-Fi (${w.error})`));
  rep.problems.forEach((p) => add("bad", JSON.stringify(p)));
  if (!b.children.length) add("ok", "No physical problems.");
}
function inspect() {
  const b = $("insp");
  if (selCable) { const c = rep.cables.find((x) => x.a === selCable.a && x.a_if === selCable.a_if); if (!c) { selCable = null; return inspect(); }
    b.className = ""; b.innerHTML = `<div><b>Cable</b>${CT[c.type].n}</div><div><b>Ends</b>${c.a} ${c.a_if} ↔ ${c.b} ${c.b_if}</div><div><b>Length</b>${c.length_m} m (limit ${c.max_m} m)</div><div><b>Bends</b>${c.route.length}</div><div><b>Link</b>${c.ok ? "up" : "DOWN: too long"}</div><button class="btn danger" id="delc">Remove cable</button>`;
    $("delc").onclick = () => { selCable = null; act("/sandbox/cable/delete", { device: c.a, interface: c.a_if }); }; return; }
  if (!sel || !dev(sel)) { b.className = "muted"; b.textContent = "Click a device or cable."; return; } b.className = "";
  const d = dev(sel), p = pos(sel), ifs = Array.isArray(d.interfaces) ? d.interfaces : Object.values(d.interfaces || {});
  b.innerHTML = `<div><b>Name</b>${d.name}</div><div><b>Type</b>${LABEL[d.kind] || d.kind}</div><div><b>Position</b>${p.x} m, ${p.y} m</div>` + ifs.filter((i) => i.ip).map((i) => `<div><b>${i.name.replace("GigabitEthernet", "Gi").replace("FastEthernet", "Fa")}</b>${i.ip}/${i.prefix}</div>`).join("") +
    (d.kind === "host" || d.kind === "router" ? `<div style="margin-top:8px"><select id="ipi">${ifs.map((i) => `<option>${i.name}</option>`).join("")}</select> <input id="ipa" placeholder="10.0.0.5"> /<input id="ipp" value="24" style="width:34px"> <button class="btn" id="ipset">Set IP</button></div>` : "") + `<button class="btn danger" id="deld">Delete device</button>`;
  $("deld").onclick = () => { const n = sel; sel = null; act("/sandbox/device/delete", { name: n }); };
  if ($("ipset")) $("ipset").onclick = () => act("/sandbox/ip", { device: sel, interface: $("ipi").value, ip: $("ipa").value, prefix: +$("ipp").value });
}
async function demo() {
  const d = QS.get("demo"); if (!d) return;
  if (d === "dhcp") { dhcpResult("PC1", await api("POST", "/dhcp", { host: "PC1" })); sel = "PC1"; inspect(); draw(); }
  if (d === "menu") { cableType = "cat6"; setMode("cable"); badge(); const ports = await api("GET", "/sandbox/ports/SW1"), p = pos("SW1"); const r = $("plan").getBoundingClientRect(), st = $("stage").getBoundingClientRect(); draft = null; showMenu("SW1", ports, X(p.x) + r.left - st.left, Y(p.y) + r.top - st.top, () => {}); }
  if (d === "bend") { cableType = "cat6"; setMode("cable"); badge(); const a = pos("PC2"); draft = { a: "PC2", a_if: "eth0", wp: [{ x: 8, y: 30 }, { x: 40, y: 30 }, { x: 40, y: 16 }], cur: { x: 32, y: 14 } }; draw(); hint(); }
}
boot();
