import os
import re
import subprocess
import tempfile

import httpx

from .analyze import ask, build, check
from .ingest import scan
from .retrieve import graph, is_test

API = "https://api.github.com/repos"
LINK = r"^https://github\.com/([\w.-]+/[\w.-]+)/(pull/\d+|commit/[0-9a-fA-F]{7,40})/?$"
MAX = 8


class GitHubError(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code = code


def get(path, **params):
    head = {"Accept": "application/vnd.github+json"}
    if token := os.getenv("GITHUB_TOKEN"):
        head["Authorization"] = f"Bearer {token}"
    try:
        res = httpx.get(f"{API}/{path}", headers=head, params=params, timeout=30, follow_redirects=True)
    except httpx.HTTPError:
        raise GitHubError(502, "could not reach GitHub")
    if res.status_code == 404:
        raise GitHubError(404, "pull request or commit not found")
    if res.status_code in (403, 429):
        raise GitHubError(429, "GitHub rate limit hit, set GITHUB_TOKEN or wait")
    if res.is_error:
        raise GitHubError(502, f"GitHub returned {res.status_code}")
    return res.json()


def changed(diff):
    lines, num = set(), 0
    for row in diff.split("\n"):
        if m := re.match(r"@@ -\S+ \+(\d+)", row):
            num = int(m[1])
        elif row.startswith("+"):
            lines.add(num)
            num += 1
        elif row.startswith("-"):
            lines.add(num)
        elif not row.startswith("\\"):
            num += 1
    return lines


def fetch(repo, ref):
    kind, num = ref.split("/")
    if kind == "pull":
        files = []
        for page in range(1, 4):
            part = get(f"{repo}/pulls/{num}/files", per_page=100, page=page)
            files += part
            if len(part) < 100:
                break
        target = f"pull/{num}/head"
    else:
        data = get(f"{repo}/commits/{num}")
        files, target = data["files"], data["sha"]
    diffs = {
        f["filename"]: changed(f["patch"])
        for f in files
        if f["filename"].endswith(".py") and f["status"] != "removed" and "patch" in f
    }
    return diffs, target


def checkout(repo, target, folder):
    try:
        for args in (
            ["init", "-q"],
            ["fetch", "-q", "--depth", "1", f"https://github.com/{repo}", target],
            ["checkout", "-q", "FETCH_HEAD"],
        ):
            subprocess.run(["git", "-C", folder, *args], check=True, capture_output=True, timeout=120)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        raise GitHubError(400, "could not download the code")


def pick(chunks, diffs):
    metas = {f"{c['file']}:{c['start']}:{c['name']}": {**c, "calls": " ".join(c["calls"])} for c in chunks}
    out, back = graph(metas)
    return [
        {
            **m,
            "calls": [metas[j] for j in sorted(out[i])[:5]],
            "called_by": [metas[j] for j in sorted(back[i])[:5]],
        }
        for i, m in metas.items()
        if m["kind"] == "function"
        and not is_test(m["file"])
        and diffs.get(m["file"], set()) & set(range(m["start"], m["end"] + 1))
    ]


def review(url):
    repo, ref = re.match(LINK, url).groups()
    diffs, target = fetch(repo, ref)
    if not diffs:
        return {"reviewed": [], "skipped": 0, "issues": [], "rejected": 0}
    with tempfile.TemporaryDirectory() as d:
        checkout(repo, target, d)
        hits = pick(scan(d), diffs)
    targets, text = build(hits[:MAX])
    issues, rejected = check(ask(text), targets) if targets else ([], 0)
    return {
        "reviewed": [f"{t['file']}:{t['name']}" for t in targets.values()],
        "skipped": max(0, len(hits) - MAX),
        "issues": issues,
        "rejected": rejected,
    }
