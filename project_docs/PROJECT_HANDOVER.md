# PolicyPilot — Project Handover Document

> **Disclaimer:** PolicyPilot provides AI-assisted compliance review and is not a substitute for legal advice.

---

## 1. Project Overview

**PolicyPilot** is a hackathon MVP backend built with FastAPI and MySQL that performs AI-assisted compliance reviews of proposals against organizational policies.

Users (with `admin` or `reviewer` roles) can register and authenticate, manage compliance policies (split into searchable policy chunks), submit or upload proposals, and run compliance evaluations that:
1. Retrieve relevant policy chunks for a proposal.
2. Detect potential policy violations with severity levels and recommendations.
3. Record transparent step-by-step reasoning (`reasoning_steps`) and evaluation history (`evaluations`).

---

## 2. Technology Stack

- **Language:** Python `3.14.7` (virtual environment in `venv/`)
- **Web Framework:** FastAPI `0.168.1`
- **ASGI Server:** Uvicorn `0.57.0`
- **ORM:** SQLAlchemy `2.1.10`
- **Database:** MySQL (database name: `policypilot`), driver `PyMySQL 1.2.4`
- **Validation & Settings:** Pydantic `2.14.4`, Pydantic Settings `2.16.4`, `python-dotenv 1.2.4`
- **Authentication & Security:** `pwdlib 0.4.2` (`argon2-cffi 25.1.0`), `PyJWT 2.15.1` (HS256 Bearer tokens)
- **Testing:** `pytest 9.2.0`, `httpx 0.29.0`
- **Multipart Form / Upload Support:** `python-multipart 0.0.34`
- **Document Parsing:** `pypdf 7.4.0` (PDF), `python-docx 1.2.0` (`lxml 6.2.1`) (DOCX), UTF-8/Latin-1 (`.txt`, `.md`)
- **LLM Integration (Optional):** Direct REST calls via `httpx 0.29.0` for OpenAI / Gemini when an API key is set in `.env`, plus built-in deterministic fallback (`policypilot-rule-fallback-v1`).

---

## 3. Project Folder Structure

```text
policypilot/
├── .env                          # Environment variables (NEVER commit or expose secrets)
├── .gitignore                    # Excludes .env, venv/, __pycache__/, .pytest_cache/
├── venv/                         # Python 3.14.7 virtual environment (NEVER commit)
├── app/
│   ├── __init__.py               # Empty package marker
│   ├── config.py                 # Pydantic BaseSettings, MySQL URL, JWT config, & optional LLM config
│   ├── database.py               # SQLAlchemy engine, SessionLocal, Base, get_db()
│   ├── dependencies.py           # FastAPI auth & RBAC dependencies (get_current_user, require_roles, require_admin)
│   ├── main.py                   # FastAPI app, startup table creation, /health, auth, policies, proposals & evaluations routers
│   ├── security.py               # Argon2 password hashing & PyJWT token helpers
│   ├── schemas.py                # Pydantic schemas (auth, user, policy, chunk, proposal, retrieval, evaluation)
│   ├── agents/
│   │   ├── __init__.py           # Agents package marker
│   │   └── compliance_agent.py   # AI + deterministic fallback compliance evaluator (saves evaluations, violations, steps)
│   ├── models/
│   │   ├── __init__.py           # Exports all 7 ORM models
│   │   ├── user.py               # User model (users table)
│   │   ├── policy.py             # Policy model (policies table)
│   │   ├── policy_chunk.py       # PolicyChunk model (policy_chunks table)
│   │   ├── proposal.py           # Proposal model (proposals table)
│   │   ├── evaluation.py         # Evaluation model (evaluations table)
│   │   ├── violation.py          # Violation model (violations table)
│   │   └── reasoning_step.py     # ReasoningStep model (reasoning_steps table)
│   ├── routers/
│   │   ├── auth.py               # /auth/register, /auth/login, /auth/me, /auth/users endpoints
│   │   ├── evaluations.py        # /proposals/{id}/evaluate and /evaluations history/detail endpoints
│   │   ├── policies.py           # /policies CRUD + automatic chunking & history preservation
│   │   └── proposals.py          # /proposals creation, document upload, matches, & ownership-scoped retrieval
│   ├── schemas/                  # Empty directory (note: app/schemas.py file also exists)
│   └── services/
│       ├── __init__.py           # Services package marker
│       ├── chunking.py           # Splits policy text into ordered chunks with section refs
│       ├── document_parser.py    # Validates & extracts text from .txt, .md, .pdf, .docx uploads
│       └── retrieval.py          # TF-IDF cosine similarity retrieval over active policy_chunks
├── project_docs/
│   ├── PROJECT_HANDOVER.md       # Master handover reference (this file)
│   ├── PROGRESS_LOG.md           # Chronological log of milestones, commands, and tests
│   └── NEXT_AGENT_PROMPT.md      # Ready-to-copy prompt for another coding agent
└── tests/
    ├── test_auth.py              # Automated tests for /health and /auth/* endpoints
    ├── test_compliance_agent.py  # Automated tests for compliant/non-compliant/needs-review/failed & LLM path
    ├── test_evaluations.py       # End-to-end tests for evaluation API, history, permissions, & outcomes
    ├── test_policies.py          # Automated tests for /policies CRUD, chunking, RBAC, & history
    ├── test_proposals.py         # Automated tests for /proposals, uploads, validation, & permissions
    ├── test_rbac.py              # Automated tests for 401/403 and admin vs reviewer access
    └── test_retrieval.py         # Automated tests for TF-IDF policy chunk retrieval & matching
```

