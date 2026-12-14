# CLAUDE.md

## What this is

A local, single-user RAG app. Documents are grouped into **boxes** (for example one per company).
Each box is searched on its own.
The UI and its messages call a box a **bottle**; code, API and database keep the name `box`. Embeddings come from Gemini; answers come from Gemini, OpenAI,
Anthropic or Ollama.

## Layout

- `backend/rag/`: Python package (FastAPI API, ingestion, retrieval, providers)
- `backend/tests/`: pytest suite
- `frontend/`: Vite + React + TypeScript + Tailwind UI
- `eval/`: retrieval evaluation questions and script
- `docs/PLANS.md`: plans and progress
- `storage/`: local data (boxes, vectors, registry). Git-ignored.

## Commands

Python 3.13 is required (`chromadb` does not install on 3.15). Run from the repo root.

```bash
# setup
python3.13 -m venv .venv
.venv/bin/pip install -e 'backend[dev]'
npm --prefix frontend install

# run (two terminals), then open http://127.0.0.1:5173
.venv/bin/python -m rag
npm --prefix frontend run dev

# test
.venv/bin/pytest backend                 # offline, no key needed
.venv/bin/pytest backend -m live         # calls Gemini with the key in .env
npm --prefix frontend test
npm --prefix frontend run build          # includes the type check
.venv/bin/python eval/run_eval.py        # retrieval quality, calls Gemini
```

## Rules

- Plan before large changes, and keep `docs/PLANS.md` current.
- Keep changes small and focused. Use type hints. No duplicated logic.
- Ask before adding a heavy dependency.
- Run the tests before calling work done. Report failures as they are.
- New behaviour gets a test. Offline tests must not need a key or the network.
- Never print, log or commit secrets (`.env`, API keys) or anything in `storage/`.
- Never let one query read more than one box.
- Don't hardcode model lists; fetch them from the provider.
- Commit or push only when asked.
