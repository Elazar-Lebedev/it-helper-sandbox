# Scenarios the engine must support

This is a collection list, not a build plan. Each entry says what the engine needs so that the scenario works as emergent behaviour (no hard-coded story). Keep it simple.

Status: [done] built and tested, [todo] not built.

## 1. Rogue home-router DHCP [done]
A consumer router with DHCP on is plugged into the office LAN. After a reboot, clients get wrong or APIPA (169.254.x.x) addresses.
Engine: boot times, DHCP discover/offer race, APIPA fallback, snooping. Tests: `tests/test_factory_dhcp.py`.

## 2. Factory segmentation: legacy OT machines (key scenario) [first version done]
OT machines run unpatched legacy Windows (XP etc.) that cannot be updated. They stay local and are domain-managed, with NO outbound internet and NO inbound from the internet. Several technology levels exist. Some levels must talk to each other, none may reach outside. Everything is configured at switch level: VLANs, trunks.
Goal: simulate, configure, inspect, and FIND holes in the segmentation.

Engine needs:
- VLANs: access ports, trunk ports (allowed VLAN list, native VLAN), per-VLAN broadcast domains.
- Inter-VLAN routing: router-on-a-stick or L3 switch (SVI), with static routes.
- ACLs or a simple firewall: permit/deny by source, destination, protocol/port, per interface and direction; default deny on the OT side.
- Domain reachability: a DC host (DNS, Kerberos/LDAP ports) that OT VLANs may reach, and nothing else.
- NAT/internet edge: an "internet" node and a gateway with NAT, so "no internet access" can be tested.
- Reachability audit: a "who can reach whom" matrix (host x host, by port), computed from the real config, with the reason a path is allowed or blocked.
- Hole finder: flag known weak spots, for example:
  - a trunk with all VLANs allowed, or native VLAN = a user VLAN;
  - an access port in the wrong VLAN;
  - an unused port left enabled in an OT VLAN;
  - a dual-homed device bridging two levels;
  - a Wi-Fi AP or home router bridging OT to office;
  - an ACL with a permit-any rule;
  - a default route reaching the OT VLAN;
  - an OT host with a direct path to the internet node.
- Tracing: for a chosen source and destination, show the hop path and the rule that blocks it.
Built: trunk allowed-VLAN lists, router sub-interfaces (router-on-a-stick), extended ACLs with `established` and `echo`, TCP probes, host services, `GET /api/sandbox/audit`, `POST /api/sandbox/trace`. Examples: `factory_ot.json` (clean) and `factory_ot_holes.json` (XP machines with a leaking ACL, an all-VLAN trunk and a home router in an OT VLAN). Tests: `tests/test_vlan_acl.py`. Not yet built: L3 switch SVIs, firewall zones in the audit, domain join traffic (Kerberos/LDAP flows beyond port reachability).
Original proposal: one `vlan` field per port, a `Router.acl` list, and an `audit()` function in the sandbox layer using the existing packet engine, so the matrix comes from real simulated probes, not a separate model.

## 3. Duplicate IP / ARP conflict [todo]
Engine: ARP table conflict detection, host warning, flapping.

## 4. Switch loop without STP [todo]
Engine: broadcast storm detection, simple STP (root election, blocked port).

## 5. Wrong gateway or mask [todo]
Engine: already mostly present; add a clear explanation in ping results.

## 6. DNS down [todo]
Engine: DNS server host, resolver config on clients, name-based ping.

## 7. Cable problems [partly done]
Too long [done]. Bad crimp, duplex mismatch, flapping link [todo].

## 8. Wi-Fi weak, interference, walls [partly done]
Walls and RSSI [done]. Channel overlap [todo].

## 9. Power loss and boot order [done]
Devices boot in their own time. Possible next step: UPS and ordered start.
