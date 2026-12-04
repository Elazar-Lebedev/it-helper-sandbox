import json
import pathlib
import re

D = pathlib.Path(__file__).resolve().parent.parent / "app" / "static" / "sandbox"


def test_language_files_have_same_keys():
    en = json.loads((D / "i18n" / "en.json").read_text())
    ru = json.loads((D / "i18n" / "ru.json").read_text())
    assert set(en) == set(ru), (set(en) ^ set(ru))


def test_every_used_key_exists():
    en = json.loads((D / "i18n" / "en.json").read_text())
    src = (D / "sandbox.js").read_text() + (D / "index.html").read_text()
    used = set(re.findall(r'\bt\("([a-z0-9_.]+)"', src)) | set(re.findall(r'data-i18n="([a-z0-9_.]+)"', src))
    missing = sorted(k for k in used if not k.endswith(".") and k not in en)
    assert not missing, missing


def test_placeholders_match():
    en = json.loads((D / "i18n" / "en.json").read_text())
    ru = json.loads((D / "i18n" / "ru.json").read_text())
    for k in en:
        assert set(re.findall(r"\{(\w+)\}", en[k])) == set(re.findall(r"\{(\w+)\}", ru[k])), k


def test_every_tooltip_key_exists_in_both_languages():
    en = json.loads((D / "i18n" / "en.json").read_text())
    ru = json.loads((D / "i18n" / "ru.json").read_text())
    src = (D / "sandbox.js").read_text() + (D / "index.html").read_text()
    used = {k for k in re.findall(r'"(tip\.[a-zA-Z0-9_.\-]+)"', src) if not k.endswith(".")}
    used |= {f"tip.kind.{k}" for k in ("host", "switch", "mswitch", "router", "homerouter", "ap", "wifi-client")}
    used |= {f"tip.ct.{k}" for k in ("cat5e", "cat6", "fiber_mm", "fiber_sm")}
    for k in used:
        assert k in en and k in ru and en[k].strip() and ru[k].strip(), k


def test_every_finding_and_alert_code_has_a_tip_and_text():
    en = json.loads((D / "i18n" / "en.json").read_text())
    eng = pathlib.Path(__file__).resolve().parent.parent / "app" / "engine"
    codes = set(re.findall(r'"code": "([a-z_]+)"', (eng / "audit.py").read_text()))
    assert codes
    for c in codes:
        assert f"tip.find.{c}" in en and f"find.{c}" in en, c
    sb = (eng / "sandbox.py").read_text()
    for c in set(re.findall(r'"code": "([a-z_]+)"', sb)) & {"multi_server", "mixed_subnets", "apipa", "consumer_router", "clients_on_consumer"}:
        assert f"tip.alert.{c}" in en and f"alert.{c}" in en, c
