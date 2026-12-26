# TIKTIKI: a multi-bottle RAG

Ask questions about your own documents. Files are grouped into **bottles** (one per company, client, or project), and a question is only ever answered from the bottle you are in. (The code calls them boxes.)

- Supports `.md`, `.txt`, `.pdf`, `.docx`, `.csv`, and `.xlsx` uploads (generic schema-independent tabular parsing with multi-worksheet & Unicode support; unchanged files are skipped via SHA-256).
- Answers stream with numbered citations.
- Supports Gemini, OpenAI, Anthropic, or local Ollama answer models, with Gemini embeddings (`gemini-embedding-2`).
- Includes interactive Swagger UI (**TIKTIKI**) at `/docs`.

---

## Setup

Requires Python 3.11–3.14, Node 22+, and a `GEMINI_API_KEY`.

```bash
cd ~/Documents/voicenest/RAG
python3 -m venv .venv
source .venv/bin/activate
pip install -e 'backend[dev]'
npm --prefix frontend install
echo 'GEMINI_API_KEY=your-key' > .env
```

---

## Run (Port `8090`)

Port `8090` avoids VoiceNest's backend (`8000`) and the MiniSIPServer web page (`8080`). If you change it with `RAG_PORT` in `RAG/.env`, set the same port in `RAG_BASE_URL` in VoiceNest's `.env`.

```bash
cd ~/Documents/voicenest/RAG
source .venv/bin/activate
.venv/bin/python -m rag
```

- **Web UI (Local):** `http://127.0.0.1:8090`
- **Swagger UI (Local):** `http://127.0.0.1:8090/docs`
- **Health Check:** `curl http://127.0.0.1:8090/api/health`

*(Optional trusted LAN access: set `RAG_HOST=0.0.0.0` and `RAG_ALLOWED_HOSTS=<YOUR_LAN_IP>,0.0.0.0` in `RAG/.env`, and allow port `8090/tcp` in `ufw`: `sudo ufw allow 8090/tcp`. Only do this on a trusted network because RAG has no login.)*

While developing the frontend UI, run `.venv/bin/python -m rag` and `npm --prefix frontend run dev` in two terminals and open `http://127.0.0.1:5173`.

---

## Quick API Examples (Swagger & `curl`)

- Get your `company_id` values from `GET /api/boxes`.

```bash
# 1. Health check
curl http://127.0.0.1:8090/api/health

# 2. List bottles (get company_id values)
curl http://127.0.0.1:8090/api/boxes

# 3. Retrieve context (JSON)
curl -X POST http://127.0.0.1:8090/api/retrieve \
  -H "Content-Type: application/json" \
  -d '{
    "company_id": "<YOUR_COMPANY_ID>",
    "query": "Do you offer any special discounts on Samsung Galaxy S24?",
    "language": "en",
    "top_k": 3
  }'
```

*(In Swagger UI at `http://127.0.0.1:8090/docs`, use **`POST /api/retrieve`** and paste the JSON body above.)*

---

## Settings

Optional environment variables in `RAG/.env`:

| Variable | Default | Meaning |
|---|---|---|
| `GEMINI_API_KEY` | none | Used for embeddings and Gemini answers if the UI sends no key |
| `RAG_STORAGE_DIR` | `./storage` | Where bottles, files, and vectors are kept |
| `RAG_TOP_K` | `6` | Passages sent to the model |
| `RAG_MIN_SCORE` | none | Drop passages below this cosine similarity |
| `RAG_HOST` | `127.0.0.1` | Backend bind host (set `0.0.0.0` in `.env` for trusted LAN access) |
| `RAG_PORT` | `8090` | Backend HTTP port |
| `RAG_ALLOWED_HOSTS` | none | Comma-separated extra hosts allowed by `TrustedHostMiddleware` & CORS origin check |
| `OLLAMA_HOST` | `http://127.0.0.1:11434` | Ollama address |

---

## Tests

```bash
cd ~/Documents/voicenest/RAG/backend
../.venv/bin/pytest -q               # offline unit & API tests
../.venv/bin/pytest -m live          # real Gemini API calls
npm --prefix ../frontend test
../.venv/bin/python ../eval/run_eval.py
```
