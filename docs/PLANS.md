# Plans

## Progress

- [x] 1. CLAUDE.md, this file, .gitignore
- [x] 2. Backend skeleton, venv, test harness
- [x] 3. Registry, store, loaders, chunking, ingest
- [x] 4. Gemini embedder and chat + live check
- [x] 5. OpenAI, Anthropic, Ollama adapters
- [x] 6. API and streaming
- [x] 7. UI
- [x] 8. Retrieval eval, README, remove old scripts

## Changes from the plan (2026-12-14)

- Default chat model is `gemini-3.5-flash-lite`: `gemini-3.8-flash` and `3.6-flash` were timing out.
- Gemini calls time out after 60 s of silence, and rate limits wait as long as Google asks.
- Changing a box's embedding model has no re-index button: delete the box and upload again.

## Results

- Retrieval eval on *Alice*: right passage in the top 6 for 15/15, first for 9/15.
- OpenAI, Anthropic and Ollama are tested against fakes only, not the real services.

## UI artwork

Originals are in `docs/art/`. The UI calls a box a **bottle** (code and API keep `box`).

- Fire in a box: loading animation and header logo.
- Vermillion bottle: bottle cards and chat header.
- Orc-lizard: empty chat and the "create a bottle" screen.

## Ideas for later

Local embedder, OCR for scanned PDFs, reranking, rewriting follow-up questions, login and hosting.

---

# Plan: flexible multi-box RAG with Gemini and a web UI

## Context

The current RAG is four scripts: one hardcoded book, Hugging Face embeddings, DeepSeek answers, a full database wipe on every rebuild, and the embedding class copied into three files. You now have a Gemini key (`GEMINI_API_KEY` in `.env`, which is git-ignored) and want:

- Gemini instead of DeepSeek/Hugging Face.
- A UI to pick a provider and model and supply its API key.
- Separate "boxes" for separate data sources (company A, company B).
- A `CLAUDE.md`, a saved plan in `docs/PLANS.md`, and tests to check the work as it goes.

Decided: FastAPI + React, local single user, providers Gemini, OpenAI, Anthropic and Ollama.

## Language: stay with Python

Python has the best libraries for parsing documents, vector stores and model SDKs. The slow parts are network calls to model APIs, so another language would not make it noticeably faster. TypeScript is used for the UI only.

**Environment problem to handle:** the default `python3` is 3.15 and `onnxruntime` (needed by `chromadb`) has no 3.15 build. The old pins (chromadb 0.5.0, numpy 1.26.4) are also too old. Use a `.venv` on Python 3.13, already installed at `/opt/homebrew/bin/python3.13`, with `chromadb>=1.5.9`.

**Drop LangChain** except `langchain-text-splitters`. Calling `chromadb` and the provider SDKs directly is less code and fewer version conflicts.

## Layout

```
CLAUDE.md
docs/PLANS.md
backend/
  pyproject.toml
  rag/
    config.py          settings, .env loading, defaults
    registry.py        SQLite: boxes, documents, file hashes, status
    store.py           Chroma, one collection per box
    loaders.py         md, txt, pdf, docx -> text (+ page numbers)
    chunking.py        ~1000 chars, 150 overlap, configurable per box
    ingest.py          add / update / delete a document
    pipeline.py        retrieve -> prompt -> stream answer + sources
    providers/         base.py, gemini.py, openai.py, anthropic.py, ollama.py
    api.py             FastAPI routes
  tests/
frontend/              Vite + React + TypeScript + Tailwind
eval/alice.jsonl       questions about the book with expected answers
```

## Design

**Boxes (data segregation)**
- Each box has its own Chroma collection and its own file folder under `storage/boxes/<id>/`.
- A chat is bound to exactly one box. No query path searches across boxes.
- Each box records its embedding model and vector size, so vectors from different models are never mixed. Changing the model means re-indexing that box.
- Deleting a box removes its collection, files and registry rows (the UI asks for confirmation).

**Ingestion**
- Incremental: a file's SHA-256 and stable chunk IDs mean unchanged files are skipped and a changed file replaces only its own chunks.
- Safe: new chunks are embedded first, and old ones are removed only after that succeeds.
- Batched, with retry and backoff for rate limits. Status and errors show per file.

