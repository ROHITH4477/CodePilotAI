import subprocess

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .ingest import ingest

app = FastAPI(title="CodePilot AI")
store = {}


class Repo(BaseModel):
    url: str = Field(pattern=r"^https://github\.com/[\w.-]+/[\w.-]+/?$")


@app.post("/repos")
def add(repo: Repo):
    try:
        chunks = ingest(repo.url)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        raise HTTPException(400, "clone failed")
    rid = len(store) + 1
    store[rid] = chunks
    return {"id": rid, "chunks": len(chunks)}


@app.get("/repos/{rid}")
def get(rid: int):
    if rid not in store:
        raise HTTPException(404, "not found")
    return store[rid]
