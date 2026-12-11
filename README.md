# P-id — P&ID to Intelligent Instrument Index

FastAPI backend for extracting instruments from P&ID drawings into an 86-column Instrument Index.

## Run (Codespaces / devcontainer)

Dependencies install automatically on container creation.

```bash
python -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload
```

Open the forwarded port and add `/docs`.

## Configuration profiles

Set `APP_ENV` to `development` (default), `testing` or `production`.
Copy `.env.example` to `.env` to override values locally.
`production` refuses to start without `DATABASE_URL`.

## Tests

```bash
APP_ENV=testing python -m pytest -q
```

## Layout

| Path | Purpose |
|---|---|
| `backend/app/contracts/` | Shared message contracts: task/response envelopes, issues, audit events, field dispositions |
| `backend/app/workflow/` | Agent 1 job state machine |
| `backend/app/reference/` | Controlled reference data: 86-column mapping register (all attributes TBD until approved), function codes, project prefixes |
| `backend/app/engineering/` | Agent 3 deterministic rules: tag parser |
| `backend/app/agents/pid_intelligence/` | Agent 2: bubble detection and local OCR |
| `tools/` | Developer tools, e.g. bubble agreement scoring |

## Client data

Drawings, client indexes and standards PDFs never go into Git. Put them in `data/` (ignored).

## Score bubble reading against a reference index

```bash
python -m tools.score_bubbles data/pilot/<drawing>.pdf data/pilot/<index>.xlsx <P&ID No> --reference-status "UNVERIFIED DRAFT"
```

Use `--reference-status VERIFIED` only when an engineer has reviewed the reference rows.

## End-to-end draft run on one P&ID

```bash
python -m tools.run_pid data/pilot/<drawing>.pdf data/pilot/<out>.xlsx
```

Produces a DRAFT 86-column workbook with sheets: Instrument Index, Dispositions, Lineage, QA Issues, Manifest.
Only columns with an approved mapping are filled; every other cell is UNKNOWN.