---

## 4. Database Schema

All 7 tables are defined as SQLAlchemy 2.0 `DeclarativeBase` models in `app/models/` and automatically created on startup via `Base.metadata.create_all(bind=engine)`. **Do not drop, reset, or delete existing tables.**

### `users` (`app/models/user.py`)
| Column | Type | Constraints / Notes |
| --- | --- | --- |
| `id` | `CHAR(36)` | Primary key, UUID string default |
| `email` | `String(255)` | Unique, not null |
| `password_hash` | `String(255)` | Not null (Argon2 via `pwdlib`) |
| `role` | `Enum("admin", "reviewer")` | Not null |
| `created_at` | `DateTime` | `server_default=func.now()` |

### `policies` (`app/models/policy.py`)
| Column | Type | Constraints / Notes |
| --- | --- | --- |
| `id` | `CHAR(36)` | Primary key, UUID string default |
| `name` | `String(255)` | Not null |
| `category` | `String(100)` | Nullable |
| `version` | `String(20)` | Not null, default `"1.0"` |
| `effective_date` | `Date` | Nullable |
| `is_active` | `Boolean` | Not null, default `True` |
| `created_at` | `DateTime` | `server_default=func.now()` |

### `policy_chunks` (`app/models/policy_chunk.py`)
| Column | Type | Constraints / Notes |
| --- | --- | --- |
| `id` | `CHAR(36)` | Primary key, UUID string default |
| `policy_id` | `CHAR(36)` | Foreign key -> `policies.id` (`ON DELETE CASCADE`), not null |
| `section_ref` | `String(100)` | Nullable |
| `content` | `Text` | Not null |
| `embedding` | `JSON` | Nullable |
| `chunk_index` | `Integer` | Not null |

### `proposals` (`app/models/proposal.py`)
| Column | Type | Constraints / Notes |
| --- | --- | --- |
| `id` | `CHAR(36)` | Primary key, UUID string default |
| `user_id` | `CHAR(36)` | Foreign key -> `users.id`, not null |
| `title` | `String(255)` | Not null |
| `raw_text` | `Text` | Nullable |
| `source_filename` | `String(255)` | Nullable |
| `structured_data` | `JSON` | Nullable |
| `created_at` | `DateTime` | `server_default=func.now()` |

