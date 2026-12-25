from app.github import changed, pick
from app.ingest import scan


def test_changed_lines():
    diff = "@@ -1,3 +1,3 @@\n a\n-b\n+c\n d\n@@ -10,2 +10,3 @@\n x\n+y\n z"
    assert changed(diff) == {2, 11}


def test_picks_only_changed_functions(tmp_path):
    (tmp_path / "m.py").write_text("def a():\n    return 1\n\n\ndef b():\n    return a()\n")
    hits = pick(scan(tmp_path), {"m.py": {6}})
    assert [h["name"] for h in hits] == ["b"]
    assert [c["name"] for c in hits[0]["calls"]] == ["a"]
