from pathlib import PurePosixPath

from .index import db

PENALTY = 0.15
LIMIT = 5
COMMON = {name for t in (str, bytes, list, dict, set, tuple) for name in dir(t)}


def is_test(file):
    p = PurePosixPath(file)
    return (
        any(part in ("test", "tests") for part in p.parts[:-1])
        or p.name.startswith("test_")
        or p.name.endswith("_test.py")
        or p.name == "conftest.py"
    )


def targets(src, call, names):
    attr = call.startswith(".")
    own = call.startswith("self.")
    name = call.split(".")[-1]
    found = names.get(name, [])
    if own:
        return [
            i for i, m in found
            if m["file"] == src["file"] and m["cls"] == src["cls"]
        ]
    if attr:
        if name in COMMON:
            return []
    else:
        found = [(i, m) for i, m in found if not m["cls"]]
        local = [(i, m) for i, m in found if m["file"] == src["file"]]
        found = local or found
    main = [(i, m) for i, m in found if not is_test(m["file"])]
    found = main or found
    return [found[0][0]] if len(found) == 1 else []


def graph(metas):
    names = {}
    for i, m in metas.items():
        names.setdefault(m["name"], []).append((i, m))
    out = {i: set() for i in metas}
    back = {i: set() for i in metas}
    for i, m in metas.items():
        for call in m["calls"].split():
            for j in targets(m, call, names):
                if j != i:
                    out[i].add(j)
                    back[j].add(i)
    return out, back


def search(rid, query, k=5):
    col = db.get_collection(rid)
    res = col.query(query_texts=[query], n_results=k * 4)
    found = zip(res["ids"][0], res["distances"][0], res["metadatas"][0])
    hits = sorted(found, key=lambda h: h[1] + PENALTY * is_test(h[2]["file"]))[:k]
    data = col.get(include=["metadatas", "documents"])
    metas = dict(zip(data["ids"], data["metadatas"]))
    docs = dict(zip(data["ids"], data["documents"]))
    out, back = graph(metas)

    def view(i):
        m = metas[i]
        return {
            **{key: m[key] for key in ("name", "cls", "file", "start", "end")},
            "kind": m.get("kind", "function"),
            "code": docs[i],
        }

    def near(ids):
        order = sorted(ids, key=lambda i: (is_test(metas[i]["file"]), i))
        return [view(i) for i in order[:LIMIT]]

    return [{**view(i), "calls": near(out[i]), "called_by": near(back[i])} for i, _, _ in hits]
