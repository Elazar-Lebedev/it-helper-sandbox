"""Check installed dependencies against the OSV.dev vulnerability database.

No secrets, no account. Sends only package names and versions to api.osv.dev.
Usage: python scripts/check_deps.py        (exit 1 if any known vulnerability)
"""
import json
import sys
import urllib.request
from importlib import metadata


def installed():
    skip = {"pip", "setuptools", "wheel", "pip-audit"}
    return sorted({(d.metadata["Name"], d.version) for d in metadata.distributions()
                   if d.metadata["Name"] and d.metadata["Name"].lower() not in skip})


def main():
    pkgs = installed()
    q = {"queries": [{"package": {"name": n, "ecosystem": "PyPI"}, "version": v} for n, v in pkgs]}
    req = urllib.request.Request("https://api.osv.dev/v1/querybatch", json.dumps(q).encode(),
                                 {"Content-Type": "application/json"})
    res = json.load(urllib.request.urlopen(req, timeout=30))["results"]
    bad = 0
    for (n, v), r in zip(pkgs, res):
        ids = [x["id"] for x in r.get("vulns", [])]
        if ids:
            bad += 1
            print(f"VULNERABLE {n} {v}: {', '.join(ids)}")
    print(f"checked {len(pkgs)} packages, {bad} with known vulnerabilities")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
