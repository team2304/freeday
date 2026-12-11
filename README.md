# FreeDay

Shipment document and demurrage tracker. See `docs/SPEC.md`.

## Run locally (PowerShell, from the repository root)

```
npm --prefix frontend install
uv run --directory backend python -m uvicorn app.main:app --reload
npm --prefix frontend run dev
```

Python tools are run as `python -m <tool>`: Windows Smart App Control can block the
unsigned `.exe` launchers that uv generates.
