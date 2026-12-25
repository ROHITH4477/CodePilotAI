import ast
import subprocess
import tempfile
from pathlib import Path

FUNCS = (ast.FunctionDef, ast.AsyncFunctionDef)
DEFS = (*FUNCS, ast.ClassDef)


def calls(node):
    found = set()
    todo = [node]
    while todo:
        n = todo.pop()
        if isinstance(n, ast.Call):
            f = n.func
            if isinstance(f, ast.Name):
                found.add(f.id)
            elif isinstance(f, ast.Attribute):
                own = getattr(f.value, "id", None) in ("self", "cls")
                found.add(("self." if own else ".") + f.attr)
        kids = ast.iter_child_nodes(n)
        if isinstance(node, ast.ClassDef):
            kids = [c for c in kids if not isinstance(c, DEFS)]
        todo.extend(kids)
    return sorted(found)


def source(node, lines):
    skip = set()
    if isinstance(node, ast.ClassDef):
        for c in ast.walk(node):
            if c is not node and isinstance(c, DEFS):
                top = min([c.lineno] + [d.lineno for d in c.decorator_list])
                skip.update(range(top, c.end_lineno + 1))
    return "\n".join(
        lines[i - 1] for i in range(node.lineno, node.end_lineno + 1) if i not in skip
    )


def parse(path, root):
    try:
        src = path.read_text(encoding="utf-8")
        tree = ast.parse(src)
    except (SyntaxError, ValueError, OSError):
        return []
    lines = src.split("\n")
    imports = [ast.unparse(n) for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    owner = {
        c: p.name
        for p in ast.walk(tree)
        if isinstance(p, ast.ClassDef)
        for c in p.body
        if isinstance(c, FUNCS)
    }
    return [
        {
            "name": n.name,
            "kind": "class" if isinstance(n, ast.ClassDef) else "function",
            "cls": owner.get(n, ""),
            "file": path.relative_to(root).as_posix(),
            "start": n.lineno,
            "end": n.end_lineno,
            "code": source(n, lines),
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
