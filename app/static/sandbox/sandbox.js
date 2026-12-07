// Pure HTTP client: talks to the engine only through /api/*.  Replace freely.
const WID = "sandbox-" + (localStorage.getItem("sbx") || (localStorage.setItem("sbx", Math.random().toString(36).slice(2, 8)), localStorage.getItem("sbx")));
const $ = (id) => document.getElementById(id), NS = "http://www.w3.org/2000/svg", QS = new URLSearchParams(location.search);
let LANG = "en", DICT = {}, EN = null;
const t = (k, v = {}) => String((DICT[k] ?? (EN && EN[k]) ?? k)).replace(/\{(\w+)\}/g, (_, n) => v[n] ?? "");
const BUILD = (document.currentScript && new URL(document.currentScript.src).searchParams.get("v")) || String(Date.now());
const loadDict = async (l) => { const r = await fetch(`/static/sandbox/i18n/${l}.json?v=${BUILD}`, { cache: "no-store" }); if (!r.ok) throw new Error(l); return r.json(); };
async function setLang(l) {
  try { EN = EN || await loadDict("en"); DICT = l === "en" ? EN : await loadDict(l); }
  catch (e) { const b = document.createElement("div"); b.style.cssText = "position:fixed;bottom:0;left:0;right:0;z-index:99;pointer-events:none;background:#ff5d6c;color:#fff;padding:8px 14px;font:14px sans-serif"; b.textContent = "Не удалось загрузить тексты интерфейса. Обновите страницу: Ctrl+F5. / Could not load the interface texts. Reload the page: Ctrl+F5."; document.body.prepend(b); DICT = DICT || {}; EN = EN || {}; }
   LANG = l; localStorage.setItem("sbx-lang", l); document.documentElement.lang = l;
  $("lang").value = l; applyStatic(); if (window.refreshPanelTips) refreshPanelTips(); if ($("cpal")) buildCustomPalette(); setLegend(); badge(); hint(); if (rep) { draw(); issues(); inspect(); renderAudit(); }
}
function applyStatic() {
  document.querySelectorAll("[data-i18n]").forEach((e) => e.textContent = t(e.dataset.i18n));
  document.querySelectorAll("[data-i18n-ph]").forEach((e) => e.placeholder = t(e.dataset.i18nPh));
  document.querySelectorAll(".pal-i[data-k]").forEach((e) => e.querySelector("span").textContent = t("kind." + e.dataset.k));
  document.querySelectorAll(".ct").forEach((e) => { e.querySelector("b").textContent = t("ct." + e.dataset.t); e.querySelector("small").textContent = t("ctd." + e.dataset.t); });
  if (!rep) $("insp").textContent = t("panel.none");
  document.querySelectorAll("#side .card > h4").forEach((h) => { if (!h.querySelector(".chev")) h.insertAdjacentHTML("afterbegin", '<i class="chev"></i>'); });
}
const api = async (m, p, b) => { const r = await fetch("/api" + p, { method: m, headers: { "Content-Type": "application/json", "X-Workspace": WID }, body: b ? JSON.stringify(b) : undefined }); const j = await r.json().catch(() => ({})); if (!r.ok) { throw new Error(j.code && ("err." + j.code) in DICT ? t("err." + j.code, j.params) : (j.detail || t("err.default"))); } return j; };
const CT = { cat5e: { c: "#c9a227", m: "copper", max: 100 }, cat6: { c: "#35a7ff", m: "copper", max: 100 }, fiber_mm: { c: "#ff9f43", m: "fiber", max: 550 }, fiber_sm: { c: "#ff5de0", m: "fiber", max: 10000 } };
const cname = (k) => t("ct." + k);
const ICON = {
  internet: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3.5 3.5 3.5 14.5 0 18M12 3c-3.5 3.5-3.5 14.5 0 18"/>',
  "ci-pc": '<rect x="4" y="5" width="16" height="11" rx="1.5"/><path d="M9 20h6M12 16v4"/>',
  "ci-laptop": '<rect x="5" y="5" width="14" height="10" rx="1.5"/><path d="M2.5 19h19"/>',
  "ci-server": '<rect x="4" y="3.5" width="16" height="6" rx="1.5"/><rect x="4" y="13.5" width="16" height="6" rx="1.5"/><path d="M8 6.5h.01M8 16.5h.01"/>',
  "ci-nas": '<rect x="5" y="3.5" width="14" height="17" rx="1.5"/><path d="M8.5 8h7M8.5 12h7M8.5 16h2"/>',
  "ci-printer": '<path d="M7 9V4h10v5M7 17H4.5v-8h15v8H17"/><rect x="7" y="14" width="10" height="6"/>',
  "ci-camera": '<circle cx="12" cy="10" r="6.5"/><circle cx="12" cy="10" r="2.2"/><path d="M8.5 20h7M12 16.5V20"/>',
  "ci-phone": '<rect x="5" y="4" width="14" height="16" rx="2"/><path d="M8 8h8M9 12h.01M12 12h.01M15 12h.01"/>',
  "ci-display": '<rect x="3" y="4" width="18" height="12" rx="1.5"/><path d="M8 20h8M12 16v4"/>',
  "ci-sensor": '<circle cx="12" cy="12" r="2.2"/><path d="M7.5 7.5a6.4 6.4 0 0 0 0 9M16.5 7.5a6.4 6.4 0 0 1 0 9M4.7 4.7a10.4 10.4 0 0 0 0 14.6M19.3 4.7a10.4 10.4 0 0 1 0 14.6"/>',
  "ci-plc": '<rect x="4" y="3.5" width="16" height="17" rx="1.5"/><path d="M8 8h3M8 12h3M8 16h3M14 8h2M14 12h2M14 16h2"/>',
  "ci-switch": '<rect x="2.5" y="8" width="19" height="8" rx="1.5"/><path d="M6 12h.01M10 12h.01M14 12h.01M18 12h.01"/>',
  "ci-router": '<circle cx="12" cy="12" r="8"/><path d="M12 7v10M7 12h10"/>',
  "ci-ap": '<path d="M5 10a10 10 0 0 1 14 0M8 13a6 6 0 0 1 8 0"/><circle cx="12" cy="17" r="1.5"/>',
  "ci-tablet": '<rect x="4" y="3.5" width="16" height="17" rx="2"/><path d="M11 17.5h2"/>',
  "ci-scanner": '<rect x="3" y="11" width="18" height="7" rx="1.5"/><path d="M3 8l18 0M7 14.5h.01"/>',
  "ci-speaker": '<rect x="6" y="3.5" width="12" height="17" rx="2"/><circle cx="12" cy="14" r="3"/><circle cx="12" cy="7.5" r="1"/>',
  homerouter: '<rect x="3" y="13" width="18" height="6" rx="1.5"/><path d="M7 13V6M17 13V6M10 16h.01M14 16h.01"/>',
  host: '<rect x="4" y="5" width="16" height="11" rx="1.5"/><path d="M9 20h6M12 16v4"/>', switch: '<rect x="2.5" y="8" width="19" height="8" rx="1.5"/><path d="M6 12h.01M10 12h.01M14 12h.01M18 12h.01"/>',
  router: '<circle cx="12" cy="12" r="8"/><path d="M12 7v10M7 12h10"/>', ap: '<path d="M5 10a10 10 0 0 1 14 0M8 13a6 6 0 0 1 8 0"/><circle cx="12" cy="17" r="1.5"/>',
  "wifi-client": '<rect x="7" y="3" width="10" height="18" rx="2"/><path d="M11 18h2"/>',
  mswitch: '<rect x="2.5" y="10" width="19" height="8" rx="1.5"/><path d="M6 14h.01M10 14h.01M14 14h.01"/><circle cx="18" cy="5.5" r="1.8"/><path d="M18 2.5v1M18 7.5v1M15.4 4l.9.5M20.6 7l-.9-.5M15.4 7l.9-.5M20.6 4l-.9.5"/>',
  poeswitch: '<rect x="2.5" y="9" width="19" height="8" rx="1.5"/><path d="M6 13h.01M10 13h.01M14 13h.01"/><path d="M18.5 3.5l-2.5 3.5h3l-2.5 3.5"/>',
  ipcam: '<circle cx="12" cy="10" r="6.5"/><circle cx="12" cy="10" r="2.2"/><path d="M8.5 20h7M12 16.5V20"/>',
  ipphone: '<rect x="5" y="4" width="14" height="16" rx="2"/><path d="M8 8h8M9 12h.01M12 12h.01M15 12h.01M9 15.5h.01M12 15.5h.01M15 15.5h.01"/>' };
const LABEL = new Proxy({}, { get: (_, k) => t("kind." + k) });
let view = { z: 1, px: 0, py: 0 }, baseScale = 10, pan = null, ptrs = new Map(), pinch = null, dv = null, rep = null, topo = null, mode = "select", sel = null, selCable = null, cableType = localStorage.getItem("sbx-cable") || null, draft = null, pingSrc = null, selZone = null, zdraft = null, zres = null;
let W = 60, H = 35, scale = 10, ox = 20, oy = 20, drag = null, menuOpen = false;
let showPorts = localStorage.getItem("sbx-ports") !== "0";   // port-name labels at cable ends (on by default)
const svgEl = (t, a = {}, p) => { const e = document.createElementNS(NS, t); for (const k in a) e.setAttribute(k, a[k]); if (p) p.appendChild(e); return e; };
const X = (m) => ox + m * scale, Y = (m) => oy + m * scale;
const dev = (n) => topo.devices.find((d) => d.name === n), pos = (n) => rep.devices.find((d) => d.name === n);
const toM = (e) => { const r = $("plan").getBoundingClientRect(); return { x: Math.round(((e.clientX - r.left - ox) / scale) * 10) / 10, y: Math.round(((e.clientY - r.top - oy) / scale) * 10) / 10 }; };
const plen = (pts) => pts.reduce((s, p, i) => i ? s + Math.hypot(p.x - pts[i - 1].x, p.y - pts[i - 1].y) : 0, 0);
const shortIf = (n) => String(n || "").replace("GigabitEthernet", "Gi").replace("FastEthernet", "Fa");
const toast = (t) => { const e = $("toast"); e.textContent = t; e.hidden = false; clearTimeout(toast.t); toast.t = setTimeout(() => e.hidden = true, 4000); };
const log = (t) => { $("out").textContent += t + "\n"; $("out").scrollTop = 1e9; };