**Embeddings (Gemini)**
- `gemini-embedding-2`, 768 dimensions, cosine distance.
- This model takes no `task_type`. The task goes in the text (`task: question answering | query: …` for questions, `title: … | text: …` for chunks).
- Each chunk is sent as its own content item, because a plain list may return one combined vector. A test checks N inputs give N vectors.

**Retrieval**
- Top 6 chunks, with no fixed 0.7 cutoff. The prompt tells the model to say when the context has no answer. An optional minimum score is a setting.

**Providers**
- One small interface: `list_models(key)` and `stream(model, system, messages, key)`.
- Model lists are fetched live from each provider, so no model ID goes stale in the code. The preferred Gemini default is `gemini-3.8-flash`, checked against the live list.
- Ollama needs no key and is reached on localhost.
- Embeddings sit behind their own interface so another embedder can be added later.

**API keys**
- Typed in the UI, kept in the browser tab's session only, sent in a request header. Never written to disk or logged.
- If `GEMINI_API_KEY` is in `.env`, the server uses it as the fallback and the UI shows "using key from .env" without revealing it.
- The server binds to `127.0.0.1` and accepts only local hosts and origins.

**UI** (dark, "archive vault" feel)
- Left: boxes as cards with file and chunk counts; create, rename, delete.
- Centre: streaming chat for the selected box, with clickable citations that open the source passage.
- Right: drag-and-drop upload with per-file progress.
- Top: provider and model picker, key field with a "test key" button.
- Each box has its own accent colour and name in the chat header, so you can see which company you are querying.
- Model output is rendered as markdown with raw HTML disabled.

**Not in this version:** login, hosting, OCR for scanned PDFs, cross-box search, reranking.

## `CLAUDE.md` contents

- What the project is, the layout, and the commands to set up, run and test.
- Plan before large changes and keep `docs/PLANS.md` current.
- Small, focused changes; type hints; no duplicated logic; ask before adding heavy dependencies.
- Run the tests before calling work done, and report failures as they are.
- Never print, log or commit secrets or anything in `storage/`.
- Never let a query cross boxes.
- Commit or push only when asked.

## Build order

Work on a new branch, `feature/flexible-rag`.

1. `CLAUDE.md`, `docs/PLANS.md` (this plan with a progress checklist), `.gitignore` additions (`.venv`, `storage/`, `node_modules/`, `dist/`).
2. Backend skeleton, venv, test harness with fake embedder and fake LLM.
3. Registry, store, loaders, chunking, incremental ingest, with tests.
4. Gemini embedder and chat, then one live check with your key.
5. OpenAI, Anthropic and Ollama adapters.
6. API routes and streaming.
7. UI.
8. Retrieval eval, README rewrite, and removal of the old `create_database.py`, `query_data.py`, `compare_embeddings.py`, `inspect_chroma.py` and `requirements.txt` (still in git history).

Tests are run after each step, and the checklist is updated.

## Verification

- **Offline tests (`pytest`, no key, no network):** chunking and loaders; re-ingest skips unchanged files; a failed embedding keeps the old data; box A's content never appears in box B's results; box deletion leaves nothing behind; API routes; a submitted key never appears in logs or responses.
- **Live tests (`pytest -m live`, opt-in):** Gemini embedding count and size, model listing, one streamed answer.
- **Retrieval eval:** 15 questions on *Alice in Wonderland*, reporting how often the right passage is in the top 6.
- **Frontend:** type check, build, and `vitest` for key handling and box switching.
- **End to end:** run both servers, create two boxes with different files, ask each about the other's content, and confirm neither answers from it. I'll check the UI in a browser if one is available, and say so if not.
- OpenAI, Anthropic and Ollama are tested against mocks. They get a live check only if you supply a key or have Ollama running.

## One thing to know before loading company data

Every chunk and question is sent to Google for embedding, and answers go to whichever provider you pick. On Gemini's free tier, Google may use submitted content to improve its products. Use a paid-tier key for real company documents, or test with non-sensitive files. A local embedder can be added later if data must stay on your machine.
