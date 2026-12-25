from app.ingest import scan
from app.retrieve import graph, is_test

CODE = """
def clean(s):
    return s.replace("a", "b")


class Box:
    size = 1

    def replace(self, s):
        return clean(s)

    def run(self):
        return self.replace("x")
"""


def build(tmp_path):
    (tmp_path / "box.py").write_text(CODE)
    chunks = scan(tmp_path)
    metas = {c["name"]: {**c, "calls": " ".join(c["calls"])} for c in chunks}
    return chunks, graph(metas)


def test_links(tmp_path):
    _, (out, back) = build(tmp_path)
    assert out["run"] == {"replace"}
    assert out["replace"] == {"clean"}
    assert out["clean"] == set()
    assert back["clean"] == {"replace"}


def test_class_header(tmp_path):
    chunks, _ = build(tmp_path)
    box = next(c for c in chunks if c["name"] == "Box")
    assert "size = 1" in box["code"]
    assert "def run" not in box["code"]


def test_is_test():
    assert is_test("tests/a.py")
    assert is_test("src/test_a.py")
    assert not is_test("src/latest.py")
