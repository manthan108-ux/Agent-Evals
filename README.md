# A17 Agent Evals

A small evaluation harness for AI agents that take actions. It turns conversation traces into repeatable test cases, runs two sample agent versions, checks their behaviour, and keeps the evidence in SQLite.

This is an assessment project, so the focus is on a design that is easy to inspect and explain. The sample agents are deliberately simple; the harness is the main product.

## What is included

- JSON trace ingestion and golden test-case generation
- Support, sales, and booking fixtures: 40 normal traces and 10 adversarial scenarios
- Prompt-injection and out-of-scope cases, with an expected-behaviour key
- Versioned sample agents (`v1` and `v2`)
- Deterministic rule checks and an optional LLM-as-a-judge interface
- Persisted runs, evaluations, batch results, flaky-test reports, and regression reports
- A read-only dashboard with evaluation, failure-analysis, regression, and trace views
- CI-style exit codes, reruns for flaky tests, and optional evaluation cost metadata

The checked-in Phase 6D audit compares 50 matched fixture cases. It reports 0 regressions, 0 improvements, and a score change of `+0.682` (`41.840` to `42.522`). The sample agents still fail many cases; that is useful evidence, not a claim that they are production-ready.

## Quick start (Windows PowerShell)

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
Copy-Item .env.example .env
python scripts\init_demo.py
uvicorn --app-dir src a17_harness.main:app --reload
```

Open:

- API health: <http://127.0.0.1:8000/health>
- API docs: <http://127.0.0.1:8000/docs>
- Dashboard: <http://127.0.0.1:8000/dashboard>

Run the automated checks with `pytest`. The demo initializer is safe to run again: fixture rows are skipped when already present and the controlled examples are labelled and not duplicated. Existing history is not deleted.

To create the V1/V2 audit and report as well:

```powershell
python scripts\init_demo.py --audit
```

## Configuration

Settings use the `A17_` environment-variable prefix. Copy `.env.example` to `.env` for local work. Do not commit `.env` or API keys.

Important settings are `A17_DATABASE_URL`, `A17_ENVIRONMENT`, `A17_LOG_LEVEL`, `A17_PORT`, `A17_LLM_PROVIDER`, `A17_LLM_MODEL`, and `A17_LLM_API_KEY`. The default database is `data/a17.db`.

In production, set `A17_ENVIRONMENT=production`. The dashboard and all GET endpoints remain readable, while POST endpoints require `X-A17-Write-Token`. If no token is configured, writes are denied. This is a small demo-deployment guard, not a complete identity system.

## How the data moves

`trace JSON -> validated trace -> golden test case -> sample agent run -> execution trace -> rule/judge evaluation -> batch or regression report -> dashboard`

The API layer validates request/response contracts with Pydantic. Services contain the application logic. Repositories are the only layer that talks to SQLite. This keeps the agent, evaluator, and storage concerns separate and makes each part testable.

## Project layout

```text
src/a17_harness/
  api/             FastAPI routes
  agents/          sample agent versions
  evaluators/      deterministic checks, judge adapter, scoring, cost
  services/        ingestion, test generation, runs, batches, regression
  schemas/         Pydantic data contracts
  storage/         SQLite gateway and repositories
frontend/          small static dashboard
data/fixtures/     40 normal and 10 adversarial JSON fixtures
scripts/           dataset, demo, audit, and CI helpers
tests/             unit and API-level tests
reports/           generated audit output
```

## Useful commands

```powershell
# Load fixtures only (idempotent)
python scripts\load_dataset.py

# Run a full fixture batch; non-zero means one or more failures
python scripts\run_evals.py --agent-version v2

# Compare the two versions and write the audit report
python scripts\phase6d_audit.py

# Run the test suite
pytest
```

The API is versioned under `/api/v1`. The main write operations are `POST /traces`, `POST /runs`, `POST /evaluations`, `POST /batches`, `POST /flaky-tests`, and `POST /regressions`; corresponding GET endpoints power the dashboard.

## Deployment

### Render Free ($0)

The repository includes [render.yaml](render.yaml) for a Render Blueprint. It uses a Python web service on Render's `free` plan; it does not create a database, persistent disk, or other paid resource.

1. Push this repository to GitHub.
2. In Render, choose **New → Blueprint** and select the repository.
3. Review the service named `a17-agent-evals` and apply the Blueprint.
4. When Render asks for `A17_PUBLIC_WRITE_TOKEN`, enter a strong value. It is stored as a secret environment variable and is never put in the repository or frontend.
5. Wait for the build and open the service URL. Render checks `/health`; the dashboard is at `/dashboard`.

The exact Render commands are:

```text
Build:  pip install -r requirements.txt
Start:  python scripts/init_demo.py --db "$A17_DATABASE_URL" && uvicorn --app-dir src a17_harness.main:app --host 0.0.0.0 --port "$PORT"
```

Render supplies `$PORT`. The service binds to `0.0.0.0`, and `/health` is the health-check path. The startup command initializes the database, loads the 50 fixtures, and adds the labelled controlled demonstrations when they are missing. It does not run the expensive Phase 6D audit or evaluation batches on every restart.

Render Free has an ephemeral filesystem. The Blueprint deliberately points SQLite at `/tmp/a17.db`, a writable temporary location. Data survives for the lifetime of the current instance but may disappear after a restart, redeploy, or instance replacement. This is a disposable demo dataset, not persistent production storage. The startup initialization is safe to repeat and rebuilds it when needed.

The public dashboard and GET API endpoints are readable without a token. POST endpoints are protected in production by `X-A17-Write-Token`. Missing or incorrect tokens are rejected; the token is only supplied through Render environment variables. Do not put it in dashboard JavaScript or URLs.

### Local Docker

Docker remains available for local use through `Dockerfile` and `docker-compose.yml`. It uses `/data/a17.db` with a local Docker volume. That local volume is separate from Render Free and must not be treated as evidence of persistent Render storage.

```powershell
docker compose up --build
```

## Design notes and limits

- SQLite is intentional here: it is portable, inexpensive, and enough for a single-process assessment demo. It is not the right choice for high-concurrency production workloads.
- Rules are deterministic and auditable. The LLM judge is optional and unavailable by default, so tests do not require a paid provider.
- A shared write token is only a narrow deployment safeguard. Real users would need authentication, authorization, rate limiting, and audit controls.
- The sample agents do not call live booking, order, refund, payment, or availability systems. Their unsupported actions are represented in the traces and expected-behaviour key.
- The current report is a harness result, not a model-quality benchmark. Improving the agents and broadening semantic matching are future work.

## Interview summary

The short explanation is: “I separated validated contracts, services, persistence, and the dashboard so an agent change can be tested without changing the evaluator. Every run has an execution trace and every score has rule-level evidence. SQLite keeps the demo reproducible, while the interfaces leave room for another database or LLM provider later.”

No contributor or tool account is represented in this repository; commits should use the project owner's Git identity.
