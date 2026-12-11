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
