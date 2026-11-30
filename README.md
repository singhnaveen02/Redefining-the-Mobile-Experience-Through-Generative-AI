# SOCBIZ

A mobile-friendly personal assistant built with FastAPI, a free local Qwen language model, and persistent memory. Chat about your plans, save preferences, schedule reminders, or ask a question about an uploaded PDF and inspect the supporting pages.

## Run with Docker

From this repository, with Docker Compose installed:

```sh
docker compose up --build -d
docker compose logs -f app
```

Open **http://localhost:8000** when the application starts. The first run downloads CPU dependencies and the Qwen model (about 1 GB). The first PDF upload also downloads the MiniLM embedding model. No API key is required. The Compose stack includes FastAPI, PostgreSQL, Ollama, and a one-time model download. Named volumes retain memory and model files across restarts. Use `docker compose down` to stop it.

## Try a conversation

1. In **Assistant**, send `Remember that I prefer short focus sessions.`
2. Send `Add a task to review the design brief`, then `Plan my day around my preferences.`
3. Send `Remind me in 10 minutes to stretch.` Open **Planner** to see the scheduled time and mark the reminder complete. Due reminders appear in the app while the page is open and when you return.
4. In **Library**, upload the [sample studio handbook](examples/studio-handbook.pdf). Ask `How many pages can I print each month?` The answer is forty black-and-white pages. Expand the reference to inspect page 6.
5. Change the chat’s **Context** back to **Personal workspace** to resume planning.

## Run directly with Python

Use Python 3.12 and a running [Ollama](https://ollama.com/download) service. Pull the [Qwen2.5 1.5B model](https://ollama.com/library/qwen2.5:1.5b) once:

```sh
ollama pull qwen2.5:1.5b
python -m venv .venv
```

Activate the environment with `.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` on macOS or Linux. Then run:

```sh
python -m pip install -r requirements.txt
python -m uvicorn socbiz.main:app --host 127.0.0.1 --port 8000
```

The Python launch uses SQLite at `data/socbiz.db` by default. Copy `.env.example` to `.env` to configure a database or model. Restart the app after changing settings.

| Setting | Purpose |
| --- | --- |
| `DATABASE_URL` | PostgreSQL connection string, e.g. `postgresql+psycopg://user:password@localhost:5432/socbiz`. Create the database first. The app creates its tables on startup. |
| `OLLAMA_URL` | Ollama service address, default `http://127.0.0.1:11434`. |
| `OLLAMA_MODEL` | Installed tool-capable model tag, default `qwen2.5:1.5b`. |
| `ASSISTANT_MODE` | `ollama` for generative chat or `demo` for deterministic commands and extractive PDF answers. |
| `SOCBIZ_MODEL_PATH` | Optional local directory containing the same all-MiniLM-L6-v2 encoder for offline indexing. |

For a quick demo without Ollama, set `ASSISTANT_MODE=demo` in `.env`. Try `Add task: Review notes`, `Remember: I prefer short focus sessions`, `Remind me in 10 minutes to stretch`, and `Plan my day`. PDF retrieval uses real embeddings in both modes.

## How it works

- **Conversation and actions.** FastAPI sends recent conversation turns, active planner records, and the browser’s local time to Ollama. The model can request four validated tools to save a preference, add a task, set a reminder, or complete an item. Explicit commands use the same tools directly. The server parses reminder times from the user’s words. Tool writes and chat history commit together. Successful tool replies display the stored values.
- **Document answers.** The API extracts PDF text by page, splits longer pages into overlapping chunks, and stores normalized 384-dimensional Sentence Transformers vectors with their source text. For each question, FAISS ranks the selected document’s chunks by inner product. The model receives up to three passages above the relevance threshold, and the UI displays page-level evidence.
- **Persistence.** PostgreSQL or SQLite stores conversation turns, planner items, document chunks, and embeddings. For this single-user project, the retriever reconstructs a small FAISS index from stored vectors per question.
- **Scope.** The app shares one workspace and binds to loopback by default. Reminder delivery is in-app. PDF uploads support selectable text, up to 10 MB and 100 pages.

## Reproduce the retrieval result

```sh
python evaluate.py
python -m unittest discover -s tests -v
```

The included 12-page sample handbook scored **100% page Recall@5 on 12 labeled questions**. Each question has one relevant page. This small synthetic fixture checks the retrieval pipeline and does not establish accuracy on other documents or validate the accuracy of generated answers.

The evaluator runs the app’s PDF parser, encoder, and FAISS search against an isolated in-memory database. For each question it divides the number of relevant pages present among the first five retrieved chunks by the number of labeled relevant pages, then averages across questions. Evaluate another PDF with `python evaluate.py --pdf your.pdf --labels questions.json`. See the [label format](examples/questions.json).

Interactive API documentation is available at **http://localhost:8000/docs**.
