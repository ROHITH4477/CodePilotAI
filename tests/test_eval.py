import pytest

from eval.cases import CASES


def passes(code, test):
    space = {}
    exec(code, space)
    try:
        exec(test, space)
        return True
    except Exception:
        return False


@pytest.mark.parametrize("item", CASES, ids=[c["id"] for c in CASES])
def test_case_is_sound(item):
    if not item["fix"]:
        assert passes(item["code"], item["check"])
        return
    old, new = item["fix"]
    assert item["code"].count(old) == 1
    assert not passes(item["code"], item["check"])
    assert passes(item["code"].replace(old, new), item["check"])
