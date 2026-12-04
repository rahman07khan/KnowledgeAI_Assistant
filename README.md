# RAG Application V2 — Developer Guide

Version 2.0.0 | Local development | Python 3.11+ recommended

This guide describes the current repository implementation, not a production-certified deployment. The application supports department-scoped document Q&A and general Gemini chat, with persistent conversations.

## 1. Architecture and setup

```text
Streamlit -> FastAPI -> PostgreSQL + pgvector
                 |           ^
                 v           |
              RabbitMQ -> Celery -> LangChain / Gemini
                 FastAPI -> LangChain / Gemini (chat)
```

FastAPI and Celery share a local upload directory. RabbitMQ transports document IDs, not file contents. PostgreSQL stores application records and vectors; Gemini performs embedding and generation.

From the repository root, on Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Put the generated secret and your Google AI Studio key in `.env`. Verify both model IDs and free-tier availability with your account. Do not commit credentials.

```dotenv
DATABASE_URL=postgresql+asyncpg://rag:rag@localhost:5432/rag_database
SYNC_DATABASE_URL=postgresql+psycopg://rag:rag@localhost:5432/rag_database
BROKER_URL=amqp://rag:rag@localhost:5672//
JWT_SECRET=replace-with-generated-secret
GOOGLE_API_KEY=
EMBEDDING_MODEL=models/gemini-embedding-001
GENERATION_MODEL=gemini-3.5-flash-lite
STORAGE_DIR=./uploads
API_URL=http://localhost:8000
```

Both database URLs must target the same database. For your own PostgreSQL server, replace both URLs and ensure pgvector is installed and schema creation is permitted. Use `docker compose up -d rabbitmq` instead of starting local PostgreSQL. Otherwise:

```bash
docker compose up -d
alembic upgrade head
python -m app.bootstrap admin admin@example.com
```

Bootstrap prompts for a password (minimum 10 characters). Start the three application processes in separate activated terminals from the repository root, as described below. Use the same absolute STORAGE_DIR for API and worker if their working directories differ.

## 2. Frontend — Streamlit

**Source:** `ui/main.py`.

```bash
python -m streamlit run ui/main.py
```

Open http://localhost:8501. The UI uses Python requests to call FastAPI, with a 120-second timeout. It reads API_URL from the process environment (default localhost:8000); set it in the shell if changing the address.

- Sign up creates an employee; sign in stores the JWT in Streamlit session state.
- The sidebar shows the current role and permitted navigation. Logout clears session state. A 401 with a stored token also clears the session.
- Admin: Users, Departments, Documents and Chat. Managers: Departments, Documents and Chat. Employees: Chat.
- Users screen lets admins change roles and grant/revoke department membership.
- Documents screen supports uploads, status refresh and retries for pending/failed documents.
- Chat screen creates and selects conversations, displays saved messages and retrieved sources, and submits new questions.

The frontend does not directly access the database. UI visibility is not a security boundary; backend checks enforce access. Chat history survives login changes because it is stored in PostgreSQL, but the JWT itself is only held in session state.

## 3. Backend — FastAPI

**Sources:** `app/main.py`, `app/security.py`, `app/db.py`, `app/config.py`, `app/bootstrap.py`.

```bash
uvicorn app.main:app --reload
```

Swagger: http://localhost:8000/docs. Health: http://localhost:8000/health (runs SELECT 1, not a full broker/model health check).

Async SQLAlchemy sessions are injected through `db()`. Password hashing and verification, local file operations and task publication are offloaded to threads where implemented. Pydantic validates request bodies. JWT uses HS256, user ID as subject and a 60-minute expiration. Passwords use pwdlib's recommended hash (Argon2). The actor dependency loads the current user and role from PostgreSQL; department membership is checked on protected operations.

| Method | Route | Purpose |
|---|---|---|
| GET | /health | Database connectivity |
| POST | /auth/signup | Register employee |
| POST | /auth/login | Return bearer token |
| GET | /auth/me | Current user and role |
| GET | /users | Admin user listing |
| PUT | /users/{uid}/role | Admin role change |
| GET, POST | /departments | List accessible / create departments |
| POST | /memberships | Admin grant access |
| DELETE | /memberships/{uid}/{dept} | Admin revoke access |
| POST | /documents/upload | Multipart upload, HTTP 202 |
| GET | /documents?dept_id=ID | List document status |
| POST | /documents/{doc_id}/retry | Requeue pending/failed document |
| GET, POST | /chats | List own / create conversation |
| GET, POST | /chats/{pid}/messages | Read history / ask question |

Example login body: `{"username":"admin","password":"your-password"}`. Use returned access_token as `Authorization: Bearer TOKEN`. Admins have global department access; managers and employees require membership. Admins and managers may create departments and upload; the creator receives membership. Only admins manage roles and memberships; an admin cannot change their own role. Employees cannot upload, although the document-list API allows members to view status. Chat access requires ownership and, for RAG, current department access.