### `evaluations` (`app/models/evaluation.py`)
| Column | Type | Constraints / Notes |
| --- | --- | --- |
| `id` | `CHAR(36)` | Primary key, UUID string default |
| `proposal_id` | `CHAR(36)` | Foreign key -> `proposals.id`, not null |
| `status` | `Enum("pending", "running", "completed", "failed")` | Not null, default `"pending"` |
| `result` | `Enum("compliant", "non_compliant", "needs_review")` | Nullable |
| `summary` | `Text` | Nullable |
| `model_name` | `String(100)` | Nullable |
| `duration_ms` | `Integer` | Nullable |
| `error_message` | `Text` | Nullable |
| `created_at` | `DateTime` | `server_default=func.now()` |
| `completed_at` | `DateTime` | Nullable |

### `violations` (`app/models/violation.py`)
| Column | Type | Constraints / Notes |
| --- | --- | --- |
| `id` | `CHAR(36)` | Primary key, UUID string default |
| `evaluation_id` | `CHAR(36)` | Foreign key -> `evaluations.id` (`ON DELETE CASCADE`), not null |
| `policy_chunk_id` | `CHAR(36)` | Foreign key -> `policy_chunks.id`, not null |
| `severity` | `Enum("low", "medium", "high", "critical")` | Not null |
| `description` | `Text` | Not null |
| `recommendation` | `Text` | Nullable |

### `reasoning_steps` (`app/models/reasoning_step.py`)
| Column | Type | Constraints / Notes |
| --- | --- | --- |
| `id` | `CHAR(36)` | Primary key, UUID string default |
| `evaluation_id` | `CHAR(36)` | Foreign key -> `evaluations.id` (`ON DELETE CASCADE`), not null |
| `step_order` | `Integer` | Not null |
| `step_type` | `String(50)` | Not null |
| `content` | `Text` | Not null |
| `created_at` | `DateTime` | `server_default=func.now()` |

---

## 5. Completed Features

- FastAPI application skeleton (`app/main.py`) with title, description, and version.
- Python `3.14.7` virtual environment (`venv/`) with core web, database, and hashing dependencies installed.
- MySQL database (`policypilot`) connection via SQLAlchemy + PyMySQL (`app/config.py`, `app/database.py`).
- Automatic table creation on app startup (`Base.metadata.create_all(bind=engine)`).
- All 7 SQLAlchemy ORM models (`users`, `policies`, `policy_chunks`, `proposals`, `evaluations`, `violations`, `reasoning_steps`).
- `GET /health` endpoint checking database connectivity (`SELECT 1`) — previously tested by project owner with HTTP 200.
- Argon2 password hashing and verification helpers using `pwdlib` (`app/security.py`).
- `POST /auth/register` endpoint (`app/routers/auth.py`) — creates a user with default role `"reviewer"`, checks for duplicate email (`409 Conflict`), and hashes passwords.
- **User login & JWT authentication** (`POST /auth/login`, `GET /auth/me`) using `PyJWT` HS256 bearer tokens (`app/security.py`, `app/dependencies.py`, `app/config.py`, `app/schemas.py`).
- **Protected routes & role-based access control (RBAC)** (`require_roles`, `require_admin` in `app/dependencies.py`, plus admin-only `GET /auth/users` in `app/routers/auth.py`). Unauthenticated requests return `401`; non-admin reviewers receive `403` on admin-only routes.
- **Policy management (CRUD) & automatic chunking** (`app/routers/policies.py`, `app/services/chunking.py`):
  - Admins can create, update, and soft-deactivate (`DELETE /policies/{policy_id}`) policies.
  - Reviewers can list and view active policies (`GET /policies`, `GET /policies/{policy_id}`).
  - Policy text is automatically split into ordered `PolicyChunk` rows with optional `section_ref`.
  - History preservation: when updating content of a policy whose chunks are referenced by existing `violations`, the old policy is archived (`is_active=False`) with its chunks intact and a new active policy version is created.
