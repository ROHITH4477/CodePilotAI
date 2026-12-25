import json

import pytest

from app.analyze import LLMError, build, check

FUNC = {
    "name": "avg",
    "kind": "function",
    "file": "m.py",
    "start": 10,
    "code": "def avg(xs):\n    return sum(xs) / len(xs)",
    "calls": [],
    "called_by": [],
}


def reply(**kw):
    item = {
        "id": "T0",
        "issue": "fails on empty list",
        "severity": "high",
        "old": "    return sum(xs) / len(xs)",
        "new": "    return sum(xs) / len(xs) if xs else 0",
        **kw,
    }
    return json.dumps({"issues": [item]})


def test_keeps_valid():
    targets, _ = build([FUNC])
    good, bad = check(reply(), targets)
    assert good[0]["line"] == 11
    assert bad == 0


def test_rejects_made_up_code():
    targets, _ = build([FUNC])
    assert check(reply(old="return total"), targets) == ([], 1)
    assert check(reply(id="T9"), targets) == ([], 1)


def test_bad_json():
    with pytest.raises(LLMError):
        check("sorry", {})


@pytest.mark.parametrize(
    "raw",
    [
        "```json\n" + reply() + "\n```",
        "Here you go: " + reply() + " done",
        json.dumps(json.loads(reply())["issues"]),
        reply().replace("fails on", "fails\non").replace("\\non", "\non"),
    ],
)
def test_messy_replies(raw):
    targets, _ = build([FUNC])
    assert len(check(raw, targets)[0]) == 1
