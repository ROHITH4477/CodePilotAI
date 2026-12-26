import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

from app import sandbox
from app.analyze import MODEL, LLMError, ask, build, check
from app.github import pick
from app.ingest import scan

from .cases import CASES

HERE = Path(__file__).parent
CACHE = HERE / "results.json"
MODES = ("with", "without")
WAIT = 5


def retry(func, *args, **kw):
    for i in range(4):
        time.sleep(WAIT)
        try:
            return func(*args, **kw)
        except LLMError as e:
            if e.code != 429 or i == 3:
                raise
            print("  rate limited, waiting 60s")
            time.sleep(60)


def prove(before, **fix):
    shutil.rmtree(before.parent / "after", ignore_errors=True)
    return sandbox.prove(before, **fix)


def write(folder, code):
    folder.mkdir()
    (folder / "m.py").write_text(code, encoding="utf-8")


def review(item, folder, mode):
    chunks = scan(folder)
    top = next(c for c in chunks if c["name"] == item["target"])
    hits = pick(chunks, {"m.py": {top["start"]}})
    if mode == "without":
        hits = [{**h, "calls": [], "called_by": []} for h in hits]
    targets, text = build(hits)
    return check(retry(ask, text), targets)[0]


def oracle(item, root, issues):
    folder = root / "oracle"
    write(folder, item["code"])
    try:
        for x in sorted(issues, key=lambda x: -x["line"]):
            sandbox.patch(folder, "m.py", x["line"], x["old"], x["new"])
    except sandbox.SandboxError:
        shutil.rmtree(folder)
        return False
    body = "\n".join("    " + row for row in item["check"].split("\n"))
    (folder / sandbox.TEST).write_text(f"from m import *\n\n\ndef test_it():\n{body}\n", encoding="utf-8")
    code, _ = sandbox.run(folder)
    shutil.rmtree(folder)
    return code == 0


def trial(item, mode):
    with tempfile.TemporaryDirectory() as d:
        root = Path(d).resolve()
        root.chmod(0o755)
        before = root / "before"
        write(before, item["code"])
        issues = review(item, before, mode)
        row = {"found": bool(issues), "fixed": False, "verdict": None, "right": None}
        if not issues:
            return row
        row["fixed"] = oracle(item, root, issues)
        if mode == "with":
            first = {k: issues[0][k] for k in ("file", "name", "line", "issue", "old", "new")}
            try:
                res = retry(prove, before, **first)
                row["verdict"] = res["verdict"]
                if res["verdict"] == "error":
                    print("  BEFORE:", res["before"])
                    print("  AFTER:", res["after"])
                row["right"] = oracle(item, root, issues[:1])
            except sandbox.SandboxError as e:
                print("  SANDBOX:", e)
                row["verdict"] = "error"
            except LLMError as e:
                if e.code == 429:
                    raise
                print("  LLM:", e)
                row["verdict"] = "error"
        return row


def report(rows, model):
    out = [f"# CodePilot evaluation", "", f"Model: {model}", "",
           "| Measure | With dependencies | Without |", "|---|---|---|"]
    lines = [
        ("Simple bugs found", "simple", "found"),
        ("Cross-function bugs found", "cross", "found"),
        ("Simple bugs fixed", "simple", "fixed"),
        ("Cross-function bugs fixed", "cross", "fixed"),
        ("False alarms on correct code", "correct", "found"),
    ]
    for label, group, key in lines:
        cells = []
        for mode in MODES:
            got = [rows[f"{c['id']}:{mode}"] for c in CASES if c["group"] == group and f"{c['id']}:{mode}" in rows]
            cells.append(f"{sum(r[key] for r in got)}/{len(got)}")
        out.append(f"| {label} | {cells[0]} | {cells[1]} |")
    done = [r for k, r in rows.items() if k.endswith(":with") and r["verdict"]]
    passed = [r for r in done if r["verdict"] == "verified"]
    errors = sum(r["verdict"] == "error" for r in done)
    out += ["", f"Verifier: {len(passed)} of {len(done)} suggested fixes marked verified, "
            f"{sum(not r['right'] for r in passed)} of those failed the hidden test, {errors} ended in error."]
    return "\n".join(out) + "\n"


def main():
    model = os.getenv("LLM_MODEL", MODEL)
    rows = {}
    if CACHE.exists() and "--fresh" not in sys.argv:
        saved = json.loads(CACHE.read_text(encoding="utf-8"))
        if saved["model"] == model:
            rows = saved["rows"]
    with tempfile.TemporaryDirectory() as d:
        Path(d).chmod(0o755)
        write(Path(d) / "probe", "")
        (Path(d) / "probe" / sandbox.TEST).write_text("def test_it():\n    pass\n", encoding="utf-8")
        code, log = sandbox.run((Path(d) / "probe").resolve())
        if code:
            sys.exit(f"sandbox check failed: {log}")
    todo = [(c, m) for c in CASES for m in MODES if f"{c['id']}:{m}" not in rows]
    for i, (item, mode) in enumerate(todo, 1):
        print(f"[{i}/{len(todo)}] {item['id']} {mode} dependencies")
        try:
            rows[f"{item['id']}:{mode}"] = trial(item, mode)
        except LLMError as e:
            print(" ", e)
            if e.code in (429, 500):
                break
            continue
        CACHE.write_text(json.dumps({"model": model, "rows": rows}, indent=1), encoding="utf-8")
    text = report(rows, model)
    (HERE / "results.md").write_text(text, encoding="utf-8")
    print("\n" + text)
    left = len(CASES) * len(MODES) - len(rows)
    if left:
        print(f"{left} runs left, run this again to continue")


if __name__ == "__main__":
    main()