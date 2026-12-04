import glob
import json
import pathlib

import pytest

from app.engine.sandbox import Sandbox

FILES = sorted(glob.glob(str(pathlib.Path(__file__).resolve().parent.parent / "examples/sandbox/*.json")))


def snap(sb):
    r = sb.refresh()
    return json.dumps({"r": r, "audit": sb.audit(), "dhcp": sb.dhcp_view()}, sort_keys=True, default=str)


@pytest.mark.parametrize("f", FILES)
def test_save_and_open_round_trip(f):
    a = Sandbox.from_spec(json.load(open(f)))
    spec = json.loads(json.dumps(a.export_spec()))  # must be plain JSON
    b = Sandbox.from_spec(spec)
    assert snap(a) == snap(b)
    assert b.problems == a.problems
