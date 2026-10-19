# NEBIUS_NOTES.md — Smoke Test Results

*Placeholder. Run `python scripts/check_nebius.py` after setting credentials in `.env` to populate
this file with real results. The script overwrites this file on every run.*

> **Gate G3** requires the live smoke test to pass before this file contains real results.

## How to run

```bash
# 1. Copy .env.example to .env and fill in your credentials
cp .env.example .env
# (edit .env — NEVER commit it; it is in .gitignore)

# 2. Activate the virtualenv
source .venv/bin/activate

# 3. Basic smoke test (models + one completion)
python scripts/check_nebius.py

# 4. Test JSON mode support
python scripts/check_nebius.py --json

# 5. Record tool-calling capability (diagnostic only)
python scripts/check_nebius.py --tools

# 6. Test embeddings (requires NEBIUS_EMBEDDING_MODEL_ID set)
python scripts/check_nebius.py --embeddings
```

## Configuration (to be filled after G3)

| Key | Value |
|---|---|
| NEBIUS_BASE_URL | *(not yet run)* |
| NEBIUS_MODEL_ID | *(not yet run)* |
| API key | *(not yet run)* |

## Results

*(Not yet run — awaiting gate G3 approval and credentials)*
