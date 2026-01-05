# FinAgent

Minimal FastAPI + single-page UI scaffold.

## Setup

```bash
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

Create `.env` from `.env.example` and set `OPENAI_API_KEY`.

## Run

```bash
uvicorn src.app.main:app --reload
```

Open http://127.0.0.1:8000

## Notes

Runtime data is stored in `data/` and is ignored by git.
