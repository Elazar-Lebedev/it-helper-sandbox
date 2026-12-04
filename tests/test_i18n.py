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
