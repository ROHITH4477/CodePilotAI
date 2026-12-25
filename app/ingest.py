import ast
import subprocess
import tempfile
from pathlib import Path

DEFS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def calls(node):
    found = set()
    for c in ast.walk(node):
        if isinstance(c, ast.Call):
            f = c.func
            name = getattr(f, "id", None) or getattr(f, "attr", None)
            if name:
                found.add(name)
    return sorted(found)


def parse(path, root):
    try:
        src = path.read_text(encoding="utf-8")
        tree = ast.parse(src)
    except (SyntaxError, ValueError, OSError):
        return []
    imports = [ast.unparse(n) for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    return [
        {
            "name": n.name,
            "file": path.relative_to(root).as_posix(),
            "start": n.lineno,
            "end": n.end_lineno,
            "code": ast.get_source_segment(src, n),
            "imports": imports,
            "calls": calls(n),
        }
        for n in ast.walk(tree)
        if isinstance(n, DEFS)
    ]


def scan(root):
    root = Path(root)
    return [
        chunk
        for p in root.rglob("*.py")
        if not p.is_symlink()
        for chunk in parse(p, root)
    ]


def ingest(url):
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["git", "clone", "--depth", "1", url, d], check=True, capture_output=True, timeout=120)
        return scan(d)
