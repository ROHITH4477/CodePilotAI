import hashlib

import chromadb

db = chromadb.PersistentClient(path="db")


def index(url, chunks):
    key = url.rstrip("/").removesuffix(".git").lower()
    rid = "r" + hashlib.sha1(key.encode()).hexdigest()[:12]
    if rid in [getattr(c, "name", c) for c in db.list_collections()]:
        db.delete_collection(rid)
    col = db.create_collection(rid, metadata={"hnsw:space": "cosine", "url": url})
    for i in range(0, len(chunks), 500):
        part = chunks[i : i + 500]
        col.add(
            ids=[f"{c['file']}:{c['start']}:{c['name']}" for c in part],
            documents=[c["code"] for c in part],
            metadatas=[
                {
                    "name": c["name"],
                    "kind": c["kind"],
                    "cls": c["cls"],
                    "file": c["file"],
                    "start": c["start"],
                    "end": c["end"],
                    "imports": "\n".join(c["imports"]),
                    "calls": " ".join(c["calls"]),
                }
                for c in part
            ],
        )
    return rid
