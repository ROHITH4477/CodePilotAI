import subprocess

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

from .analyze import LLMError, analyze
from .github import LINK, GitHubError
from .github import review as review_change
from .index import db, index
from .ingest import ingest
from .retrieve import search
from .sandbox import SandboxError, verify

app = FastAPI(title="CodePilot AI")


class Repo(BaseModel):
    url: str = Field(
        pattern=r"^https://github\.com/[\w.-]+/[\w.-]+/?$",
        examples=["https://github.com/pallets/markupsafe"],
    )


class Review(BaseModel):
    query: str = Field(min_length=1, examples=["escape html characters"])
    k: int = Field(5, ge=1, le=10)


class Fix(BaseModel):
    file: str
    name: str
    line: int = Field(ge=1)
    issue: str
    old: str = Field(min_length=1)
    new: str


class Change(BaseModel):
    url: str = Field(pattern=LINK, examples=["https://github.com/owner/repo/pull/1"])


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


@app.post("/repos/{rid}/verify")
def check_fix(rid: str, fix: Fix):
    try:
        url = (db.get_collection(rid).metadata or {}).get("url")
    except Exception as e:
        if type(e).__name__ in ("NotFoundError", "InvalidCollectionException"):
            raise HTTPException(404, "not found")
        raise
    if not url:
        raise HTTPException(409, "old index, run POST /repos again")
    try:
        return verify(url, **fix.model_dump())
    except (LLMError, SandboxError) as e:
        raise HTTPException(e.code, str(e))


@app.post("/review")
def check_change(change: Change):
    try:
        return review_change(change.url)
    except (LLMError, GitHubError) as e:
        raise HTTPException(e.code, str(e))
