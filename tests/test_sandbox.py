import pytest

from app.sandbox import SandboxError, judge, patch

CODE = "def a(x):\n    return x\n\n\ndef b(x):\n    return x\n"


def test_patches_the_right_line(tmp_path):
    (tmp_path / "m.py").write_text(CODE)
    patch(tmp_path, "m.py", 6, "return x", "return x + 1")
    assert (tmp_path / "m.py").read_text() == CODE[:-2] + "x + 1\n"


@pytest.mark.parametrize("file,line", [("../m.py", 2), ("m.py", 3)])
def test_rejects_bad_patch(tmp_path, file, line):
    (tmp_path / "m.py").write_text(CODE)
    with pytest.raises(SandboxError):
        patch(tmp_path, file, line, "return x", "return 1")


def test_judge():
    assert judge(1, 0) == "verified"
    assert judge(0, 0) == "unproven"
    assert judge(1, 1) == "failed"
    assert judge(2, 2) == "error"
