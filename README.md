# TIKTIKI: a multi-bottle RAG

Ask questions about your own documents. Files are grouped into **bottles** (one per company, client or
project), and a question is only ever answered from the bottle you are in. (The code calls them boxes.)

- Upload `.md`, `.txt`, `.pdf` and `.docx` files. Unchanged files are skipped on re-upload.
- Answers stream in with numbered citations you can open.
- Answer models: Gemini, OpenAI, Anthropic or a local Ollama.
- Embeddings: Gemini (`gemini-embedding-2`).

## Setup

You need Python 3.11–3.14 (3.15 does not work yet), Node 22+, and a Gemini API key.

```bash
python3.13 -m venv .venv
.venv/bin/pip install -e 'backend[dev]'
npm --prefix frontend install
echo 'GEMINI_API_KEY=your-key' > .env    # or type the key into the UI
```

## Run

```bash
npm --prefix frontend run build
.venv/bin/python -m rag          # open http://127.0.0.1:8000
```

While working on the UI, run `.venv/bin/python -m rag` and `npm --prefix frontend run dev` in two
terminals and open http://127.0.0.1:5173.

Create a bottle, drop files into it, then ask. To try it, upload `data/books/alice_in_wonderland.md`.

## Settings

Optional, in `.env` or the environment:

| Variable | Default | Meaning |
|---|---|---|
| `GEMINI_API_KEY` | none | Used for embeddings and Gemini answers if the UI sends no key |
| `RAG_STORAGE_DIR` | `./storage` | Where bottles, files and vectors are kept |
| `RAG_TOP_K` | `6` | Passages sent to the model |
| `RAG_MIN_SCORE` | none | Drop passages below this cosine similarity |
| `RAG_PORT` | `8000` | Backend port |
| `OLLAMA_HOST` | `http://127.0.0.1:11434` | Ollama address |

## Privacy and limits

- This is a single-user app with **no login**. It listens on `127.0.0.1` only; do not expose it.
- Keys typed in the UI stay in that browser tab and are not saved by the server.
- Document text and questions are sent to Google for embedding, and to whichever provider answers.
  On Gemini's free tier Google may use this content to improve its products, so use a paid key for
  confidential documents.
- The free tier embeds about 100 chunks per minute, so large files take a while (a 170 KB book took
  about 3 minutes).
- Scanned PDFs (images of text) are not supported.

## Tests

```bash
.venv/bin/pytest backend            # offline
.venv/bin/pytest backend -m live    # real Gemini calls
npm --prefix frontend test
.venv/bin/python eval/run_eval.py   # retrieval quality on the sample book
```

Plans and progress are in [docs/PLANS.md](docs/PLANS.md). To contribute, see
[Contributions.md](Contributions.md).