function boot() {
  const LP = setLang(QS.get("lang") || localStorage.getItem("sbx-lang") || ((navigator.language || "en").slice(0, 2) === "ru" ? "ru" : "en"));
  $("pal").innerHTML = ["host", "switch", "mswitch", "poeswitch", "router", "homerouter", "ap", "ipcam", "ipphone", "wifi-client", "internet"].map((k) => `<div class="pal-i" data-k="${k}"><svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#7fc4ff" stroke-width="1.6">${ICON[k]}</svg><span></span></div>`).join("");
  buildCustomPalette(); initCustom();
  document.querySelectorAll(".pal-i[data-k]").forEach((el) => el.addEventListener("pointerdown", (e) => startPaletteDrag(e, el.dataset.k)));
  $("ctypes").innerHTML = Object.entries(CT).map(([k, v]) => `<div class="ct" data-t="${k}"><i style="border-color:${v.c}"></i><div><b></b><small></small></div></div>`).join("");
  document.querySelectorAll(".ct").forEach((el) => el.onclick = () => { cableType = el.dataset.t; localStorage.setItem("sbx-cable", cableType); $("modal").hidden = true; setMode("cable"); });
  $("mcancel").onclick = () => $("modal").hidden = true; $("cableBadge").onclick = () => $("modal").hidden = false;
  api("GET", "/sandbox/examples").then(async (l) => { await LP.catch(() => {}); $("scn").innerHTML = l.map((e) => `<option value="${e.id}">${e.name}</option>`).join(""); const q = QS.get("s"); if (q) { $("scn").value = q; load().then(demo); } });
  $("load").onclick = load;
  document.querySelectorAll("#modes button").forEach((b) => b.onclick = () => { if (b.dataset.m === "cable" && !cableType) { $("modal").hidden = false; return; } setMode(b.dataset.m); });
  $("cform").onsubmit = async (e) => { e.preventDefault(); const c = $("cin").value; $("cin").value = ""; if (!sel) return; try { const r = await api("POST", "/cli", { device: sel, command: c }); log(`${$("prompt").textContent}${c}\n${r.output}`); $("prompt").textContent = r.prompt; } catch (x) { toast(x.message); } };
  window.addEventListener("keydown", (e) => { if (e.key === "Escape") { zdraft = null; cancelDraft(); closeMenu(); $("modal").hidden = true; } if ((e.key === "Backspace" || e.key === "Delete") && draft && document.activeElement.tagName !== "INPUT") { draft.wp.pop(); draw(); } });
  $("plan").addEventListener("pointerdown", (e) => ptrs.set(e.pointerId, { x: e.clientX, y: e.clientY }), true); $("plan").addEventListener("pointercancel", (e) => { ptrs.delete(e.pointerId); pinch = null; }); $("plan").addEventListener("wheel", (e) => { e.preventDefault(); zoomAt(e.deltaY < 0 ? 1.15 : 1 / 1.15, e.clientX, e.clientY); }, { passive: false }); $("bAudit").onclick = runAudit; $("zin").onclick = () => { const r = $("plan").getBoundingClientRect(); zoomAt(1.3, r.left + r.width / 2, r.top + r.height / 2); }; $("zout").onclick = () => { const r = $("plan").getBoundingClientRect(); zoomAt(1 / 1.3, r.left + r.width / 2, r.top + r.height / 2); }; $("zfit").onclick = fitView;
  $("plan").addEventListener("pointermove", onMove); $("plan").addEventListener("pointerup", onUp); $("plan").addEventListener("contextmenu", (e) => { if (draft) { e.preventDefault(); cancelDraft(); } });
  window.addEventListener("resize", () => rep && draw());
  $("bPower").onclick = powerCycle; $("bProbe").onclick = probe;
  $("bPorts").classList.toggle("on", showPorts);
  $("bPorts").onclick = () => { showPorts = !showPorts; localStorage.setItem("sbx-ports", showPorts ? "1" : "0"); $("bPorts").classList.toggle("on", showPorts); if (rep) draw(); };
  fetch("/api/version", { cache: "no-store" }).then((r) => r.json()).then((v) => { $("ver").textContent = v.version; if (String(v.version) !== BUILD && !sessionStorage.getItem("sbx-rl")) { sessionStorage.setItem("sbx-rl", "1"); location.reload(); } }).catch(() => {});
  $("lang").onchange = () => setLang($("lang").value);
  $("tbUndo").onclick = () => { if (draft) { draft.wp.pop(); draw(); } }; $("tbCancel").onclick = cancelDraft;
}
function setLegend() { $("legend").innerHTML = Object.entries(CT).map(([k, v]) => `<div class="lg"><i style="border-color:${v.c}"></i>${cname(k)} (${t("ctd." + k).split(", ")[1]})</div>`).join("") + `<div class="lg"><i style="border-color:#ff5d6c;border-top-style:dashed"></i>${t("legend.toolong")}</div>`; }
function setMode(m) { mode = m; pingSrc = null; zdraft = null; cancelDraft(); closeMenu(); document.querySelectorAll("#modes button").forEach((x) => x.classList.toggle("on", x.dataset.m === m)); badge(); hint(); if (rep) draw(); }
function badge() { const b = $("cableBadge"); b.hidden = !cableType; if (cableType) { b.textContent = t("cable.badge", { name: cname(cableType) }); b.style.borderColor = CT[cableType].c; b.style.color = CT[cableType].c; } }
function hint() { $("hint").textContent = !rep ? t("hint.load") : mode === "cable" ? (draft ? t("hint.cable.draft") : t("hint.cable", { name: cname(cableType) })) : mode === "ping" ? (pingSrc ? t("hint.ping.dst", { src: pingSrc }) : t("hint.ping")) : t("hint." + mode); $("touchbar").hidden = !(draft && mode === "cable"); }

async function load() {
  if (!$("scn").value) { try { const l = await api("GET", "/sandbox/examples"); $("scn").innerHTML = l.map((e) => `<option value="${e.id}">${e.name}</option>`).join(""); } catch (e) { toast(e.message); return; } }
  const spec = await api("GET", "/sandbox/examples/" + $("scn").value); view = { z: 1, px: 0, py: 0 }; apply(await api("POST", "/sandbox/load", spec)); sel = selCable = null; $("out").textContent = ""; setMode("select"); }
// ---------------------------------------------------------------- tooltips
const TIPMAP = [["#modes [data-m=select]", "tip.mode.select"], ["#modes [data-m=cable]", "tip.mode.cable"], ["#modes [data-m=ping]", "tip.mode.ping"], ["#modes [data-m=dhcp]", "tip.mode.dhcp"], ["#modes [data-m=zone]", "tip.mode.zone"],
  ["#lang", "tip.lang"], ["#scn", "tip.scn"], ["#load", "tip.load"], ["#cableBadge", "tip.badge"], ["#zin", "tip.zin"], ["#zout", "tip.zout"], ["#zfit", "tip.zfit"], ["#tbUndo", "tip.tbUndo"], ["#tbCancel", "tip.tbCancel"],
  ["#bAudit", "tip.bAudit"], ["#bPower", "tip.bPower"], ["#bProbe", "tip.bProbe"], ["#bPorts", "tip.bPorts"], ["#ver", "tip.ver"], ["#cin", "tip.cin"], ["#deld", "tip.deld"], ["#delc", "tip.delc"], ["#ipi", "tip.ipi"], ["#ipa", "tip.ipa"], ["#ipp", "tip.ipp"], ["#ipset", "tip.ipset"],
  ["#palette h4:first-child", "tip.pal"], ["#palette h4:nth-of-type(2)", "tip.cables"], ["#menu", "tip.menu"], ["#audit .mx", "tip.matrix"], ["#audit .lvl", "tip.level"],
  ["#audit td.leak", "tip.cell.leak"], ["#audit td.brk", "tip.cell.brk"], ["#audit td.okc", "tip.cell.okc"], ["#audit td.blk", "tip.cell.blk"], ["#audit td.self", "tip.cell.self"], ["#plan .node", "tip.node"], ["#plan .cab", "tip.cable"]];
const CARDS = { "panel.selected": "tip.panel.selected", "panel.issues": "tip.panel.issues", "panel.audit": "tip.panel.audit", "panel.dhcp": "tip.panel.dhcp" };
let tipEl = null, tipT = null, tipFor = null, tipLong = false;
function annotateTips() {
  TIPMAP.forEach(([s, k]) => document.querySelectorAll(s).forEach((e) => { if (!e.dataset.tip) e.dataset.tip = k; }));
  document.querySelectorAll(".pal-i").forEach((e) => e.dataset.tip = "tip.kind." + e.dataset.k);
  document.querySelectorAll(".ct").forEach((e) => e.dataset.tip = "tip.ct." + e.dataset.t);
  const lg = [...document.querySelectorAll("#legend .lg")], keys = Object.keys(CT);
  lg.forEach((e, i) => e.dataset.tip = i < keys.length ? "tip.ct." + keys[i] : "tip.legend.toolong");
  document.querySelectorAll(".card > h4[data-i18n]").forEach((h) => {
    const k = CARDS[h.dataset.i18n] || (h.dataset.i18n === "panel.console" ? "tip.panel.console" : null);
    if (k && !h.querySelector(".qm")) { h.dataset.tip = k; const q = document.createElement("span"); q.className = "qm"; q.tabIndex = 0; q.setAttribute("role", "button"); q.textContent = "?"; q.dataset.tip = k; q.setAttribute("aria-label", t("tip.help")); h.appendChild(q); }
  });
  document.querySelectorAll("[data-tip]").forEach((e) => { if (!e.matches("button,input,select,a,textarea,[tabindex]") && !(e instanceof SVGElement)) e.tabIndex = 0; });
}
const tipText = (e) => e.dataset.tip ? t(e.dataset.tip) : "";
function hideTip() { clearTimeout(tipT); tipT = null; tipFor = null; if (tipEl) tipEl.hidden = true; }
function showTip(e) {
  const s = tipText(e); if (!s || s === e.dataset.tip) return;
  tipEl.textContent = s; tipEl.hidden = false; tipFor = e;
  const r = e.getBoundingClientRect(), w = tipEl.offsetWidth, h = tipEl.offsetHeight, vw = innerWidth, vh = innerHeight;
  let x = Math.min(Math.max(8, r.left + r.width / 2 - w / 2), vw - w - 8), y = r.bottom + 8; if (y + h > vh - 8) y = Math.max(8, r.top - h - 8);
  tipEl.style.left = x + "px"; tipEl.style.top = y + "px";
}
function initTips() {
  tipEl = document.createElement("div"); tipEl.id = "tip"; tipEl.setAttribute("role", "tooltip"); tipEl.hidden = true; document.body.appendChild(tipEl);
  let raf = 0; new MutationObserver(() => { cancelAnimationFrame(raf); raf = requestAnimationFrame(annotateTips); }).observe(document.body, { childList: true, subtree: true });
  annotateTips();
  const find = (t_) => t_ && t_.closest ? t_.closest("[data-tip]") : null;
  document.addEventListener("mouseover", (ev) => { const e = find(ev.target); if (e === tipFor) return; hideTip(); if (e && !drag && !draft) { tipFor = e; tipT = setTimeout(() => showTip(e), 600); } });
  document.addEventListener("mouseout", (ev) => { if (!ev.relatedTarget || !find(ev.relatedTarget) || find(ev.relatedTarget) !== tipFor) hideTip(); });
  document.addEventListener("focusin", (ev) => { const e = find(ev.target); if (e) { hideTip(); showTip(e); } });
  document.addEventListener("focusout", hideTip);
  document.addEventListener("keydown", (ev) => { if (ev.key === "Escape") hideTip(); });
  document.addEventListener("scroll", hideTip, true);
  document.addEventListener("click", (ev) => { if (tipLong) { tipLong = false; ev.stopPropagation(); ev.preventDefault(); return; } const q = ev.target.closest && ev.target.closest(".qm"); if (q) { tipFor === q ? hideTip() : (hideTip(), showTip(q)); } else if (tipEl && !tipEl.hidden) hideTip(); }, true);
  let lp = null;  // touch: long press shows the hint
  document.addEventListener("pointerdown", (ev) => { if (ev.pointerType !== "touch") return; const e = find(ev.target); clearTimeout(lp); if (e) lp = setTimeout(() => { if (!drag && !draft && !pan) { showTip(e); tipLong = true; setTimeout(() => tipLong = false, 800); } }, 600); }, true);
  ["pointerup", "pointercancel", "pointermove"].forEach((n) => document.addEventListener(n, (ev) => { if (ev.pointerType === "touch") clearTimeout(lp); }, true));
}
const LVC = ["#4fc3f7", "#81c784", "#ffb74d", "#ba68c8", "#e57373", "#f06292", "#a1887f"], lvlColor = (l) => LVC[[...String(l)].reduce((a, c) => a + c.charCodeAt(0), 0) % LVC.length];
function apply(r) { av = null; topo = r.topology; rep = r.report; W = rep.floorplan.width_m || 60; H = rep.floorplan.height_m || 35; draw(); issues(); inspect(); hint(); refreshDhcp(); }
async function act(p, b) { try { apply(await api("POST", p, b)); return true; } catch (e) { toast(e.message); return false; } }