- **Proposal management & document uploads** (`app/routers/proposals.py`, `app/services/document_parser.py`):
  - Authenticated reviewers and admins can submit proposals via JSON (`POST /proposals`) or file upload (`POST /proposals/upload`).
  - Supports `.txt`, `.md`, `.pdf`, and `.docx` extraction with filename sanitization, 5 MB size cap (`413`), empty/unreadable content rejection (`400`), and unsupported extension rejection (`400`).
  - Users can list and view their own proposals; admins can view all proposals (`403` when a reviewer requests another user's proposal).
- **Policy retrieval & matching** (`app/services/retrieval.py`, `GET /proposals/{proposal_id}/matches`):
  - Pure-Python TF-IDF cosine similarity matching (with stopword removal and light suffix normalization) over active `policy_chunks` only (`Policy.is_active == True`).
  - Returns ranked chunks with `policy_id`, `policy_name`, `section_ref`, `score`, and `matched_terms`, supporting configurable `top_k`, `min_score`, and `category` filters.
  - Works completely offline without an external AI API key and is ready for direct reuse in Step 6.
- **AI-powered compliance review, violations & reasoning steps** (`app/agents/compliance_agent.py`, `app/config.py`):
  - Reuses `retrieve_relevant_chunks` from `app/services/retrieval.py` to fetch relevant active policy chunks.
  - Supports OpenAI / Gemini REST APIs when an API key is configured in `.env`, with a deterministic rule-based fallback (`policypilot-rule-fallback-v1`) when no key is set (or on LLM error if fallback is enabled).
  - Supports all three outcomes: `compliant`, `non_compliant`, and `needs_review` (when policy evidence is insufficient or proposal details are ambiguous/TBD—never inventing policy rules).
  - Persists `Evaluation` (`status`, `result`, `summary`, `model_name`, `duration_ms`, `error_message`, `completed_at`), `Violation` (`policy_chunk_id`, `severity` in `low`/`medium`/`high`/`critical`, `description`, `recommendation`), and ordered `ReasoningStep` records (`step_order`, `step_type`, `content`).
- **Evaluation API endpoints & history** (`app/routers/evaluations.py`, `app/schemas.py`):
  - `POST /proposals/{proposal_id}/evaluate`: triggers `run_compliance_evaluation` with owner-or-admin access and optional `{top_k, category}` options.
  - `GET /evaluations`: lists evaluation history scoped to the user's proposals (or all for admins), filterable by `proposal_id`, `result`, and `status`.
  - `GET /evaluations/{evaluation_id}`: returns complete evaluation details, enriched violations (`policy_name`, `section_ref`, `severity`, `description`, `recommendation`), and ordered `reasoning_steps`.
- **Full automated test suite** (`tests/` — 9 tests across 6 files) — `9 passed` with `pytest`.
- Added `.gitignore` to exclude `.env`, `venv/`, `__pycache__/`, and `.pytest_cache/`.
- `project_docs/` handover and recovery documentation maintained.

---

## 6. Features Not Completed

**Core Hackathon MVP Complete!** Optional post-hackathon enhancements (not required for MVP):
1. Frontend UI (React / Next.js / Streamlit) consuming the REST API.
2. Vector embeddings populated into `policy_chunks.embedding` for semantic search alongside TF-IDF.
3. Background task queue (Celery / FastAPI BackgroundTasks) for very large batch evaluations.
4. Admin user-promotion endpoint or CLI seed script (currently admins are promoted/created in MySQL).
5. Replace deprecated `@app.on_event("startup")` in `app/main.py` with FastAPI `lifespan`.

---

## 7. Important Files and Their Purposes

| File | Purpose |
| --- | --- |
| `app/config.py` | Loads `.env` settings via `pydantic-settings`, builds `database_url`, and holds JWT settings. |
| `app/database.py` | Configures SQLAlchemy `engine`, `SessionLocal`, `Base`, and `get_db` dependency. |
| `app/dependencies.py` | Provides FastAPI authentication and RBAC dependencies (`get_current_user`, `require_roles`, `require_admin`). |
| `app/main.py` | Creates FastAPI `app`, runs `create_tables()` on startup, defines `GET /health`, and mounts `auth`, `policies`, `proposals`, and `evaluations` routers. |
| `app/security.py` | Provides `hash_password()`, `verify_password()`, `create_access_token()`, and `decode_access_token()`. |
| `app/schemas.py` | Contains Pydantic models for users, auth tokens, policies, chunks, proposals, matches, and evaluations. |
| `app/models/__init__.py` | Imports all 7 models so SQLAlchemy registers every table on `Base.metadata`. |
| `app/routers/auth.py` | Implements `POST /auth/register`, `POST /auth/login`, `GET /auth/me`, and admin-only `GET /auth/users`. |
| `app/routers/evaluations.py` | Implements `POST /proposals/{id}/evaluate`, `GET /evaluations`, and `GET /evaluations/{id}`. |
| `app/routers/policies.py` | Implements `/policies` CRUD, admin-only writes, active-policy reads, and history-safe updates/deactivation. |
| `app/routers/proposals.py` | Implements `/proposals` JSON creation, multipart upload, ownership/admin-scoped retrieval, and `/proposals/{id}/matches`. |
| `app/services/chunking.py` | Splits policy text into ordered chunks with automatic heading/section extraction. |
| `app/services/document_parser.py` | Validates file extension/size/content and extracts text from `.txt`, `.md`, `.pdf`, and `.docx`. |
| `app/services/retrieval.py` | Ranks active `policy_chunks` against proposal text using TF-IDF cosine similarity and returns `RetrievedPolicyChunk` matches. |
| `app/agents/compliance_agent.py` | Orchestrates compliance evaluation (LLM API + deterministic fallback) and saves `Evaluation`, `Violation`, and `ReasoningStep` rows. |
| `tests/test_auth.py` | Pytest suite verifying `/health`, `/auth/register`, `/auth/login`, and `/auth/me`. |
| `tests/test_compliance_agent.py` | Pytest suite verifying `compliant`, `non_compliant`, `needs_review`, `failed`, and mocked LLM API evaluation scenarios. |
| `tests/test_evaluations.py` | End-to-end pytest suite verifying `/proposals/{id}/evaluate`, `/evaluations`, `/evaluations/{id}`, and full MVP flow. |
| `tests/test_rbac.py` | Pytest suite verifying `401` unauthenticated and `403`/`200` reviewer vs admin permissions. |
| `tests/test_policies.py` | Pytest suite verifying `/policies` CRUD, chunking, validation, RBAC, and referenced-chunk history preservation. |
| `tests/test_proposals.py` | Pytest suite verifying `/proposals` creation, `.txt`/`.md`/`.pdf`/`.docx` uploads, validation, and permissions. |
| `tests/test_retrieval.py` | Pytest suite verifying TF-IDF ranking, inactive policy exclusion, `top_k` limits, and `/proposals/{id}/matches`. |
| `project_docs/PROJECT_HANDOVER.md` | Full project reference for developers and AI agents. |
| `project_docs/PROGRESS_LOG.md` | Detailed chronological log of milestones, commands, and test outputs. |
| `project_docs/NEXT_AGENT_PROMPT.md` | Copy-pasteable prompt to resume work seamlessly in another AI coding tool. |

---

## 8. API Endpoints and Their Status

### Currently Implemented
| Method | Path | Auth | Status | Notes |
| --- | --- | --- | --- | --- |
| `GET` | `/health` | Public | Tested (HTTP 200) | Runs `SELECT 1` against MySQL |
| `POST` | `/auth/register` | Public | Tested (HTTP 201) | Creates user with `role="reviewer"` |
| `POST` | `/auth/login` | Public | Tested (HTTP 200 / 401) | Verifies password and returns JWT bearer token + user |
| `GET` | `/auth/me` | Bearer JWT | Tested (HTTP 200 / 401) | Returns current authenticated user |
| `GET` | `/auth/users` | Admin JWT | Tested (HTTP 200 / 401 / 403) | Lists users (admin only; reviewers receive 403) |
| `POST` | `/policies` | Admin JWT | Tested (HTTP 201 / 403 / 422) | Creates policy and splits text into `policy_chunks` |
| `GET` | `/policies` | Bearer JWT | Tested (HTTP 200 / 401) | Lists active policies (admins may pass `include_inactive=true`) |
| `GET` | `/policies/{policy_id}` | Bearer JWT | Tested (HTTP 200 / 404) | Returns policy details and ordered chunks (inactive hidden from reviewers) |
| `PATCH` | `/policies/{policy_id}` | Admin JWT | Tested (HTTP 200 / 403 / 404) | Updates policy; versions instead of deleting chunks referenced by violations |
| `DELETE` | `/policies/{policy_id}` | Admin JWT | Tested (HTTP 200 / 403 / 404) | Soft-deactivates policy (`is_active=false`) to preserve history |
| `POST` | `/proposals` | Bearer JWT | Tested (HTTP 201 / 401 / 422) | Creates proposal from direct JSON text |
| `POST` | `/proposals/upload` | Bearer JWT | Tested (HTTP 201 / 400 / 413) | Uploads `.txt`/`.md`/`.pdf`/`.docx` and extracts readable text |
| `GET` | `/proposals` | Bearer JWT | Tested (HTTP 200 / 401) | Lists user's own proposals (or all proposals for admin) |
| `GET` | `/proposals/{proposal_id}` | Bearer JWT | Tested (HTTP 200 / 403 / 404) | Gets proposal details (owner or admin only) |
| `GET` | `/proposals/{proposal_id}/matches` | Bearer JWT | Tested (HTTP 200 / 401 / 403) | Retrieves top matching active policy chunks with scores & matched terms |
| `POST` | `/proposals/{proposal_id}/evaluate` | Bearer JWT | Tested (HTTP 201 / 401 / 403 / 404 / 422) | Runs compliance review and persists evaluation, violations, & reasoning steps |
| `GET` | `/evaluations` | Bearer JWT | Tested (HTTP 200 / 401) | Lists evaluation history (owner's proposals, or all for admin) |
| `GET` | `/evaluations/{evaluation_id}` | Bearer JWT | Tested (HTTP 200 / 401 / 403 / 404) | Returns complete evaluation with violations, recommendations, & reasoning steps |

### Planned Endpoints (Not Yet Implemented)
None for the MVP — all planned backend endpoints are implemented and tested.

---

## 9. Installation and Startup Instructions

Run from the project root (`policypilot/`):

1. **Activate virtual environment (Windows PowerShell):**
   ```powershell
   .\venv\Scripts\Activate.ps1
   ```
   *(Or invoke Python directly via `.\venv\Scripts\python.exe`.)*

2. **Ensure MySQL is running** and the `policypilot` database exists.

3. **Verify `.env` exists** in the project root with required database and auth variables (see Section 10).

4. **Start the FastAPI development server:**
   ```powershell
   .\venv\Scripts\python.exe -m uvicorn app.main:app --reload
   ```

5. **Open interactive API docs:**
   - Swagger UI: `http://127.0.0.1:8000/docs`
   - Health check: `http://127.0.0.1:8000/health`

---

## 10. Environment Variables Required

Never commit `.env` or write real credentials into documentation or source code.

### Currently Configured in `.env` (Values Redacted)
| Variable | Purpose |
| --- | --- |
| `DB_HOST` | MySQL host (default in `config.py`: `localhost`) |
| `DB_PORT` | MySQL port (default in `config.py`: `3306`) |
| `DB_USER` | MySQL username (default in `config.py`: `root`) |
| `DB_PASSWORD` | MySQL password (default in `config.py`: `""`) |
| `DB_NAME` | MySQL database name (default in `config.py`: `policypilot`) |
| `JWT_SECRET_KEY` | Secret key used to sign JWT access tokens |
| `JWT_ALGORITHM` | Signing algorithm (`HS256`) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Token expiration lifetime in minutes (`60`) |

### Needed for Upcoming Features (Optional)
| Variable | Purpose |
| --- | --- |
| `LLM_PROVIDER` | `"auto"` (default), `"openai"`, `"gemini"`, or `"fallback"` |
| `OPENAI_API_KEY` / `GEMINI_API_KEY` / `LLM_API_KEY` | Optional AI provider API key (built-in fallback works if unset) |
| `LLM_MODEL` | Optional model identifier (defaults: `gpt-4o-mini` / `gemini-2.5-flash` / `policypilot-rule-fallback-v1`) |
| `LLM_TIMEOUT_SECONDS` | HTTP timeout for LLM calls (default: `30`) |

---

## 11. Known Bugs and Limitations

1. **Dual `app/schemas.py` and empty `app/schemas/` directory:** Both `app/schemas.py` (module) and `app/schemas/` (empty folder) exist. Currently `from app.schemas import ...` resolves to `app/schemas.py`. Avoid putting an `__init__.py` in `app/schemas/` unless migrating `app/schemas.py` cleanly so `app/routers/auth.py` does not break.
2. **Git initialization:** `.gitignore` is in place (excluding `.env`, `venv/`, `__pycache__/`, `.pytest_cache/`), though `git init` has not been run yet.
3. **Deprecated FastAPI `@app.on_event("startup")`:** `app/main.py` uses `@app.on_event("startup")` instead of `lifespan`. It works in FastAPI `0.168.1`, though updating to `lifespan` later is cleaner.
4. **Email validation:** `UserCreate.email` in `app/schemas.py` is typed as `str` without format validation (`EmailStr` requires `email-validator`, which is not installed).
5. **Leftover bytecode:** `app/models/__pycache__/review.cpython-314.pyc` remains from an earlier removed file; there is no `app/models/review.py`.
6. **Test suite coverage:** `9 passed` across `tests/test_auth.py`, `tests/test_rbac.py`, `tests/test_policies.py`, `tests/test_proposals.py`, `tests/test_retrieval.py`, `tests/test_compliance_agent.py`, and `tests/test_evaluations.py`. External LLM calls were tested with a mocked HTTP response rather than a live paid API key.
7. **Evaluation deletion / cascade note:** `violations` has `policy_chunk_id` FK without `ON DELETE CASCADE` (deleting a `PolicyChunk` referenced by a `Violation` will raise an integrity error; prefer soft-deactivating policies via `is_active=False` instead of hard deletion when referenced).
8. **Admin bootstrap:** Public `/auth/register` always creates `"reviewer"` users for security, so the first `"admin"` user must be seeded or promoted directly in MySQL.

---

## 12. Exact Next Steps for Another Developer

1. **Hackathon Demo / Frontend Integration:**
   - Start Uvicorn (`.\venv\Scripts\python.exe -m uvicorn app.main:app --reload`) and open `http://127.0.0.1:8000/docs`.
   - Seed an admin user in MySQL (or promote a registered user's `role` to `'admin'`), create policies as admin, then upload/evaluate proposals as a reviewer.
2. **Optional Enhancements:**
   - Add an OpenAI or Gemini API key in `.env` (`OPENAI_API_KEY` or `GEMINI_API_KEY`) to switch from `policypilot-rule-fallback-v1` to live LLM reasoning.
   - Connect a frontend UI or export evaluation reports.
