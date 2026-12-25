import subprocess

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

from .analyze import LLMError, analyze
from .index import index
from .ingest import ingest
from .retrieve import search

app = FastAPI(title="CodePilot AI")


class Repo(BaseModel):
    url: str = Field(
        pattern=r"^https://github\.com/[\w.-]+/[\w.-]+/?$",
        examples=["https://github.com/pallets/markupsafe"],
    )


class Review(BaseModel):
    query: str = Field(min_length=1, examples=["escape html characters"])
    k: int = Field(5, ge=1, le=10)


@app.post("/repos")
def add(repo: Repo):
    try:
        chunks = ingest(repo.url)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        raise HTTPException(400, "clone failed")
    return {"id": index(repo.url, chunks), "chunks": len(chunks)}


@app.get("/repos/{rid}/search")
def find(rid: str, q: str = Query(min_length=1), k: int = Query(5, ge=1, le=20)):
    try:
        return search(rid, q, k)
    except Exception as e:
        if type(e).__name__ in ("NotFoundError", "InvalidCollectionException"):
            raise HTTPException(404, "not found")
        raise


@app.post("/repos/{rid}/analyze")
def review(rid: str, body: Review):
    try:
        return analyze(rid, body.query, body.k)
    except LLMError as e:
        raise HTTPException(e.code, str(e))
    except Exception as e:
        if type(e).__name__ in ("NotFoundError", "InvalidCollectionException"):
            raise HTTPException(404, "not found")
        raise
