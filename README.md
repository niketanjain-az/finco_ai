# Cortex — RAG Admin Panel (Demo)

A demoable, Django-template-based admin panel for a RAG-powered chatbot. Everything
runs on mock/seeded data so you can click through a realistic operator experience
with no external services, API keys, or real vector DB required.

## What's included

- **Overview** — fleet-level health: document counts, index health %, running/failed
  jobs, active pipeline config, latest audit events, per-directory summary cards.
- **Documents** — directory-wise document browser with filters (directory, status,
  filename search), per-document detail page, and a "Trigger Reindex" action that
  creates a real `IndexingJob` row.
- **Indexing Pipeline** — job list with filters (status, trigger) and a per-job detail
  page showing a stage-by-stage progress rail (Queued → Parsing/Extraction → Chunking
  → Embedding → Vector Upsert → Metadata Sync → Complete) plus a timestamped stage log.
- **Model Parameters** — form to configure LLM provider/model/temperature/top-p,
  embedder provider/model/dimensions/chunking, and vector store provider/index/
  similarity metric/top-k/retrieval mode/reranker. Persists to the DB and writes an
  audit log entry.
- **Vector DBs by Source** — per-connector cards (provider, endpoint, namespace,
  health) and a directory → vector store routing table, so different sources (e.g.
  Legal Contracts) can be pinned to an isolated index.
- **Audit & Logs** — filterable event log (category, level, free-text) for
  configuration changes, indexing actions, auth, queries, and system events, each
  linkable back to the originating job.
- Standard Django admin is also wired up at `/django-admin/` for raw data inspection.

## Stack

Python 3 + Django, server-rendered Django templates, SQLite (zero setup), no
JS framework — a handful of vanilla JS-free templates plus one custom CSS file
implementing the visual design (dark "control room" theme, amber signal accent,
Space Grotesk / IBM Plex Sans / IBM Plex Mono).

## Run it

```bash
python3 -m venv venv && source venv/bin/activate   # optional but recommended
pip install -r requirements.txt

python3 manage.py migrate
python3 manage.py seed_data        # populates directories, documents, jobs, logs
python3 manage.py runserver
```

Visit **http://127.0.0.1:8000/** and sign in with:

```
username: admin
password: admin12345
```

Re-seed at any time (wipes and regenerates demo data):

```bash
python3 manage.py seed_data --flush
```

## Notes for extending this into something real

- `panel/models.py` — swap `IndexingJob`/`JobStageLog` writes for whatever your real
  ingestion worker emits (e.g. Celery task events, a message queue consumer).
- `ModelConfig` is a single active-config row; in production you'd likely version
  configs and hot-swap them per environment rather than editing one row in place.
- `VectorDBConnection` health is currently a static field — wire it to real
  connectivity/heartbeat checks for a production dashboard.
- Auth is Django's built-in session auth for the demo; plug in SSO/RBAC as needed
  for a real admin surface.
