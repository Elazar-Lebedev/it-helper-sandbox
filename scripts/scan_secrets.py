#!/usr/bin/env python3
"""Leak scanner (stdlib only). Usage:
  scan_secrets.py --staged        scan staged changes (pre-commit)
  scan_secrets.py --tree          scan every tracked file
  scan_secrets.py --history       scan added lines of every commit + commit author emails
Personal terms (name, employer, other projects) live in the git-ignored file
.scan-terms (one regex per line) so they never get committed. Exit 1 on findings."""
import re, subprocess, sys, pathlib

PATTERNS = {
    "aws key": r"AKIA[0-9A-Z]{16}",
    "github token": r"gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}",
    "api key (sk-)": r"\bsk-[A-Za-z0-9_-]{20,}",
    "slack token": r"xox[abprs]-[A-Za-z0-9-]{10,}",
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "google api key": r"AIza[0-9A-Za-z_-]{35}",
    "secret assignment": r"(?i)\b(api[_-]?key|secret|token|passw(?:or)?d)\b[\"']?\s*[:=]\s*[\"'][A-Za-z0-9/+_.-]{12,}[\"']",
    "absolute local path": r"(?:/home/[a-z0-9_.-]+/|/Users/[A-Za-z0-9_.-]+/|C:\\Users\\)",
    "email address": r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}",
}
EMAIL_OK = re.compile(r"users\.noreply\.github\.com|@example\.(com|org)|@localhost")
# Findings that exist upstream (not ours) and are public already: matched by file path.
SKIP_PATH = re.compile(r"^(LICENSE|\.github/workflows/secret-scan\.yml|scripts/scan_secrets\.py)$")
ROOT = pathlib.Path(__file__).resolve().parent.parent


def terms():
    f = ROOT / ".scan-terms"
    return [re.compile(l.strip(), re.I) for l in f.read_text().splitlines() if l.strip() and not l.startswith("#")] if f.exists() else []


def check(path, line, text, extra, out):
    if SKIP_PATH.match(path):
        return
    for name, pat in PATTERNS.items():
        for m in re.finditer(pat, text):
            if name == "email address" and EMAIL_OK.search(m.group(0)):
                continue
            if name == "absolute local path" and path.endswith(".md") and "example" in text.lower():
                continue
            out.append(f"{path}:{line}: {name}: {m.group(0)[:60]}")
    for t in extra:
        if t.search(text):
            out.append(f"{path}:{line}: personal term /{t.pattern}/")


def git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, errors="replace").stdout


def main():
    mode, out, extra = (sys.argv[1] if len(sys.argv) > 1 else "--staged"), [], terms()
    if mode == "--tree":
        for p in git("ls-files").splitlines():
            try:
                for i, l in enumerate((ROOT / p).read_text(errors="replace").splitlines(), 1):
                    check(p, i, l, extra, out)
            except (IsADirectoryError, FileNotFoundError):
                pass
    else:
        args = ["diff", "--cached", "-U0"] if mode == "--staged" else ["log", "-p", "-U0", "--all", "--format=commit %H"]
        path = ""
        for l in git(*args).splitlines():
            if l.startswith("+++ b/"):
                path = l[6:]
            elif l.startswith("+") and not l.startswith("+++"):
                check(path, 0, l[1:], extra, out)
    if mode == "--history":
        # every commit must use a no-reply identity
        authors = {l for l in git("log", "--all", "--format=%an <%ae>|%cn <%ce>").splitlines()}
        mine = [a for a in authors if "noreply" not in a]
        out += [f"commit identity not no-reply: {a}" for a in mine]
    if out:
        print("POSSIBLE LEAKS:"); print("\n".join(sorted(set(out))[:80])); sys.exit(1)
    print("scan clean:", mode)


main()