## 4. RabbitMQ and Celery

**Sources:** `compose.yaml`, `app/worker.py`, upload/retry routes in `app/main.py`.

```bash
docker compose up -d rabbitmq
celery -A app.worker.celery worker --loglevel=INFO --pool=solo
```

RabbitMQ AMQP port: 5672. Management UI: http://localhost:15672 (local dummy login rag/rag). Celery uses the configured BROKER_URL; the code does not define a custom exchange or queue. The solo pool is intended for Windows local development; Celery's Windows support is limited. Linux/WSL is preferable for worker concurrency.

1. API commits a document record and publishes `ingest.delay(document_id)`.
2. RabbitMQ delivers the task to a worker.
3. Worker opens a synchronous database transaction and locks the document row. Missing or completed documents are skipped.
4. Worker reads the local file, extracts chunks, embeds batches of 32, checks vector count and 3072 dimensions, replaces existing chunks, and commits completed status.
5. On failure, it logs the exception and updates status in a separate transaction. Automatic retries occur after 30, 60 and 120 seconds (three retries after the initial attempt). Final failure sets failed status.

Late acknowledgments, rejection on worker loss and prefetch multiplier 1 are configured. Task results are ignored; the database is the status source. The row lock protects against duplicate processing but is held during model calls. Processing status is not independently committed, so it may not be visible while ingestion runs. Database commit and broker publication are not atomic; manual retry is the recovery path for pending/failed records. No dedicated dead-letter queue or result backend is configured.

## 5. LangChain and Gemini

**Source:** `app/rag.py`; orchestration in `app/worker.py` and `app/main.py`.

| Function | Responsibility |
|---|---|
| embeddings() | GoogleGenerativeAIEmbeddings using configured model/key |
| llm() | ChatGoogleGenerativeAI using configured generation model/key, temperature 0 |
| chunks(path) | PyPDF extraction or UTF-8 TXT reading, followed by recursive character splitting |
| prompt(question, history, evidence, mode) | Build system and human messages for generation |

Chunk size is 1000 characters with 150-character overlap. Splitting happens per PDF page; metadata contains a one-based page number (TXT uses page 1). Empty chunks are skipped. The embedding model converts chunk text and search queries into vectors; the generation model rewrites follow-up questions and generates answers. Retrieval is implemented directly with SQLAlchemy and pgvector, not a LangChain vector-store retriever. No agents or LangChain memory store are used. No OCR is implemented. Model availability and quota are not verified; no paid fallback is configured.

## 6. Document upload and ingestion

**Sources:** `app/main.py`, `app/worker.py`, `app/rag.py`, `app/models.py`.

```text
Upload -> validate role/department/file -> save local file
       -> commit document row -> publish task -> extract text
       -> split -> embed -> store chunks -> completed
```

Upload `POST /documents/upload` as multipart form with `dept_id` and `file`. Only PDF and UTF-8 TXT are accepted. Default limit is 20 MiB; empty files are rejected. PDF header is checked, but this is not full malware or PDF validation. Files receive UUID-based names with the original extension, while original filename and storage key are saved separately. The API returns document ID and status. A successful submission does not mean embeddings are ready.

| Status | Meaning |
|---|---|
| pending | Awaiting processing or retry; may also be actively processing |
| processing | Assigned inside worker transaction, not reliably visible externally |
| completed | Chunks and vectors committed; eligible for retrieval |
| failed | Broker submission failed or worker retries exhausted |

List status with GET /documents?dept_id=ID. Retry with POST /documents/{doc_id}/retry. Local originals remain on disk after ingestion; there is no object storage, automatic cleanup or document deletion endpoint. A failed database insert removes the newly written file where the exception handler runs.

## 7. Chat and retrieval

**Sources:** `app/main.py`, `app/rag.py`, `ui/main.py`.

Create a conversation using POST /chats, e.g. `{"title":"HR policies","mode":"rag","dept_id":1}` or `{"title":"General chat","mode":"general"}`. Send `{"question":"What is the leave policy?"}` to POST /chats/{pid}/messages. Retrieve saved messages using GET on the same path.

RAG mode checks conversation ownership and department membership, loads the latest six question-answer pairs in chronological order, and rewrites the question into a standalone query when history exists. It embeds that query and searches only completed documents belonging to the selected department. Exact cosine distance is ordered ascending; similarity is 1 minus distance. Default minimum similarity is 0.45, and at most five chunks are retrieved. The original question, history and numbered evidence are passed to Gemini. If no evidence qualifies, the API returns `The answer is not available in the document.` without the final generation call. The prompt also instructs Gemini to use evidence only.

