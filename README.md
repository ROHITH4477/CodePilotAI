# CodePilot AI

Finds bugs in Python repositories, suggests fixes and checks them by running generated tests in a Docker sandbox.

## How it works

```mermaid
flowchart LR
    A[GitHub repo] --> B[AST parsing] --> C[ChromaDB embeddings]
    C --> D[Retrieval + call graph] --> E[LLM review]
    E --> F[Generated tests in Docker]
```

A fix is marked **verified** when the generated test fails on the original code and passes on the patched code.

## Setup

Requires Python, Git, Docker and a Gemini API key (or another OpenAI-compatible API).

```
pip install -r requirements.txt
docker build -t codepilot-sandbox -f Dockerfile.sandbox .
```

Create a `.env` file:

```
LLM_API_KEY=your_key
GITHUB_TOKEN=optional
```

`LLM_MODEL` and `LLM_BASE_URL` can override the defaults.

```
uvicorn app.main:app
```

Open http://127.0.0.1:8000/docs.

## API

| Endpoint | Purpose |
|---|---|
| `POST /repos` | Clone, parse and index a repository |
| `GET /repos/{rid}/search` | Semantic code search with related functions |
| `POST /repos/{rid}/analyze` | Find bugs and suggest fixes |
| `POST /repos/{rid}/verify` | Test a suggested fix in the sandbox |
| `POST /review` | Review a GitHub pull request or commit |

## Evaluation

A hand-written benchmark of 30 small cases (10 simple bugs, 10 cross-function bugs, 10 correct functions), run with and without call-graph context. Model: `gemini-3.5-flash-lite`.

| Measure | With dependencies | Without |
|---|---|---|
| Simple bugs found | 9/10 | 6/10 |
| Cross-function bugs found | 8/10 | 2/10 |
| Simple bugs fixed | 8/10 | 6/10 |
| Cross-function bugs fixed | 8/10 | 1/10 |
| False alarms on correct code | 2/10 | 1/10 |

The verifier marked 17 of 19 suggested fixes as verified. One of those 17 failed the hidden test.

Run it with `python -m eval.run`.

## Limitations

- Python only.
- The call graph matches names, so some calls are missed or linked wrongly.
- The benchmark is small, single-file and from one run. It measures call-graph context, not embedding search, and does not show accuracy on real repositories.
- A verified fix is only as good as the generated test.
- The API has no authentication, so run it locally only.