let av = null, acell = null;
async function runAudit() { try { av = await api("GET", "/sandbox/audit"); acell = null; } catch (e) { toast(e.message); return; } renderAudit(); }
function renderAudit() {
  const b = $("audit"); if (!av) { b.textContent = t("audit.none"); return; } b.className = "";
  const find = (f) => t("find." + f.code, { device: f.device, port: f.port || "", vlan: f.vlan, peer: f.peer || "", switch: f.switch || "", subnet: f.subnet || "", v1: (f.vlans || [])[0], v2: (f.vlans || [])[1] });
  let h = `<div class="kv" data-tip="tip.summary">${esc(t("audit.summary", av.summary))}</div>`;
  h += [...new Set(av.hosts.map((x) => x.level).filter(Boolean))].map((l) => `<span class="lvl"><i style="background:${lvlColor(l)}"></i>${esc(l)}</span>`).join("");
  if (!av.leaks.length && !av.broken.length) h += `<div class="iss ok" data-tip="tip.ok">${esc(t("audit.clean"))}</div>`;
  if (av.leaks.length) h += `<h4 style="margin-top:8px">${t("audit.leaks")}</h4>` + av.leaks.map((l) => `<div class="iss bad" data-tip="tip.leak">${esc(l.src)} → ${esc(l.dst)}: ${esc(l.open.join(", "))}</div>`).join("");
  if (av.broken.length) h += `<h4 style="margin-top:8px">${t("audit.broken")}</h4>` + av.broken.map((l) => `<div class="iss warn" data-tip="tip.broken">${esc(l.src)} → ${esc(l.dst)}: ${esc(l.blocked.join(", "))}</div>`).join("");
  if (av.findings.length) h += `<h4 style="margin-top:8px">${t("audit.findings")}</h4>` + av.findings.map((f) => `<div class="iss ${f.severity === "bad" ? "bad" : "warn"}" data-tip="tip.find.${f.code}">${esc(find(f))}</div>`).join("");
  const hs = av.hosts, key = {}; av.cells.forEach((c) => key[c.src + ">" + c.dst] = c);
  const isLeak = (s, d) => av.leaks.some((l) => l.src === s && l.dst === d), isBr = (s, d) => av.broken.some((l) => l.src === s && l.dst === d);
  h += `<h4 style="margin-top:8px">${t("audit.matrix")}</h4><div class="mx"><table><tr><th></th>${hs.map((x) => `<th>${esc(x.name)}</th>`).join("")}</tr>` + hs.map((s) => `<tr><th>${esc(s.name)}</th>` + hs.map((d) => {
    if (s === d) return `<td class="self"></td>`; const c = key[s.name + ">" + d.name];
    const cls = isLeak(s.name, d.name) ? "leak" : isBr(s.name, d.name) ? "brk" : c.reach ? "okc" : "blk";
    return `<td class="${cls}" data-s="${esc(s.name)}" data-d="${esc(d.name)}"></td>`; }).join("") + `</tr>`).join("") + `</table></div><div class="muted">${t("audit.hint")}</div><div id="adetail"></div>`;
  if (!(av.hosts.some((x) => x.level))) h += `<div class="muted" data-tip="tip.nopolicy">${t("audit.nopolicy")}</div>`;
  b.innerHTML = h;
  b.querySelectorAll("td[data-s]").forEach((td) => td.onclick = () => cellDetail(td.dataset.s, td.dataset.d));
}
function cellDetail(s, d) {
  const c = av.cells.find((x) => x.src === s && x.dst === d); if (!c) return;
  const leak = av.leaks.some((l) => l.src === s && l.dst === d), br = av.broken.some((l) => l.src === s && l.dst === d);
  const state = leak ? t("cell.leak") : br ? t("cell.broken") : c.reach ? (c.policy === "deny" || c.policy === "any" ? t("cell.reach") : t("cell.ok")) : t("cell.blocked");
  const ports = Object.entries(c.tcp).filter(([, v]) => v !== "blocked").map(([p, v]) => p + (v === "open" ? "" : " (closed)"));
  let h = `<div class="kv"><b>${esc(t("cell.detail", { src: s, dst: d, state }))}</b></div>`;
  h += `<div class="kv">${esc(c.icmp ? t("cell.icmp_yes") : t("cell.icmp_no"))}</div>`;
  h += `<div class="kv">${esc(ports.length ? t("cell.reach_on", { ports: ports.join(", ") }) : t("cell.none"))}</div>`;
  (c.why_blocked || []).forEach((w) => h += `<div class="kv">${esc(t("cell.blocked_at", { device: w.device, port: w.port, why: t("why." + w.why, { acl: w.acl || "", vlan: w.vlan || "", dst: w.dst || "" }) }))}</div>`);
  $("adetail").innerHTML = h;
}
async function refreshDhcp() { try { dv = await api("GET", "/sandbox/dhcp"); } catch (_) { dv = null; } renderDhcp(); if (rep) draw(); }
const srcText = (c) => c.source === "dhcp" ? t("src.dhcp", { server: c.server }) : c.source === "apipa" ? t("src.apipa") : c.source === "static" ? t("src.static") : t("src.none");
function renderDhcp(tl) {
  const b = $("dhcp"); if (!dv) { b.textContent = t("dhcp.none"); return; } b.className = "";
  const alert = (a) => t("alert." + a.code, { servers: (a.servers || []).join(", "), subnets: (a.subnets || []).join(", "), hosts: (a.hosts || []).join(", "), device: a.device, iface: shortIf(a.iface || ""), peer: a.peer || "" });
  let h = (dv.alerts || []).map((a) => `<div class="iss ${a.code === "consumer_router" || a.code === "multi_server" ? "warn" : "bad"}" data-tip="tip.alert.${a.code}">${esc(alert(a))}</div>`).join("");
  h += `<h4 style="margin-top:8px" data-tip="tip.dhcp.servers">${t("dhcp.servers")}</h4>` + dv.servers.map((s) => `<div class="kv"><b>${esc(s.device)}</b> ${s.ip} · ${t(s.consumer ? "srv.consumer" : "srv.router")} · ${t("srv.clients", { n: s.clients })}</div>`).join("");
  h += `<h4 style="margin-top:8px" data-tip="tip.dhcp.clients">${t("dhcp.clients")}</h4>` + dv.clients.map((c) => `<div class="kv ${c.source === "apipa" ? "amb" : ""}"><b>${esc(c.host)}</b> ${c.ip || "–"} · ${esc(srcText(c))}</div>`).join("");
  if (tl) h += `<h4 style="margin-top:8px" data-tip="tip.dhcp.timeline">${t("dhcp.timeline")}</h4>` + tl.map((r) => `<div class="kv tl"><b>${t("tl.attempt", { t: r.t, host: r.host, n: r.attempt })}</b> ${r.result === "apipa" ? t("tl.apipa", { ip: r.ip }) : t("tl.lease", { ip: r.ip, server: r.chosen })}${r.offers.length ? " · " + t("tl.offers", { offers: r.offers.map((o) => `${o.server_name} ${o.delay_ms} ms`).join(", ") }) : ""}</div>`).join("");
  b.innerHTML = h;
}
const esc = (x) => String(x ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
async function powerCycle() { try { const r = await api("POST", "/sandbox/power_cycle", {}); topo = r.topology; if (r.report) rep = r.report; dv = r.dhcp; log(t("log.power", { n: r.timeline.length })); renderDhcp(r.timeline); issues(); inspect(); draw(); } catch (e) { toast(e.message); } }
async function probe() { if (!sel || !dev(sel) || dev(sel).kind !== "host") { toast(t("toast.pick_pc")); return; } try { const r = await api("POST", "/sandbox/dhcp/probe", { host: sel }); log(r.offers.length ? t("probe.title", { host: sel, offers: r.offers.map((o) => `${o.server_name} ${o.server_ip} → ${o.your_ip} (gw ${o.gateway}, ${o.delay_ms} ms)`).join("; ") }) : t("probe.none", { host: sel })); } catch (e) { toast(e.message); } }

// ---------------------------------------------------------------- drawing
function draw() {
  const p = $("plan"); p.innerHTML = ""; const b = p.getBoundingClientRect();
  baseScale = Math.max(2, Math.min((b.width - 40) / W, (b.height - 70) / H)); scale = baseScale * view.z; ox = 20 + view.px; oy = 20 + view.py; $("scale").textContent = t("scale", { w: W, h: H });
  const g = svgEl("g", {}, p);
  const bg = svgEl("rect", { id: "floor", x: X(0), y: Y(0), width: W * scale, height: H * scale, fill: "#101b26", stroke: "#3b5068", "stroke-width": 2 }, g);
  bg.addEventListener("pointerdown", (e) => { if (mode === "zone") { const m = toM(e); zdraft = { x0: Math.max(0, Math.min(W, m.x)), y0: Math.max(0, Math.min(H, m.y)), x1: m.x, y1: m.y }; $("plan").setPointerCapture(e.pointerId); return; } pan = { sx: e.clientX, sy: e.clientY, px: view.px, py: view.py, moved: false, ev: e }; $("plan").setPointerCapture(e.pointerId); });
  for (let m = 5; m < W; m += 5) svgEl("line", { x1: X(m), y1: Y(0), x2: X(m), y2: Y(H), stroke: "#1b2a39", "pointer-events": "none" }, g);
  for (let m = 5; m < H; m += 5) svgEl("line", { x1: X(0), y1: Y(m), x2: X(W), y2: Y(m), stroke: "#1b2a39", "pointer-events": "none" }, g);
  drawZones(g);
  (rep.floorplan.walls || []).forEach((w) => svgEl("line", { x1: X(w.x1), y1: Y(w.y1), x2: X(w.x2), y2: Y(w.y2), stroke: "#8a9bb0", "stroke-width": 5, "stroke-linecap": "round", "pointer-events": "none" }, g));
  rep.devices.filter((d) => d.kind === "ap").forEach((a) => svgEl("circle", { cx: X(a.x), cy: Y(a.y), r: Math.min(a.coverage_m, 150) * scale, fill: "#35a7ff10", stroke: "#35a7ff55", "stroke-dasharray": "5 5", "pointer-events": "none" }, g));
  rep.wifi.forEach((w) => { if (w.ap) { const a = pos(w.ap), c = pos(w.client); svgEl("line", { x1: X(a.x), y1: Y(a.y), x2: X(c.x), y2: Y(c.y), stroke: "#35a7ff", "stroke-dasharray": "2 4", "pointer-events": "none" }, g); const t = svgEl("text", { x: (X(a.x) + X(c.x)) / 2, y: (Y(a.y) + Y(c.y)) / 2 - 5, class: "tip", "text-anchor": "middle", "pointer-events": "none" }, g); t.textContent = `${w.rssi} dBm`; } });
  rep.cables.forEach((c) => { const col = c.power_off ? "#8a93a0" : c.ok ? CT[c.type].c : "#ff5d6c", pts = c.points.map((q) => `${X(q.x)},${Y(q.y)}`).join(" ");
    const isSel = selCable && selCable.a === c.a && selCable.a_if === c.a_if;
    svgEl("polyline", { points: pts, fill: "none", stroke: col, "stroke-width": (c.medium === "fiber" ? 3.4 : 2.4) + (isSel ? 2 : 0), "stroke-dasharray": c.power_off ? "3 5" : c.ok ? "" : "8 6", "stroke-linejoin": "round", "pointer-events": "none" }, g);
    const hit = svgEl("polyline", { class: "cab", points: pts, fill: "none", stroke: "transparent", "stroke-width": 12, style: "cursor:pointer" }, g); hit.addEventListener("pointerdown", (e) => { e.stopPropagation(); if (mode === "select") { selCable = c; sel = null; window.openRight && window.openRight(); inspect(); draw(); } });
    c.route.forEach((w) => svgEl("circle", { cx: X(w.x), cy: Y(w.y), r: 3.5, fill: col, "pointer-events": "none" }, g));
    const mid = midpoint(c.points), t = svgEl("text", { x: X(mid.x), y: Y(mid.y) - 5, "text-anchor": "middle", class: "tip", "pointer-events": "none", style: c.ok ? "" : "fill:#ff8d99!important" }, g); t.textContent = `${c.length_m} m`; });
  if (draft) { const a = pos(draft.a), pts = [{ x: a.x, y: a.y }, ...draft.wp]; if (draft.cur) pts.push(draft.cur); const len = plen(pts), over = len > CT[cableType].max, col = over ? "#ff5d6c" : CT[cableType].c;
    svgEl("polyline", { points: pts.map((q) => `${X(q.x)},${Y(q.y)}`).join(" "), fill: "none", stroke: col, "stroke-width": 2.5, "stroke-dasharray": "6 4", "pointer-events": "none" }, g);
    draft.wp.forEach((w) => svgEl("circle", { cx: X(w.x), cy: Y(w.y), r: 4, fill: col, "pointer-events": "none" }, g));
    if (draft.cur) { const t = svgEl("text", { x: X(draft.cur.x) + 12, y: Y(draft.cur.y) - 10, class: "tip", "pointer-events": "none", style: `fill:${col}!important;font-size:12px` }, g); t.textContent = `${len.toFixed(1)} m${over ? " (over limit)" : ""}`; } }
  rep.devices.forEach((d) => { const n = svgEl("g", { class: "node" + (sel === d.name ? " sel" : "") + (d.power && d.power.state === "off" ? " off" : ""), transform: `translate(${X(d.x)},${Y(d.y)})`, style: mode === "select" ? "cursor:grab" : "cursor:pointer" }, g);
    svgEl("rect", { class: "box", x: -17, y: -17, width: 34, height: 34, rx: 8 }, n);
    if (d.level) svgEl("circle", { cx: 15, cy: -15, r: 5, fill: lvlColor(d.level), stroke: "#0b1a26", "stroke-width": 1.5, "pointer-events": "none" }, n).appendChild(Object.assign(svgEl("title", {}), { textContent: d.level }));
    const i = svgEl("g", { transform: "translate(-12,-12)", fill: "none", stroke: "#7fc4ff", "stroke-width": 1.6, "stroke-linecap": "round", "stroke-linejoin": "round", "pointer-events": "none" }, n); i.innerHTML = (d.kind === "custom" && d.custom ? ICON["ci-" + d.custom.icon] : ICON[d.kind]) || ICON.host;
    if (d.power) { const on = d.power.state === "on", bb = svgEl("g", { class: "pbadge", "data-tip": "tip.poe.badge" }, n); svgEl("circle", { cx: -15, cy: -15, r: 6.5, fill: on ? "#1f9d63" : "#d9435a", stroke: "#0b1a26", "stroke-width": 1.5 }, bb); svgEl("path", { d: "M-14.5 -19.5l-3 5h2.6l-1 4.5 3.2-5.2h-2.6z", fill: "#fff", "pointer-events": "none" }, bb); }
    const nm = svgEl("text", { y: 31, "pointer-events": "none" }, n); nm.textContent = d.name;
    if (d.poe) { const u = svgEl("text", { y: 43, class: "tip", "data-tip": "tip.poe.used", "pointer-events": "none", style: d.poe.ports.some((q) => q.state === "off") ? "fill:#f5b84b!important" : "fill:#7fe3b0!important" }, n); u.textContent = `${d.poe.allocated_w} / ${d.poe.budget_w} ${t("unit.w")}`; }
    const cl = dv && dv.clients.find((c) => c.host === d.name); if (cl) { const u = svgEl("text", { y: 43, class: "tip", "pointer-events": "none", style: cl.source === "apipa" ? "fill:#f5b84b!important" : "" }, n); u.textContent = cl.ip || "–"; }
    n.addEventListener("pointerdown", (e) => onNodeDown(e, d)); });
  if (showPorts && baseScale * view.z >= 5) rep.cables.forEach((c) => {   // port names at both cable ends; hidden when zoomed far out
    [[c.points[0], c.points[1], c.a_if], [c.points[c.points.length - 1], c.points[c.points.length - 2], c.b_if]].forEach(([p, q, ifn]) => {
      if (!p || !q || !ifn) return;
      const dx = X(q.x) - X(p.x), dy = Y(q.y) - Y(p.y), L = Math.hypot(dx, dy) || 1;
      const down = dy / L > 0.35, dist = down ? 50 : 28;   // cables leaving downward start below the node: go past its name and IP
      let lx = X(p.x) + (dx / L) * dist + (down ? (dx >= 0 ? 14 : -14) : 0), ly = Y(p.y) + (dy / L) * dist;
      const t = svgEl("text", { x: lx, y: ly + 3, class: "plab", "text-anchor": "middle", "pointer-events": "none" }, g);
      t.textContent = shortIf(ifn);
    });
  });
  drawZoneHandles(g);
}
function midpoint(pts) { const half = plen(pts) / 2; let acc = 0; for (let i = 1; i < pts.length; i++) { const s = Math.hypot(pts[i].x - pts[i - 1].x, pts[i].y - pts[i - 1].y); if (acc + s >= half) { const f = (half - acc) / (s || 1); return { x: pts[i - 1].x + f * (pts[i].x - pts[i - 1].x), y: pts[i - 1].y + f * (pts[i].y - pts[i - 1].y) }; } acc += s; } return pts[0]; }

// ------------------------------------------------------------ interaction
function onNodeDown(e, d) {
  e.stopPropagation(); closeMenu();
  if (mode === "select") { drag = { name: d.name, sx: e.clientX, sy: e.clientY, moved: false }; $("plan").setPointerCapture(e.pointerId); }
  else onDeviceClick(d.name, e);
}
function tapFloor(e) { if (draft && mode === "cable") { const m = toM(e); draft.wp.push({ x: Math.max(0, Math.min(W, m.x)), y: Math.max(0, Math.min(H, m.y)) }); draw(); hint(); } else { sel = selCable = selZone = null; inspect(); draw(); } }
const ZCOL = "#35a7ff";
function drawZones(g) {
  const zs = (rep.floorplan.zones || []).slice();
  if (zdraft) { const x = Math.min(zdraft.x0, zdraft.x1), y = Math.min(zdraft.y0, zdraft.y1); zs.push({ id: "_new", name: "", x, y, w: Math.abs(zdraft.x1 - zdraft.x0), h: Math.abs(zdraft.y1 - zdraft.y0), color: "" }); }
  zs.forEach((z) => {
    const c = z.color || ZCOL, x = X(z.x), y = Y(z.y), w = z.w * scale, h = z.h * scale, sl = z.id === selZone;
    const zg = svgEl("g", { class: "zone" + (sl ? " sel" : ""), "data-zid": z.id }, g);
    svgEl("rect", { x, y, width: w, height: h, fill: c, "fill-opacity": 0.13, "pointer-events": "none" }, zg);
    let label = z.name || "", tw = 0, txt = null;
    if (label && w > 40) {
      txt = svgEl("text", { x: x + 14, y: y + 4, fill: z.color || "#9fd3ff", "font-size": 12, "font-weight": 600, "pointer-events": "all", style: "cursor:pointer;user-select:none" }, zg);
      txt.textContent = label; tw = txt.getBBox().width;
      while (tw > w - 34 && label.length > 1) { label = label.slice(0, -1); txt.textContent = label + "…"; tw = txt.getBBox().width; }
    }
    const gapA = x + 8, gapB = x + 14 + tw + 6;
    const d = txt ? `M${gapB} ${y}H${x + w}V${y + h}H${x}V${y}H${gapA}` : `M${x} ${y}H${x + w}V${y + h}H${x}Z`;
    const edge = svgEl("path", { d, fill: "none", stroke: c, "stroke-opacity": z.id === "_new" ? 0.9 : sl ? 1 : 0.7, "stroke-width": sl ? 2.5 : 1.5, "stroke-dasharray": z.id === "_new" ? "6 4" : "", "pointer-events": "none" }, zg);
    if (z.id !== "_new") {
      const hit = svgEl("path", { d: `M${x} ${y}H${x + w}V${y + h}H${x}Z`, fill: "none", stroke: "transparent", "stroke-width": 10, "pointer-events": "stroke", style: "cursor:pointer" }, zg);
      const pick = (e) => { if (mode !== "select" && mode !== "zone") return; e.stopPropagation(); selZone = z.id; sel = selCable = null; closeMenu(); window.openRight && window.openRight(); zres = { id: z.id, h: "move", sx: e.clientX, sy: e.clientY, o: { x: z.x, y: z.y, w: z.w, h: z.h }, moved: false }; $("plan").setPointerCapture(e.pointerId); inspect(); draw(); };
      hit.addEventListener("pointerdown", pick); if (txt) txt.addEventListener("pointerdown", pick);
      hit.setAttribute("data-tip", "tip.zone.border"); if (txt) txt.setAttribute("data-tip", "tip.zone.border");
    }
  });
}
function drawZoneHandles(g) {
  const z = (rep.floorplan.zones || []).find((q) => q.id === selZone); if (!z) return;
  const x = X(z.x), y = Y(z.y), w = z.w * scale, h = z.h * scale;
  [["nw", x, y], ["n", x + w / 2, y], ["ne", x + w, y], ["e", x + w, y + h / 2], ["se", x + w, y + h], ["s", x + w / 2, y + h], ["sw", x, y + h], ["w", x, y + h / 2]].forEach(([k, hx, hy]) => {
    const r = svgEl("rect", { x: hx - 5, y: hy - 5, width: 10, height: 10, fill: "#0d1620", stroke: z.color || ZCOL, "stroke-width": 2, style: `cursor:${k}-resize`, "data-tip": "tip.zone.handle" }, g);
    r.addEventListener("pointerdown", (e) => { e.stopPropagation(); zres = { id: z.id, h: k, sx: e.clientX, sy: e.clientY, o: { x: z.x, y: z.y, w: z.w, h: z.h }, moved: false }; $("plan").setPointerCapture(e.pointerId); });
  });
}
function zoneDrag(e) {
  const z = (rep.floorplan.zones || []).find((q) => q.id === zres.id); if (!z) { zres = null; return; }
  const dx = (e.clientX - zres.sx) / scale, dy = (e.clientY - zres.sy) / scale, o = zres.o, k = zres.h;
  if (!zres.moved && Math.hypot(e.clientX - zres.sx, e.clientY - zres.sy) < 4) return; zres.moved = true;
  let x0 = o.x, y0 = o.y, x1 = o.x + o.w, y1 = o.y + o.h;
  if (k === "move") { const mx = Math.max(-o.x, Math.min(W - o.x - o.w, dx)), my = Math.max(-o.y, Math.min(H - o.y - o.h, dy)); x0 += mx; x1 += mx; y0 += my; y1 += my; }
  else { if (k.includes("w")) x0 = Math.min(x1 - 1, Math.max(0, o.x + dx)); if (k.includes("e")) x1 = Math.max(x0 + 1, Math.min(W, o.x + o.w + dx)); if (k.includes("n")) y0 = Math.min(y1 - 1, Math.max(0, o.y + dy)); if (k.includes("s")) y1 = Math.max(y0 + 1, Math.min(H, o.y + o.h + dy)); }
  z.x = +x0.toFixed(1); z.y = +y0.toFixed(1); z.w = +(x1 - x0).toFixed(1); z.h = +(y1 - y0).toFixed(1); draw(); inspect();
}
function zoomAt(f, cx, cy) { const r = $("plan").getBoundingClientRect(), mx = (cx - r.left - ox) / scale, my = (cy - r.top - oy) / scale; view.z = Math.max(0.5, Math.min(10, view.z * f)); const ns = baseScale * view.z; view.px = cx - r.left - 20 - mx * ns; view.py = cy - r.top - 20 - my * ns; draw(); }
function fitView() { view = { z: 1, px: 0, py: 0 }; draw(); }
function onMove(e) {
  if (ptrs.has(e.pointerId)) ptrs.set(e.pointerId, { x: e.clientX, y: e.clientY });
  if (ptrs.size === 2) { const [a, b] = [...ptrs.values()], d = Math.hypot(a.x - b.x, a.y - b.y); if (pinch) zoomAt(d / pinch, (a.x + b.x) / 2, (a.y + b.y) / 2); pinch = d; pan = null; drag = null; return; }
  if (zdraft) { const m = toM(e); zdraft.x1 = Math.max(0, Math.min(W, m.x)); zdraft.y1 = Math.max(0, Math.min(H, m.y)); draw(); return; }
  if (zres) { zoneDrag(e); return; }
  if (pan) { if (!pan.moved && Math.hypot(e.clientX - pan.sx, e.clientY - pan.sy) < 6) return; pan.moved = true; view.px = pan.px + e.clientX - pan.sx; view.py = pan.py + e.clientY - pan.sy; draw(); return; }
  if (drag) { if (!drag.moved && Math.hypot(e.clientX - drag.sx, e.clientY - drag.sy) < 4) return; drag.moved = true; const m = toM(e), p = pos(drag.name); p.x = Math.max(0, Math.min(W, m.x)); p.y = Math.max(0, Math.min(H, m.y));
    rep.cables.forEach((c) => { c.points[0] = { x: pos(c.a).x, y: pos(c.a).y }; c.points[c.points.length - 1] = { x: pos(c.b).x, y: pos(c.b).y }; c.length_m = +plen(c.points).toFixed(1); }); draw(); }
  else if (draft) { draft.cur = toM(e); draw(); }
}
async function onUp(e) {
  ptrs.delete(e.pointerId); if (ptrs.size < 2) pinch = null;
  if (zdraft) { const q = zdraft; zdraft = null; const x = Math.min(q.x0, q.x1), y = Math.min(q.y0, q.y1), w = Math.abs(q.x1 - q.x0), h = Math.abs(q.y1 - q.y0);
    if (w < 1 || h < 1) { draw(); return; }
    const before = new Set((rep.floorplan.zones || []).map((z) => z.id)); if (await act("/sandbox/zone", { x, y, w, h })) { const nz = (rep.floorplan.zones || []).find((z) => !before.has(z.id)); if (nz) { selZone = nz.id; sel = selCable = null; window.openRight && window.openRight(); inspect(); draw(); } } else draw(); return; }
  if (zres) { const r = zres; zres = null; const z = (rep.floorplan.zones || []).find((q) => q.id === r.id); if (r.moved && z) await act("/sandbox/zone/update", { id: z.id, x: z.x, y: z.y, w: z.w, h: z.h }); else { inspect(); draw(); } return; }
  if (pan) { const p = pan; pan = null; if (!p.moved) tapFloor(e); return; }
  if (!drag) return; const d = drag; drag = null;
  if (d.moved) { const p = pos(d.name); await act("/sandbox/move", { name: d.name, x: p.x, y: p.y }); }
  else { sel = d.name; selCable = null; window.openRight && window.openRight(); $("cdev").textContent = "· " + d.name; $("cin").disabled = false; try { $("prompt").textContent = (await api("GET", `/cli/${d.name}/prompt`)).prompt; } catch (_) {} inspect(); draw(); }
}
async function onDeviceClick(n, e) {
  if (mode === "ping") { if (!pingSrc) { pingSrc = n; hint(); return; } const ip = firstIp(n); if (!ip) { log(t("log.noip", { dev: n })); } else { const r = await api("POST", "/ping", { src: pingSrc, dst: ip, count: 4 }); log(r.error ? t("log.pingerr", { src: pingSrc, dst: n, ip, err: r.error }) : t("log.ping", { src: pingSrc, dst: n, ip, ok: r.received, sent: r.sent })); } pingSrc = null; hint(); }
  else if (mode === "dhcp") { try { dhcpResult(n, await api("POST", "/dhcp", { host: n })); } catch (x) { toast(x.message); } }
  else if (mode === "cable") {
    if (draft && n === draft.a) { toast(t("toast.other_device")); return; }
    const ports = await api("GET", `/sandbox/ports/${n}`), rect = $("stage").getBoundingClientRect();
    showMenu(n, ports, e.clientX - rect.left, e.clientY - rect.top, (port) => {
      if (!draft) { draft = { a: n, a_if: port, wp: [], cur: null }; hint(); draw(); }
      else { const d = draft; draft = null; act("/sandbox/cable", { a: d.a, a_if: d.a_if, b: n, b_if: port, type: cableType, route: d.wp }).then(() => { hint(); draw(); }); }
    });
  }
}
function showMenu(n, ports, x, y, pick) {
  const med = CT[cableType].m, m = $("menu"); menuOpen = true; const usable = ports.filter((p) => p.medium === med);
  m.innerHTML = `<h5>${t("menu.title", { dev: n, cable: cname(cableType), medium: t("menu." + med) })}</h5>` + (usable.length ? "" : `<div class="pr dis">${t("menu.noports", { dev: n, medium: t("medium." + med) })}</div>`) +
    ports.map((p, i) => { const ok = !p.occupied && p.medium === med; const why = p.occupied ? t("port.inuse", { peer: p.peer }) : p.medium !== med ? t("port.wrong", { medium: t("medium." + p.medium) }) : t("port.free"); return `<div class="pr ${ok ? "" : "dis"}" data-i="${i}"><span>${p.name.replace("GigabitEthernet", "Gi").replace("FastEthernet", "Fa")}</span><span class="med ${p.medium}">${t("medium." + p.medium)}</span><span class="st">${why}</span></div>`; }).join("");
  m.hidden = false; const st = $("stage").getBoundingClientRect(); m.style.left = Math.min(x + 14, st.width - 260) + "px"; m.style.top = Math.max(6, Math.min(y - 20, st.height - m.offsetHeight - 10)) + "px";
  m.querySelectorAll(".pr:not(.dis)").forEach((el) => el.onclick = (ev) => { ev.stopPropagation(); closeMenu(); pick(ports[+el.dataset.i].name); });
}
function closeMenu() { $("menu").hidden = true; menuOpen = false; }
function cancelDraft() { if (draft) { draft = null; hint(); if (rep) draw(); } }
document.addEventListener("pointerdown", (e) => { if (menuOpen && !e.target.closest("#menu") && !e.target.closest(".node")) closeMenu(); });

function startPaletteDrag(e, kind, custom) {
  e.preventDefault(); if (!rep) { toast(t("toast.load_first")); return; }
  const gh = document.createElement("div"); gh.id = "ghost"; gh.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="#7fc4ff" stroke-width="1.6">${custom ? ICON["ci-" + custom.icon] : ICON[kind]}</svg>`; document.body.appendChild(gh);
  const mv = (ev) => { gh.style.left = ev.clientX - 17 + "px"; gh.style.top = ev.clientY - 17 + "px"; }; mv(e);
  const up = (ev) => { document.removeEventListener("pointermove", mv); document.removeEventListener("pointerup", up); gh.remove(); const r = $("plan").getBoundingClientRect();
    if (ev.clientX > r.left + ox && ev.clientX < r.right && ev.clientY > r.top + oy && ev.clientY < r.bottom) { const m = toM(ev); act("/sandbox/device", { kind, ...(custom ? { custom } : {}), x: Math.max(0, Math.min(W, m.x)), y: Math.max(0, Math.min(H, m.y)) }); } };
  document.addEventListener("pointermove", mv); document.addEventListener("pointerup", up);
}

// --------------------------------------------------------------- panels
function firstIp(n) { const d = dev(n); const ifs = Array.isArray(d.interfaces) ? d.interfaces : Object.values(d.interfaces || {}); const i = ifs.find((x) => x.ip); return i && i.ip; }
function dhcpResult(n, r) {
  const ip = r.ip;
  if (r.lease) log(t("dhcp.got", { dev: n, ip: `${r.lease.ip}/${r.lease.prefix}`, server: r.lease.server, sip: r.lease.server_ip }));
  else log(t("dhcp.apipa", { dev: n, ip }));
  api("GET", "/sandbox/state").then((r) => { apply(r); }).catch(() => {}); refreshDhcp();
}
function issues() {
  const b = $("issues"); b.innerHTML = ""; const add = (c, t, tip) => { const d = document.createElement("div"); d.className = "iss " + c; d.textContent = t; if (tip) d.dataset.tip = tip; b.appendChild(d); };
  rep.cables.filter((c) => !c.ok).forEach((c) => add("bad", t("issue.toolong", { a: c.a, b: c.b, type: cname(c.type), len: c.length_m, max: c.max_m })));
  rep.devices.filter((d) => d.power && d.power.state === "off").forEach((d) => add("bad", t("issue.poe", { dev: d.name, why: t("poe.why." + d.power.reason) })));
  rep.wifi.forEach((w) => w.ok ? (w.rssi < -70 && add("warn", t("issue.wifi_weak", { client: w.client, rssi: w.rssi, ap: w.ap }))) : add("bad", t("issue.wifi_none", { client: w.client })));
  rep.problems.forEach((p) => {
    const coded = p.code && ("issue." + p.code) in DICT;
    add("bad", (p.cable ? p.cable + ": " : "") + (coded ? t("issue." + p.code, { device: p.device || "", peer: p.peer || "", iface: shortIf(p.iface || ""), ip: p.ip || "", subnet: p.subnet || "", gw: p.gw || "", expected: p.expected || "" }) : (p.error || JSON.stringify(p))), coded ? "tip.issue." + p.code : null);
  });
  const n = b.querySelectorAll(".iss.bad,.iss.warn").length; if (!n) add("ok", t("issue.none"));
  const h = document.querySelector("#c-iss > h4"); if (h) { let c = h.querySelector(".cnt"); if (!c) { c = document.createElement("span"); c.className = "cnt"; h.insertBefore(c, h.querySelector(".qm")); } c.textContent = n ? ` (${n})` : ""; c.className = "cnt" + (n ? " bad" : ""); }
}
function poeBlock(r) {
  if (!r) return ""; let h = "";
  if (r.power) { const p = r.power, on = p.state === "on";
    h += `<div data-tip="tip.poe.mode"><b>${t("insp.power")}</b>${on ? t("poe.on", { src: esc(p.source || "") }) : `<span style="color:#ff8d99">${t("poe.off", { why: t("poe.why." + p.reason) })}</span>`}</div>` + (on ? `<div><b></b>${t("poe.draw", { draw: p.draw_w, cls: p.class_w })}</div>` : "") + `<button class="btn" id="pmode" data-to="adapter" data-tip="tip.poe.mode">${t("poe.use_adapter")}</button>`; }
  else if (["ipcam", "ipphone", "ap"].includes(r.kind)) h += `<div data-tip="tip.poe.mode"><b>${t("insp.power")}</b>${t("poe.on.adapter")}</div><button class="btn" id="pmode" data-to="poe" data-tip="tip.poe.mode">${t("poe.use_poe")}</button>`;
  if (r.poe) { const q = r.poe, pc = Math.min(100, q.budget_w ? (100 * q.allocated_w) / q.budget_w : 100);
    h += `<div data-tip="tip.poe.bar"><b>${t("insp.poe")}</b>${t("poe.budget", { used: q.allocated_w, total: q.budget_w, free: q.free_w, draw: q.draw_w })}<div class="pbar"><i class="${q.free_w < 15 ? "hi" : ""}" style="width:${pc}%"></i></div></div>` +
      q.ports.map((x) => `<div><b>${x.port.replace("FastEthernet", "Fa").replace("GigabitEthernet", "Gi")}</b>${esc(x.device)} ${x.class_w} ${t("unit.w")}, ${x.state === "on" ? t("poe.port.on") : `<span style="color:#ff8d99">${t("poe.port.off")}</span>`}</div>`).join("") +
      `<div style="margin-top:6px"><input id="pbw" value="${q.budget_w}" data-tip="tip.poe.budget_in"> <button class="btn" id="pbset" data-tip="tip.poe.budget_in">${t("poe.set")}</button></div>`; }
  return h;
}
function inspect() {
  const b = $("insp");
  if (selCable) { const c = rep.cables.find((x) => x.a === selCable.a && x.a_if === selCable.a_if); if (!c) { selCable = null; return inspect(); }
    b.className = ""; b.innerHTML = `<div><b>${t("insp.cable")}</b>${cname(c.type)}</div><div><b>${t("insp.ends")}</b>${c.a} ${c.a_if} ↔ ${c.b} ${c.b_if}</div><div><b>${t("insp.length")}</b>${t("insp.length.v", { len: c.length_m, max: c.max_m })}</div><div><b>${t("insp.bends")}</b>${c.route.length}</div><div><b>${t("insp.link")}</b>${c.ok ? t("insp.up") : t("insp.down")}</div><button class="btn danger" id="delc">${t("insp.rmcable")}</button>`;
    $("delc").onclick = () => { selCable = null; act("/sandbox/cable/delete", { device: c.a, interface: c.a_if }); }; return; }
  if (selZone && (sel || selCable)) selZone = null;
  const zn = selZone && (rep.floorplan.zones || []).find((q) => q.id === selZone); if (selZone && !zn) selZone = null;
  if (zn) { b.className = ""; b.innerHTML = `<div class="kv"><b>${t("insp.zone")}</b></div><div class="kv"><b>${t("insp.name")}</b><input id="zn" value="${esc(zn.name)}" maxlength="40" data-tip="tip.zone.name"> <input id="zc" type="color" value="${zn.color || ZCOL}" data-tip="tip.zone.color" style="width:34px;padding:0"> <button class="btn" id="zcr" data-tip="tip.zone.colorreset">${t("zone.reset")}</button></div>` +
      `<div class="kv" data-tip="tip.zone.rect"><b>${t("zone.rect")}</b>` + ["x", "y", "w", "h"].map((k) => `${k.toUpperCase()} <input class="zr" data-zk="${k}" value="${zn[k]}" size="3" style="width:38px">`).join(" ") + ` <button class="btn" id="zrb" data-tip="tip.zone.apply">${t("zone.apply")}</button></div><button class="btn danger" id="zdel" data-tip="tip.zone.delete">${t("zone.delete")}</button>`;
    const zname = () => act("/sandbox/zone/update", { id: zn.id, name: $("zn").value });
    $("zn").onkeydown = (e) => { if (e.key === "Enter") zname(); }; $("zn").onchange = zname;
    $("zc").onchange = () => act("/sandbox/zone/update", { id: zn.id, color: $("zc").value }); $("zcr").onclick = () => act("/sandbox/zone/update", { id: zn.id, color: "#35a7ff" });
    const zrect = () => { const v = {}; document.querySelectorAll(".zr").forEach((i) => v[i.dataset.zk] = i.value.replace(",", ".")); act("/sandbox/zone/update", { id: zn.id, ...v }); };
    $("zrb").onclick = zrect; document.querySelectorAll(".zr").forEach((i) => i.onkeydown = (e) => { if (e.key === "Enter") zrect(); });
    $("zdel").onclick = () => { selZone = null; act("/sandbox/zone/delete", { id: zn.id }); }; return; }
  if (!sel || !dev(sel)) { b.className = "muted"; b.textContent = t("panel.none"); return; } b.className = "";
  const d = dev(sel), p = pos(sel), r = rep.devices.find((x) => x.name === d.name) || {}, ifs = Array.isArray(d.interfaces) ? d.interfaces : Object.values(d.interfaces || {});
  const peers = {}; rep.cables.forEach((c) => { if (c.a === sel) peers[c.a_if] = c; if (c.b === sel) peers[c.b_if] = c; });
  const peerOf = (ifn) => { const c = peers[ifn]; return c ? (c.a === sel ? c.b : c.a) : ""; };
  let props = `<div class="kv"><b>${t("insp.name")}</b><input id="rn" value="${esc(d.name)}" maxlength="24" data-tip="tip.rename"> <button class="btn" id="rnb" data-tip="tip.rename">${t("rename.btn")}</button></div><div class="kv"><b>${t("insp.type")}</b>${customLabel(r) || LABEL[r.kind || d.kind] || d.kind}</div><div class="kv"><b>${t("insp.pos")}</b>${p.x}, ${p.y}</div>` +
    (r.level ? `<div class="kv" data-tip="tip.insp.level"><b>${t("insp.level")}</b>${esc(r.level)}</div>` : "") + (r.os ? `<div class="kv" data-tip="tip.insp.os"><b>${t("insp.os")}</b>${esc(r.os)}</div>` : "");
  let net = "";
  if (r.kind === "homerouter") net += `<div class="kv"><b>LAN</b>${esc(r.dhcp.ip)}/${r.dhcp.prefix}</div>`;
  else if (d.kind === "router") net += ifs.map((i) => { const peer = peerOf(i.name); return `<div class="kv"><b>${shortIf(i.name)}</b>${peer ? `→ ${esc(peer)} ` : `<span class="muted">${t("insp.nocable")}</span> `}${i.ip ? `${i.ip}/${i.prefix}` : `<span style="color:#f5b84b">${t("insp.noip")}</span>`}${peers[i.name] && !peers[i.name].ok ? ` <span style="color:#ff8d99">${t("insp.linkdown")}</span>` : ""}</div>`; }).join("");
  else net += ifs.filter((i) => i.ip).map((i) => `<div class="kv"><b>${shortIf(i.name)}</b>${peerOf(i.name) ? `→ ${esc(peerOf(i.name))} ` : ""}${i.ip}/${i.prefix}</div>`).join("");
  if (r.kind === "host") net += `<div class="kv" data-tip="tip.addr.source"><b>${t("addr.source")}</b>${t("addr.src." + (r.addr_source || "static"))}</div><button class="btn" id="renew" data-tip="tip.renew">${t("btn.renew")}</button>`;
  if (["host", "router", "homerouter"].includes(d.kind)) net += `<div style="margin-top:8px"><select id="ipi">${r.kind === "homerouter" ? `<option value="LAN1">LAN</option>` : ifs.map((i) => `<option value="${i.name}">${i.name}${peerOf(i.name) ? " → " + esc(peerOf(i.name)) : " · " + t("insp.nocable")}</option>`).join("")}</select> <input id="ipa" placeholder="10.0.0.5"> /<input id="ipp" value="24" style="width:34px"> <button class="btn" id="ipset">${t("insp.setip")}</button></div>`;
  if (r.kind === "internet") net += `<div class="kv"><b>${t("inet.port")}</b>${esc(r.ip)}</div><div class="kv" data-tip="tip.inet.answers"><b>${t("inet.answers")}</b></div>` + Object.entries(r.answers || {}).map(([a, n]) => `<div class="kv small">${esc(a)} <span class="muted">${esc(n)}</span></div>`).join("");
  let dh = "";
  if (r.kind === "homerouter") { const q = r.dhcp;
    dh = `<label class="kv" data-tip="tip.dhcp.enable"><input type="checkbox" id="dh-en" ${q.enabled ? "checked" : ""}> ${t("dhcp.enable")}</label><div class="kv" data-tip="tip.dhcp.range"><b>${t("dhcp.range")}</b><input id="dh-a" value="${esc(q.start)}" size="15"> – <input id="dh-b" value="${esc(q.end)}" size="15"></div><button class="btn" id="dh-set">${t("dhcp.apply")}</button><div class="muted small">${t("dhcp.after_ip")}</div>`; }
  if (r.kind === "router") { const rows = r.dhcp_ifaces || [];
    dh = rows.length ? `<div class="kv small" data-tip="tip.dhcp.status">` + rows.map((x) => `<div>${shortIf(x.iface)}${peerOf(x.iface) ? " → " + esc(peerOf(x.iface)) : ""} ${x.ip}/${x.prefix}: ${x.enabled ? `<span style="color:#7fe3b0">${t("dhcp.st.on")}${x.start ? ", " + x.start + " – " + x.end : ", " + t("dhcp.st.all")}</span>` : `<span style="color:#f5b84b">${t("dhcp.st.off")}</span>`}</div>`).join("") + `</div><div class="kv" data-tip="tip.dhcp.iface"><b>${t("dhcp.iface")}</b><select id="dh-if">${rows.map((x) => `<option value="${x.iface}">${shortIf(x.iface)} ${x.ip}/${x.prefix}${peerOf(x.iface) ? " → " + esc(peerOf(x.iface)) : " · " + t("insp.nocable")}</option>`).join("")}</select></div><label class="kv" data-tip="tip.dhcp.enable"><input type="checkbox" id="dh-en"> ${t("dhcp.enable")}</label><div class="kv" data-tip="tip.dhcp.range"><b>${t("dhcp.range")}</b><input id="dh-a" size="15"> – <input id="dh-b" size="15"></div><div class="muted small">${t("dhcp.range_empty")}</div><button class="btn" id="dh-set">${t("dhcp.apply")}</button><div class="muted small">${t("dhcp.after_ip")}</div>` : `<div class="muted small">${t("dhcp.need_ip")}</div>`; }
  let rt = "", nt = "";
  if (r.kind === "router") {
    const routes = r.routes || [], nat = r.nat || { roles: {}, rules: [], static: [] };
    rt = `<div class="kv small" data-tip="tip.routes.list">` + (routes.length ? routes.map((x, idx) => `<div><b>${esc(x.network)}/${x.prefix}</b> → ${esc(x.via)} <button class="btn mini" data-rtdel="${idx}" data-tip="tip.rtdel">✕</button></div>`).join("") : `<div class="muted">${t("routes.none")}</div>`) + `</div>` +
      `<div class="kv" data-tip="tip.routes.form"><input id="rt-net" placeholder="0.0.0.0" size="11"> /<input id="rt-pfx" value="0" size="2" style="width:30px"> → <input id="rt-gw" placeholder="203.0.113.1" size="12"></div>` +
      `<button class="btn" id="rt-add">${t("routes.add")}</button><div class="muted small">${t("routes.hint")}</div>`;
    const roles = nat.roles || {};
    nt = `<div class="kv small" data-tip="tip.nat.roles">` + ifs.map((i) => `<div><b>${shortIf(i.name)}</b>${peerOf(i.name) ? " → " + esc(peerOf(i.name)) : ""} <select class="nat-role" data-if="${i.name}" data-tip="tip.nat.role"><option value="">${t("nat.off")}</option><option value="inside"${roles[i.name] === "inside" ? " selected" : ""}>inside</option><option value="outside"${roles[i.name] === "outside" ? " selected" : ""}>outside</option></select></div>`).join("") + `</div>` +
      (nat.rules || []).map((x, idx) => `<div class="kv small">list ${esc(x.acl)} → ${shortIf(x.interface)}${x.overload ? " overload" : ""} <button class="btn mini" data-natdel="${idx}" data-tip="tip.natdel">✕</button></div>`).join("") +
      (nat.static || []).map((x) => `<div class="kv small muted">static ${esc(x[0])} → ${esc(x[1])}</div>`).join("") +
      `<div class="kv" data-tip="tip.nat.form">ACL <input id="nt-acl" value="1" size="4" style="width:44px"> → <select id="nt-if">${ifs.filter((i) => i.ip).map((i) => `<option>${i.name}</option>`).join("")}</select> <label data-tip="tip.nat.ov"><input type="checkbox" id="nt-ov" checked> overload</label></div>` +
      `<button class="btn" id="nt-add">${t("nat.add")}</button><div class="muted small">${t("nat.hint")}</div>`;
  }
  let mg = "", vl = "", pt = "";
  if (r.mgmt) {
    const m = r.mgmt, nv = (r.vlans || []).map((x) => x.id);
    mg = `<div class="kv" data-tip="tip.mgmt.vlan"><b>${t("mgmt.vlan")}</b><select id="mg-v">${nv.map((v) => `<option value="${v}"${v === m.vlan ? " selected" : ""}>${v}</option>`).join("")}</select></div>` +
      `<div class="kv" data-tip="tip.mgmt.ip"><b>${t("mgmt.ip")}</b><input id="mg-ip" value="${esc(m.ip || "")}" placeholder="10.0.10.2" size="14" style="width:112px"> /<input id="mg-pf" value="${m.prefix || 24}" style="width:34px"></div>` +
      `<div class="kv" data-tip="tip.mgmt.gw"><b>${t("mgmt.gw")}</b><input id="mg-gw" value="${esc(m.gateway || "")}" placeholder="10.0.10.1" size="14" style="width:112px"></div>` +
      `<button class="btn" id="mg-set" data-tip="tip.mgmt.apply">${t("mgmt.apply")}</button>` +
      `<div class="kv" data-tip="tip.mgmt.ping" style="margin-top:8px"><b>${t("mgmt.ping")}</b><input id="mg-pd" placeholder="10.0.10.1" size="14" style="width:112px"> <button class="btn" id="mg-pb" data-tip="tip.mgmt.ping">${t("mgmt.ping.go")}</button></div><div class="muted small">${t("mgmt.hint")}</div>`;
    vl = `<div class="kv small" data-tip="tip.vlan.list">` + (r.vlans || []).map((x) => `<div><b>${x.id}</b> ${esc(x.name)}${x.id === 1 ? "" : ` <button class="btn mini" data-vldel="${x.id}" data-tip="tip.vldel">✕</button>`}</div>`).join("") + `</div>` +
      `<div class="kv" data-tip="tip.vlan.form"><input id="vl-id" placeholder="10" size="4" style="width:44px"> <input id="vl-nm" placeholder="OT" size="10"></div><button class="btn" id="vl-add" data-tip="tip.vlan.form">${t("vlan.add")}</button>`;
    pt = `<div class="muted small">${t("ports.hint")}</div>` + (r.ports || []).map((x) => `<div class="kv small prow" data-pn="${x.name}"><b>${shortIf(x.name)}</b>${peerOf(x.name) ? "→ " + esc(peerOf(x.name)) : `<span class="muted">${t("insp.nocable")}</span>`} ` +
      `<select class="pt-m" data-tip="tip.port.mode"><option value="access"${x.mode === "access" ? " selected" : ""}>access</option><option value="trunk"${x.mode === "trunk" ? " selected" : ""}>trunk</option><option value="hybrid"${x.mode === "hybrid" ? " selected" : ""}>hybrid</option></select> ` +
      `<input class="pt-v" value="${x.vlan}" size="4" style="width:44px" data-tip="${x.mode === "trunk" ? "tip.port.native" : x.mode === "hybrid" ? "tip.port.pvid" : "tip.port.vlan"}"> ` +
      `<input class="pt-a" value="${x.allowed ? x.allowed.join(",") : ""}" placeholder="${t("port.all")}" size="9" data-tip="tip.port.allowed"${x.mode === "trunk" ? "" : " hidden"}> ` +
      `<span class="pt-h"${x.mode === "hybrid" ? "" : " hidden"}><input class="pt-t" value="${(x.tagged || []).join(",")}" placeholder="tagged" size="8" data-tip="tip.port.tagged"> <input class="pt-u" value="${(x.untagged || []).join(",")}" placeholder="untagged" size="8" data-tip="tip.port.untagged"> </span>` +
      `<button class="btn mini pt-s" data-tip="tip.port.apply">OK</button></div>`).join("");
  }
  const pw = poeBlock(r), st = customBlock(r);
  b.innerHTML = sect("props", "sec.props", "tip.sec.props", props) + sect("net", "sec.net", "tip.sec.net", net) + sect("dhcpcfg", "sec.dhcp", "tip.sec.dhcp", dh) + sect("routes", "sec.routes", "tip.sec.routes", rt, false) + sect("nat", "sec.nat", "tip.sec.nat", nt, false) + sect("mgmt", "sec.mgmt", "tip.sec.mgmt", mg) + sect("vlans", "sec.vlans", "tip.sec.vlans", vl, false) + sect("ports", "sec.ports", "tip.sec.ports", pt) + sect("power", "sec.power", "tip.sec.power", pw) + sect("stack", "sec.stack", "tip.sec.stack", st, false) + `<button class="btn danger" id="deld">${t("insp.rmdev")}</button>`;
  if ($("pmode")) $("pmode").onclick = () => act("/sandbox/power", { device: sel, mode: $("pmode").dataset.to });
  if ($("pbset")) $("pbset").onclick = () => act("/sandbox/poe_budget", { device: sel, budget_w: +$("pbw").value });
  $("deld").onclick = () => { const n = sel; sel = null; act("/sandbox/device/delete", { name: n }); };
  const rename = async () => { const nn = $("rn").value.trim(); if (nn === sel) return; const old = sel; if (await act("/sandbox/rename", { device: old, name: nn })) { sel = nn; inspect(); draw(); } };
  $("rnb").onclick = rename; $("rn").onkeydown = (e) => { if (e.key === "Enter") rename(); };
  if ($("renew")) $("renew").onclick = async () => { try { dhcpResult(sel, await api("POST", "/dhcp", { host: sel })); } catch (x) { toast(x.message); } };
  if ($("ipset")) $("ipset").onclick = async () => { if (await act("/sandbox/ip", { device: sel, interface: $("ipi").value, ip: $("ipa").value, prefix: +$("ipp").value })) { if (["router", "homerouter"].includes(d.kind)) toast(t("dhcp.after_ip")); refreshDhcp(); } };
  if ($("dh-set")) { const fill = () => { const x = (r.dhcp_ifaces || []).find((y) => y.iface === $("dh-if").value); if (x) { $("dh-en").checked = x.enabled; $("dh-a").value = x.start || ""; $("dh-b").value = x.end || ""; } };
    if ($("dh-if")) { $("dh-if").onchange = fill; fill(); }
    $("dh-set").onclick = async () => { const x = $("dh-if") ? (r.dhcp_ifaces || []).find((y) => y.iface === $("dh-if").value) : null, a = $("dh-a").value.trim(), b2 = $("dh-b").value.trim();
      // typing a range on an interface where DHCP is still off means "turn it on with this range"
      const en = $("dh-en").checked || (!!x && !x.enabled && !!(a || b2)), keep = sel;
      if (await act("/sandbox/dhcp_config", { device: keep, interface: $("dh-if") ? $("dh-if").value : "", enabled: en, start: a, end: b2 })) { toast(t(en ? "dhcp.saved" : "dhcp.saved_off")); refreshDhcp(); } }; }
  if ($("mg-set")) $("mg-set").onclick = async () => { if (await act("/sandbox/mgmt", { device: sel, vlan: +$("mg-v").value, ip: $("mg-ip").value.trim(), prefix: +$("mg-pf").value, gateway: $("mg-gw").value.trim() })) toast(t("mgmt.saved")); };
  if ($("mg-pb")) $("mg-pb").onclick = async () => { const dst = $("mg-pd").value.trim(), src = sel; try { const x = await api("POST", "/sandbox/switch_ping", { device: src, dst }); apply(x); const q = x.ping || {}; log(q.ok ? t("mgmt.ping.res", { src, dst, ok: q.received, n: q.sent }) : `${src}: ${q.error || ""}`); toast(q.ok ? t(q.received ? "mgmt.ping.ok" : "mgmt.ping.fail", { dst }) : (q.error || "")); } catch (e) { toast(e.message); } };
  if ($("vl-add")) $("vl-add").onclick = () => act("/sandbox/vlan", { device: sel, id: +$("vl-id").value, name: $("vl-nm").value.trim() });
  b.querySelectorAll("[data-vldel]").forEach((x) => x.onclick = () => act("/sandbox/vlan/delete", { device: sel, id: +x.dataset.vldel }));
  b.querySelectorAll(".prow").forEach((row) => { const m = row.querySelector(".pt-m"), a = row.querySelector(".pt-a"), v = row.querySelector(".pt-v");
    m.onchange = () => { a.hidden = m.value !== "trunk"; row.querySelector(".pt-h").hidden = m.value !== "hybrid"; v.dataset.tip = m.value === "trunk" ? "tip.port.native" : m.value === "hybrid" ? "tip.port.pvid" : "tip.port.vlan"; };
    row.querySelector(".pt-s").onclick = () => act("/sandbox/switchport", { device: sel, interface: row.dataset.pn, mode: m.value, vlan: +v.value, allowed: a.value.trim(), tagged: row.querySelector(".pt-t").value.trim(), untagged: row.querySelector(".pt-u").value.trim() }); });
  if ($("rt-add")) $("rt-add").onclick = () => act("/sandbox/route", { device: sel, network: $("rt-net").value.trim(), prefix: +$("rt-pfx").value, next_hop: $("rt-gw").value.trim() });
  b.querySelectorAll("[data-rtdel]").forEach((x) => x.onclick = () => { const r0 = (r.routes || [])[+x.dataset.rtdel]; if (r0) act("/sandbox/route/delete", { device: sel, network: r0.network, prefix: r0.prefix, next_hop: r0.via }); });
  b.querySelectorAll(".nat-role").forEach((x) => x.onchange = () => act("/sandbox/nat", { device: sel, interface: x.dataset.if, role: x.value }));
  if ($("nt-add")) $("nt-add").onclick = () => act("/sandbox/nat/rule", { device: sel, acl: $("nt-acl").value.trim(), interface: $("nt-if").value, overload: $("nt-ov").checked });
  b.querySelectorAll("[data-natdel]").forEach((x) => x.onclick = () => { const r0 = ((r.nat || {}).rules || [])[+x.dataset.natdel]; if (r0) act("/sandbox/nat/rule/delete", { device: sel, acl: r0.acl, interface: r0.interface }); });
}
const FOLD = (() => { try { return JSON.parse(localStorage.getItem("sbx-fold") || "{}"); } catch { return {}; } })();
const isOpen = (id, def) => (id in FOLD ? FOLD[id] : def);
const sect = (id, title, tip, html, def = true) => html ? `<div class="sec${isOpen(id, def) ? "" : " fold"}" data-sec="${id}"><h5 data-tip="${tip}" tabindex="0" role="button" aria-expanded="${isOpen(id, def)}"><i class="chev"></i>${t(title)}</h5><div class="sb">${html}</div></div>` : "";
function toggleFold(el, id, def) { const open = el.classList.contains("fold"); el.classList.toggle("fold", !open); FOLD[id] = open; localStorage.setItem("sbx-fold", JSON.stringify(FOLD)); const h = el.querySelector(":scope > h5, :scope > h4"); if (h) h.setAttribute("aria-expanded", String(open)); }
function initFold() {
  const DEF = { "c-aud": false, "c-dhcp": false };
  document.querySelectorAll("#side .card").forEach((c) => { const id = c.id, open = isOpen(id, DEF[id] ?? true); c.classList.toggle("fold", !open); const h = c.querySelector(":scope > h4"); if (h) { h.tabIndex = 0; h.setAttribute("role", "button"); h.setAttribute("aria-expanded", String(open)); if (!h.querySelector(".chev")) h.insertAdjacentHTML("afterbegin", '<i class="chev"></i>'); } });
  document.querySelectorAll("#side .grp").forEach((g) => { g.tabIndex = 0; });
  document.addEventListener("click", (e) => {
    if (e.target.closest(".qm")) return;
    const h5 = e.target.closest("#insp .sec > h5"); if (h5) { const sc = h5.parentElement; toggleFold(sc, sc.dataset.sec); return; }
    const h4 = e.target.closest("#side .card > h4"); if (h4) { const c = h4.parentElement; toggleFold(c, c.id); }
  });
  document.addEventListener("keydown", (e) => { if ((e.key === "Enter" || e.key === " ") && e.target.matches && e.target.matches("#insp .sec > h5, #side .card > h4")) { e.preventDefault(); e.target.click(); } });
}
async function demo() {
  const d = QS.get("demo"); if (!d) return;
  if (d === "tip") { if (QS.get("pre") === "audit") await runAudit(); await new Promise((r) => setTimeout(r, 300)); const e = document.querySelector(QS.get("sel")); if (e) showTip(e); }
  if (d === "audit") { await runAudit(); }
  if (d === "audit2") { await runAudit(); cellDetail("XP-1", "INET"); $("audit").scrollIntoView(); }
  if (d === "builder") { openBuilder(); $("cb-name").value = "Vibration sensor"; cb.icon = "sensor"; $("cb-pd").checked = true; $("cb-pdw").value = 6.5; $("cb-role").dispatchEvent(new Event("change")); }
  if (d === "custom") { const c = { label: "Core 8p", icon: "switch", role: "switch", ports: { rj45: { count: 6, speed: "1G" }, fiber: { count: 2, speed: "10G" } }, poe: { source: { budget_w: 60 } }, bluetooth: true }; await act("/sandbox/device", { kind: "custom", custom: c, x: 20, y: 10 }); sel = rep.devices.filter((x) => x.kind === "custom").pop().name; inspect(); draw(); }
  if (d === "home") { await act("/sandbox/ip", { device: "ROUTER", interface: "LAN1", ip: "10.5.5.1", prefix: 24 }); sel = QS.get("dev") || "ROUTER"; inspect(); draw(); }
  if (d === "sel") { sel = QS.get("dev"); inspect(); draw(); }
  if (d === "power") { sel = "PC1"; await powerCycle(); }
  if (d === "probe") { sel = "PC1"; await probe(); }
  if (d === "dhcp") { dhcpResult("PC1", await api("POST", "/dhcp", { host: "PC1" })); sel = "PC1"; inspect(); draw(); }
  if (d === "menu") { cableType = "cat6"; setMode("cable"); badge(); const ports = await api("GET", "/sandbox/ports/SW1"), p = pos("SW1"); const r = $("plan").getBoundingClientRect(), st = $("stage").getBoundingClientRect(); draft = null; showMenu("SW1", ports, X(p.x) + r.left - st.left, Y(p.y) + r.top - st.top, () => {}); }
  if (d === "bend") { cableType = "cat6"; setMode("cable"); badge(); const a = pos("PC2"); draft = { a: "PC2", a_if: "eth0", wp: [{ x: 8, y: 30 }, { x: 40, y: 30 }, { x: 40, y: 16 }], cur: { x: 32, y: 14 } }; draw(); hint(); }
}

// ---------------------------------------------------------------- custom devices, Save / Open
const customLabel = (r) => r && r.kind === "custom" && r.custom ? esc(r.custom.label) : "";
function customBlock(r) {
  if (!r || r.kind !== "custom" || !r.custom) return ""; const c = r.custom, p = c.ports, parts = [];
  if (p.rj45.count) parts.push(`${p.rj45.count} × RJ-45 ${p.rj45.speed}`); if (p.fiber.count) parts.push(`${p.fiber.count} × ${t("custom.fiber")} ${p.fiber.speed}`);
  if (c.wifi !== "none") parts.push(t("custom.wifi." + c.wifi)); if (c.managed) parts.push(t("custom.managed_short")); if (c.bluetooth) parts.push("Bluetooth"); if (c.poe && c.poe.source) parts.push(t("custom.poe_src_short", { w: c.poe.source.budget_w })); if (c.poe && c.poe.powered) parts.push(t("custom.poe_pd_short", { w: c.poe.powered.class_w }));
  return `<div data-tip="tip.custom.stack"><b>${t("custom.stack")}</b>${parts.map(esc).join(", ")}</div>`;
}
const savedCustom = () => { try { return JSON.parse(localStorage.getItem("sbx-custom") || "[]"); } catch { return []; } };
function buildCustomPalette() {
  const box = $("cpal"); const l = savedCustom();
  box.innerHTML = `<div class="pal-i" id="cnew" data-tip="tip.custom.new"><svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#7fc4ff" stroke-width="1.6"><path d="M12 5v14M5 12h14"/></svg><span>${t("custom.new")}</span></div>` +
    l.map((c, i) => `<div class="pal-i" data-ci="${i}" data-tip="tip.custom.saved"><svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#7fc4ff" stroke-width="1.6">${ICON["ci-" + c.icon] || ""}</svg><span>${esc(c.label)}</span><u data-del="${i}" title="${t("custom.forget")}">×</u></div>`).join("");
  $("cnew").onclick = () => openBuilder();
  box.querySelectorAll("[data-ci]").forEach((el) => el.addEventListener("pointerdown", (e) => { if (e.target.dataset.del !== undefined) return; startPaletteDrag(e, "custom", savedCustom()[+el.dataset.ci]); }));
  box.querySelectorAll("[data-del]").forEach((u) => u.onclick = (e) => { e.stopPropagation(); const a = savedCustom(); a.splice(+u.dataset.del, 1); localStorage.setItem("sbx-custom", JSON.stringify(a)); buildCustomPalette(); });
}
const ICONS = ["pc", "laptop", "server", "nas", "printer", "camera", "phone", "display", "sensor", "plc", "switch", "router", "ap", "tablet", "scanner", "speaker"], SPEEDS = ["10M", "100M", "1G", "2.5G", "5G", "10G", "25G", "40G", "100G"];
let cb = null;
function openBuilder() {
  cb = { label: "", icon: "sensor", role: "endpoint", wifi: "none", rj: 1, rjs: "100M", fb: 0, fbs: "1G", src: false, srcw: 120, pd: false, pdw: 15.4, bt: false };
  const sp = (id) => `<select id="${id}">${SPEEDS.map((v) => `<option>${v}</option>`).join("")}</select>`;
  $("cbody").innerHTML = `
  <label>${t("custom.name")}<input id="cb-name" maxlength="40" data-tip="tip.custom.name"></label>
  <div class="cb-icons" id="cb-icons" data-tip="tip.custom.icon">${ICONS.map((k) => `<button type="button" data-ic="${k}"><svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#7fc4ff" stroke-width="1.6">${ICON["ci-" + k]}</svg></button>`).join("")}</div>
  <label>${t("custom.role")}<select id="cb-role" data-tip="tip.custom.role"><option value="endpoint">${t("custom.role.endpoint")}</option><option value="switch">${t("custom.role.switch")}</option><option value="router">${t("custom.role.router")}</option></select></label>
  <label>${t("custom.wifi")}<select id="cb-wifi" data-tip="tip.custom.wifi"><option value="none">${t("custom.wifi.none")}</option><option value="client">${t("custom.wifi.client")}</option><option value="ap">${t("custom.wifi.ap")}</option></select></label>
  <div class="cb-row" id="cb-rjrow" data-tip="tip.custom.rj45"><span>RJ-45</span><input id="cb-rj" type="number" min="0" max="48" value="1"> ${sp("cb-rjs")}</div>
  <div class="cb-row" id="cb-fbrow" data-tip="tip.custom.fiber"><span>${t("custom.fiber")}</span><input id="cb-fb" type="number" min="0" max="8" value="0"> ${sp("cb-fbs")}</div>
  <label class="cb-chk" id="cb-mgrow" data-tip="tip.custom.managed"><input id="cb-mg" type="checkbox"> ${t("custom.managed")}</label>
  <label class="cb-chk" data-tip="tip.custom.bt"><input id="cb-bt" type="checkbox"> Bluetooth <small>${t("custom.bt_note")}</small></label>
  <label class="cb-chk" id="cb-srcrow" data-tip="tip.custom.src"><input id="cb-src" type="checkbox"> ${t("custom.poe_src")} <input id="cb-srcw" type="number" min="1" max="2000" value="120" style="width:64px"> ${t("unit.w")}</label>
  <label class="cb-chk" id="cb-pdrow" data-tip="tip.custom.pd"><input id="cb-pd" type="checkbox"> ${t("custom.poe_pd")} <input id="cb-pdw" type="number" min="1" max="100" step="0.1" value="15.4" style="width:64px"> ${t("unit.w")}</label>
  <div id="cb-err" class="cb-err"></div>`;
  $("cb-rjs").value = "100M"; $("cb-fbs").value = "1G";
  const refresh = () => {
    const role = $("cb-role").value, wifi = $("cb-wifi").value; document.querySelectorAll("#cb-icons button").forEach((b) => b.classList.toggle("on", b.dataset.ic === cb.icon));
    $("cb-rjrow").hidden = wifi !== "none" && wifi !== "ap"; $("cb-fbrow").hidden = wifi !== "none"; $("cb-rj").disabled = wifi === "ap"; if (wifi === "ap") $("cb-rj").value = 1;
    $("cb-srcrow").hidden = role === "endpoint" || wifi !== "none"; $("cb-pdrow").hidden = wifi === "client";
    $("cb-mgrow").hidden = role !== "switch";
    $("cb-wifi").disabled = role !== "endpoint"; if (role !== "endpoint") $("cb-wifi").value = "none";
  };
  $("cb-icons").onclick = (e) => { const b = e.target.closest("[data-ic]"); if (b) { cb.icon = b.dataset.ic; refresh(); } };
  ["cb-role", "cb-wifi"].forEach((id) => $(id).onchange = refresh); refresh(); $("cmodal").hidden = false; $("cb-name").focus();
}
function builderSpec() {
  const role = $("cb-role").value, wifi = $("cb-wifi").value, num = (id) => +$(id).value || 0;
  const c = { label: $("cb-name").value.trim(), icon: cb.icon, role, wifi, bluetooth: $("cb-bt").checked, ports: { rj45: { count: wifi === "client" ? 0 : num("cb-rj"), speed: $("cb-rjs").value }, fiber: { count: wifi === "none" ? num("cb-fb") : 0, speed: $("cb-fbs").value } }, poe: {} };
  if (role === "switch" && $("cb-mg").checked) c.managed = true;
  if (!$("cb-srcrow").hidden && $("cb-src").checked) c.poe.source = { budget_w: num("cb-srcw") };
  if (!$("cb-pdrow").hidden && $("cb-pd").checked) c.poe.powered = { class_w: num("cb-pdw"), draw_w: Math.min(num("cb-pdw"), 8) };
  return c;
}
function initCustom() {
  $("cb-cancel").onclick = () => $("cmodal").hidden = true;
  const submit = async (save) => { const c = builderSpec(); try { await api("POST", "/sandbox/custom/check", c); } catch (e) { $("cb-err").textContent = e.message; return; }
    if (save) { const a = savedCustom().filter((x) => x.label !== c.label); a.push(c); localStorage.setItem("sbx-custom", JSON.stringify(a)); buildCustomPalette(); toast(t("custom.saved", { name: c.label })); } $("cmodal").hidden = true; };
  $("cb-ok").onclick = () => submit(true);
  $("bSave").onclick = async () => { if (!rep) { toast(t("toast.load_first")); return; } try { const j = await api("GET", "/sandbox/export"); const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([JSON.stringify(j, null, 1)], { type: "application/json" })); a.download = "scenario.json"; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000); } catch (e) { toast(e.message); } };
  $("bOpen").onclick = () => $("openf").click();
  $("openf").onchange = async () => { const f = $("openf").files[0]; $("openf").value = ""; if (!f) return; let spec; try { spec = JSON.parse(await f.text()); } catch { toast(t("err.bad_file")); return; }
    try { view = { z: 1, px: 0, py: 0 }; apply(await api("POST", "/sandbox/load", spec)); sel = selCable = null; $("out").textContent = ""; setMode("select"); toast(t("file.opened", { name: f.name })); } catch (e) { toast(e.message); } };
}
function initPanels() {
  const st = (() => { try { return JSON.parse(localStorage.getItem("sbx-panels") || "{}"); } catch { return {}; } })();
  const set = (side, closed, keep) => { st[side] = closed; if (!keep) localStorage.setItem("sbx-panels", JSON.stringify(st));
    const el = $(side === "L" ? "palette" : "side"), h = $("hd" + side); el.classList.toggle("col", closed);
    h.textContent = (side === "L") === closed ? "›" : "‹"; h.dataset.tip = closed ? (side === "L" ? "tip.panel.open_l" : "tip.panel.open_r") : (side === "L" ? "tip.panel.close_l" : "tip.panel.close_r");
    h.setAttribute("aria-label", t(h.dataset.tip)); h.setAttribute("aria-expanded", String(!closed)); };
  // first start on a small window (laptop, Windows display scaling): hide the panels so the map is visible
  const w = window.innerWidth; if (w < 1500 && !("L" in st)) st.L = w < 1300; if (w < 1500 && !("R" in st)) st.R = w < 1000;
  ["L", "R"].forEach((s) => { set(s, !!st[s], true); $("hd" + s).onclick = () => set(s, !st[s]); });
  window.openRight = () => { if (st.R) set("R", false); };
  window.refreshPanelTips = () => ["L", "R"].forEach((s) => set(s, !!st[s], true));
  $("palette").addEventListener("transitionend", () => rep && draw()); $("side").addEventListener("transitionend", () => rep && draw());
}
boot(); initTips(); initFold(); initPanels();

window.addEventListener("keydown", (e) => { if ((e.key === "Delete" || e.key === "Backspace") && selZone && !/INPUT|TEXTAREA|SELECT/.test((document.activeElement || {}).tagName || "")) { const id = selZone; selZone = null; act("/sandbox/zone/delete", { id }); } });