General mode bypasses embedding and retrieval, using recent history and the generation model directly. Both modes persist the question, response and sources after successful processing. Sources contain candidate number, filename, page and rounded similarity score; they are not verified sentence-level citations. Model errors return HTTP 503. The retrieval threshold is not calibrated and prompts do not guarantee protection against hallucinations or injection.

## 8. Database — PostgreSQL and pgvector

**Sources:** `app/models.py`, `app/db.py`, `alembic/env.py`, `alembic/versions/0001_initial.py`.

Local Docker uses pgvector/pgvector:pg16 on port 5432. Async driver: asyncpg (API); sync driver: psycopg (worker, migrations and bootstrap). Both engines use pool_pre_ping. Migration enables the vector extension, creates three schemas and eight tables, and seeds admin, manager and employee roles.

| Schema.table | Columns (PK = primary key; FK = foreign key) |
|---|---|
| users.user_role_master | id PK, role_name unique, description |
| users.user_details | id PK, username unique, email unique, password_hash, mobileno nullable, otherdetails JSONB, role_id FK |
| documents.department_master | id PK, name unique, description, created_by FK |
| documents.department_membership | user_id FK + dept_id FK (composite PK) |
| documents.document_details | id PK, file_name, file_format, storage_key unique, uploaded_by FK, dept_id FK, status, error_message nullable, created_at |
| documents.document_vector | id PK, document_id FK, chunk_index, chunk_text, embed_data vector(3072), meta_data JSONB; unique(document_id, chunk_index) |
| chat.chat_page | id PK, user_id FK, title, mode, dept_id nullable FK, created_at |
| chat.chat_details | id PK, page_id FK, user_question, response, sources JSONB, created_at |

Relationships: one role to many users; users and departments are many-to-many via membership; one department to many documents; one document to many chunks; one user to many chat pages; one chat page to many chat details. Deleting a document or chat page cascades to its child chunks or details at database level (no deletion API currently).

Indexes include document_vector.document_id, chat_page.user_id and chat_details.page_id, plus primary/unique constraints. No ANN vector index is created. Standard pgvector HNSW vector indexing has a 2000-dimension limit; the current 3072-dimensional design uses exact search. Reduced dimensions or halfvec indexing require separate design and benchmarking. Changing embedding dimensions requires migration and re-embedding.

Example inspection SQL:

```sql
SELECT extname FROM pg_extension WHERE extname = 'vector';
SELECT id, file_name, status FROM documents.document_details;
SELECT document_id, chunk_index, vector_dims(embed_data)
FROM documents.document_vector LIMIT 5;
SELECT page_id, user_question, response FROM chat.chat_details;
```

The initial migration imports live model metadata; freeze future migration definitions before changing models. Do not run migrations against a production database without review and backup.

## 9. Source map and operational limitations

- `app/config.py`: environment settings; `app/db.py`: session factories; `app/models.py`: ORM schema.
- `app/security.py`: password hashing and JWT; `app/bootstrap.py`: initial admin creation.
- `app/main.py`: routes, authorization, upload and chat orchestration; `app/rag.py`: AI helpers; `app/worker.py`: Celery task.
- `ui/main.py`: frontend; `alembic/`: schema migration; `compose.yaml`: local infrastructure; `architecture.drawio`: design reference.

Current limitations include no refresh tokens, email verification, password reset, production TLS, rate limiting, OCR, object storage, automatic file cleanup or atomic task outbox. Dummy credentials are local-only. Review provider privacy terms before sending sensitive document text to Gemini. This guide documents the code as inspected; live service behavior has not been verified.

## 10. Verification (after setup and module review)

Run `python -m pytest -q` from the repository root after dependency installation. The existing tests are in `tests/test_security.py` and `tests/test_rag.py`. Live database, broker, Gemini and UI integration testing remains pending. Validate migrations, authentication, role and membership isolation, upload and retries, vector storage, RAG fallback, general chat, persistent history and unauthorized chat access before considering a release.

## Version 2.1 UI update

Run from the repository root using `python -m streamlit run ui/main.py`. The modular UI lives in `ui/views`, `ui/components`, `ui/services`, and `ui/assets`; theme configuration is in `.streamlit/config.toml`. Login uses username, not email. Registration does not grant department access. The admin Users view manages membership using the new `GET /users/{uid}/memberships` endpoint. Existing database schema and migrations are unchanged. Conversation history opens existing chats; timestamps show creation time, not last activity. Source cards show filename, page and similarity, not downloadable documents. Password reset, user deletion, document preview, title editing and feedback are not implemented. Processing status may remain pending until the worker transaction commits. UI styling uses Streamlit CSS and may vary by installed version. Live UI and integration tests remain pending.
