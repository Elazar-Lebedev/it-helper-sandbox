# IT Helper Sandbox

A small network sandbox for IT people: draw a floor plan, place PCs, switches, routers, access points and Wi-Fi clients, connect them with cables (Cat5e/Cat6 copper, multimode/single-mode fibre) and see what actually works.

- Cable length limits follow the real route, including bends (copper 100 m, multimode fibre 550 m, single-mode fibre 10 km). Too-long links go down.
- Copper and fibre ports are separate; the port menu only offers free ports of the matching type.
- Wi-Fi signal drops with distance and walls.
- Real behaviour underneath: ping, ARP, VLAN, routing, DHCP, DHCP snooping and more (from the NetSim engine).
- Built-in scenario: rogue DHCP server, with and without DHCP snooping.
- The engine and the UI are separate. The UI (`app/static/sandbox/`) only uses the HTTP API (`/api/*`), so it can be replaced.
- Optional AI assistant hook (`app/assistant.py`), off by default.

## Run

Windows: see README-WINDOWS.md (double-click START-WINDOWS.bat).
macOS (untested on a real Mac): README-FIRST-MAC.txt and README-MAC.md. / macOS (не проверено на настоящем Mac): README-FIRST-MAC.txt, README-MAC.md.


    pip install -r requirements.txt
    uvicorn app.main:app --port 8000
    # open http://localhost:8000/sandbox

Tests: `pip install -r requirements-dev.txt && pytest`

Scenarios are plain JSON, see `examples/sandbox/`.

## Safety for contributors

Run `sh scripts/install-hooks.sh` once. A pre-commit hook and a CI job scan for keys, local paths and e-mail addresses. Keep secrets in `.env` (git-ignored, see `.env.example`).

## Credits and license

MIT. Based on [joxorsayan/netsim](https://github.com/joxorsayan/netsim) (c) 2025 Sayan Roy Chowdhury. See `NOTICE.md` and `LICENSE`. The original README is in `docs/UPSTREAM_README.md`.
