# PolicyPilot — Progress Log

This file records every development milestone, modified file, command executed, test result, and issue encountered.

---

## Milestone 0: Initial Project Baseline (Pre-Handover)

- **Summary:** Core FastAPI skeleton, MySQL connection, 7 SQLAlchemy models, Argon2 password hashing, `/health`, and `/auth/register` created by the project owner.
- **Files present at handover:**
  - `app/__init__.py`
  - `app/config.py`
  - `app/database.py`
  - `app/main.py`
  - `app/security.py`
  - `app/schemas.py`
  - `app/models/__init__.py`
  - `app/models/user.py`
  - `app/models/policy.py`
  - `app/models/policy_chunk.py`
  - `app/models/proposal.py`
  - `app/models/evaluation.py`
  - `app/models/violation.py`
  - `app/models/reasoning_step.py`
  - `app/routers/auth.py`
- **Owner-reported test results prior to session:**
  - `GET /health` — HTTP 200.
  - `POST /auth/register` — HTTP 201 (default role `"reviewer"`).

---

## Milestone 1: Project Inspection & Handover System Setup

- **Date:** 2026-12-16
- **What was done:**
  - Inspected the entire workspace directory tree, all existing Python files in `app/`, installed packages in `venv/`, Python runtime version, git/gitignore status, and `.env` variable names (without exposing values).
  - Created `project_docs/` directory and initialized:
    - `project_docs/PROJECT_HANDOVER.md`
    - `project_docs/PROGRESS_LOG.md`
    - `project_docs/NEXT_AGENT_PROMPT.md`
- **Files created:**
  - `project_docs/PROJECT_HANDOVER.md`
  - `project_docs/PROGRESS_LOG.md`
  - `project_docs/NEXT_AGENT_PROMPT.md`
- **Files modified:** None (codebase untouched during initial inspection).
- **Commands executed:**
  - `Get-ChildItem -Force; if (Test-Path app) { Get-ChildItem -Recurse app -Name }` — listed project files and confirmed `app/agents/`, `app/schemas/`, `app/services/` are empty.
  - `Get-ChildItem -Recurse tests -Name; .\venv\Scripts\python.exe -m pip list; (Get-Content .env) -replace '=.*', '=<redacted>'` — confirmed `tests/` is empty, listed 30 installed packages, and verified `.env` contains `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`.
  - `.\venv\Scripts\python.exe --version; Test-Path .git; Test-Path .gitignore` — confirmed Python `3.14.7`, `.git` = `False`, `.gitignore` = `False`.
- **Tests performed:** None in this milestone (inspection and documentation setup only; awaiting user approval of implementation plan).
- **Observations / Notes for next step:**
  - `PyJWT`, `pytest`, and `httpx` are not yet installed in `venv/`.
  - Both `app/schemas.py` (file) and `app/schemas/` (empty folder) exist; keep `app/schemas.py` as the active import target or carefully refactor without breaking `app/routers/auth.py`.
- **Current working state:** Clean baseline; existing `/health` and `/auth/register` code preserved untouched; handover system active.

---

## Milestone 2: Step 1 — Login & JWT Authentication

- **Date:** 2026-12-16
- **What was implemented:**
  - Installed `PyJWT 2.15.1`, `pytest 9.2.0`, and `httpx 0.29.0` in `venv/`.
  - Added JWT configuration fields (`jwt_secret_key`, `jwt_algorithm`, `access_token_expire_minutes`) and `extra="ignore"` to `Settings` in `app/config.py`, and appended `JWT_SECRET_KEY`, `JWT_ALGORITHM=HS256`, `ACCESS_TOKEN_EXPIRE_MINUTES=60` to `.env`.
  - Added `create_access_token()` and `decode_access_token()` using HS256 in `app/security.py`, preserving Argon2 `hash_password()` and `verify_password()`.
  - Added `UserLogin` and `TokenResponse` schemas in `app/schemas.py`.
  - Created `app/dependencies.py` with `get_current_user` (Bearer JWT verification returning `401 Unauthorized` for missing/invalid/expired tokens).
  - Added `POST /auth/login` and `GET /auth/me` to `app/routers/auth.py` while keeping `POST /auth/register` intact.
  - Created `tests/test_auth.py` covering `/health`, `/auth/register`, `/auth/login`, and `/auth/me` (with per-test user row cleanup only).
- **Files created:**
  - `app/dependencies.py`
  - `tests/test_auth.py`
- **Files modified:**
  - `app/config.py`
  - `app/security.py`
  - `app/schemas.py`
  - `app/routers/auth.py`
  - `.env` (added `JWT_SECRET_KEY`, `JWT_ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES`)
- **Commands executed:**
  - `.\venv\Scripts\python.exe -m pip install PyJWT pytest httpx` (succeeded outside sandbox after initial sandboxed network block)
  - Added JWT keys to `.env` via Python `secrets.token_hex(32)` (`Updated .env keys: 3`)
  - `.\venv\Scripts\python.exe -m pytest -v tests/test_auth.py`
- **Tests performed & actual results:**
  - `tests/test_auth.py::test_health_endpoint` — **PASSED** (`200`, `{"status": "ok", "database": "connected"}`)
  - `tests/test_auth.py::test_register_login_and_me_flow` — **PASSED** (`POST /auth/register` -> `201`, `POST /auth/login` -> `200` with bearer token, `GET /auth/me` -> `200`, invalid password/unknown email -> `401`, missing/invalid token -> `401`)
  - Total: `2 passed, 3 warnings in 6.12s`
- **Errors & fixes:**
  - Initial `pip install` failed inside sandbox due to no network access; retried with `BypassSandbox: true` and succeeded.
- **Current working state:** `/health`, `/auth/register`, `/auth/login`, and `/auth/me` are working and verified against the `policypilot` MySQL database. Next up is Step 2: Protected routes and role-based access (`admin` vs `reviewer`).

---

## Milestone 3: Step 2 — Protected Routes & Role-Based Access

- **Date:** 2026-12-16
- **What was implemented:**
  - Added reusable role-checking dependency factory `require_roles(*allowed_roles)` and convenience dependency `require_admin = require_roles("admin")` in `app/dependencies.py`.
  - Preserved `get_current_user` returning `401 Unauthorized` when credentials are missing, malformed, or invalid.
  - Added admin-only endpoint `GET /auth/users` in `app/routers/auth.py` protected by `require_admin` (returns `list[UserResponse]` without exposing `password_hash`).
  - Created `tests/test_rbac.py` testing unauthenticated requests (`401`), authenticated reviewer vs admin access on `/auth/me` (`200`), reviewer rejection on `/auth/users` (`403`), and admin access on `/auth/users` (`200`).
- **Files created:**
  - `tests/test_rbac.py`
- **Files modified:**
  - `app/dependencies.py`
  - `app/routers/auth.py`
- **Commands executed:**
  - `.\venv\Scripts\python.exe -m pytest -v`
- **Tests performed & actual results:**
  - `tests/test_auth.py::test_health_endpoint` — **PASSED**
  - `tests/test_auth.py::test_register_login_and_me_flow` — **PASSED**
  - `tests/test_rbac.py::test_unauthenticated_requests_return_401` — **PASSED** (`401` for missing token, `Basic` scheme, invalid JWT)
  - `tests/test_rbac.py::test_reviewer_and_admin_permissions` — **PASSED** (`200` on `/auth/me` for both roles; `403` for reviewer and `200` for admin on `/auth/users`)
  - Total: `4 passed, 3 warnings in 4.59s`
- **Errors & fixes:** None.
- **Current working state:** Authentication and RBAC (`401` and `403` enforcement) are tested and working. Next up is Step 3: Policy management (CRUD) and chunking into `policy_chunks`.

---

## Milestone 4: Step 3 — Policy Management (CRUD) & Automatic Chunking

- **Date:** 2026-12-16
- **What was implemented:**
  - Inspected live MySQL columns and foreign keys for `policies`, `policy_chunks`, and `violations` (`fk_viol_chunk` has no `ON DELETE CASCADE`, confirming referenced chunks must never be deleted).
  - Created `app/services/chunking.py` (`split_policy_text`) to split policy text into ordered `ChunkData` blocks (`chunk_index` starting at 0, automatic `section_ref` extraction from markdown/section headings, paragraph/sentence/word boundary splitting).
  - Added policy and chunk Pydantic schemas with input validation (`PolicyCreate`, `PolicyUpdate`, `PolicyChunkResponse`, `PolicySummaryResponse`, `PolicyDetailResponse`) in `app/schemas.py`.
  - Created `app/routers/policies.py` and mounted it in `app/main.py`:
    - `POST /policies` (`require_admin`, `201`): creates policy and saves chunks in `policy_chunks`.
    - `GET /policies` (`get_current_user`): lists active policies for reviewers; admins may pass `include_inactive=true`.
    - `GET /policies/{policy_id}` (`get_current_user`): returns policy + ordered chunks (inactive policies hidden from reviewers with `404`).
    - `PATCH /policies/{policy_id}` (`require_admin`): updates metadata or content; when `content` is updated on a policy whose chunks are referenced by existing `violations`, archives the old policy (`is_active=False`) with its chunks intact and creates a new active versioned policy (`archived_previous_policy_id` returned).
    - `DELETE /policies/{policy_id}` (`require_admin`): soft-deactivates the policy (`is_active=False`) to preserve history.
  - Created `tests/test_policies.py` testing unauthenticated (`401`), reviewer write rejection (`403`), validation errors (`422`), chunk creation, reviewer read access, in-place unreferenced update, referenced-chunk history preservation, and soft-deactivation.
- **Files created:**
  - `app/services/__init__.py`
  - `app/services/chunking.py`
  - `app/routers/policies.py`
  - `tests/test_policies.py`
- **Files modified:**
  - `app/schemas.py`
  - `app/main.py`
- **Commands executed:**
  - `.\venv\Scripts\python.exe -c "from sqlalchemy import inspect; ..."` (verified MySQL schema)
  - `.\venv\Scripts\python.exe -m pytest -v`
- **Tests performed & actual results:**
  - `tests/test_auth.py::test_health_endpoint` — **PASSED**
  - `tests/test_auth.py::test_register_login_and_me_flow` — **PASSED**
  - `tests/test_policies.py::test_policy_crud_chunking_permissions_and_history_preservation` — **PASSED**
  - `tests/test_rbac.py::test_unauthenticated_requests_return_401` — **PASSED**
  - `tests/test_rbac.py::test_reviewer_and_admin_permissions` — **PASSED**
  - Total: `5 passed, 3 warnings in 5.09s`
- **Errors & fixes:** None.
- **Current working state:** Auth, RBAC, and Policy CRUD with automatic chunking and history preservation are implemented and passing. Next up is Step 4: Proposal management and document uploads.

---

## Milestone 5: Step 4 — Proposal Management & Document Uploads

- **Date:** 2026-12-16
- **What was implemented:**
  - Inspected `proposals` table in MySQL (`raw_text` confirmed as `LONGTEXT`, `source_filename` `VARCHAR(255)`, `structured_data` `JSON`).
  - Installed `pypdf 7.4.0` and `python-docx 1.2.0` (`lxml 6.2.1`) in `venv/`.
  - Created `app/services/document_parser.py` (`parse_uploaded_document`) supporting `.txt`, `.md`, `.pdf`, and `.docx` with filename sanitization, 5 MB file size limit (`413`), empty/binary/unreadable content checks (`400`), and unsupported extension rejection (`400`).
  - Added `ProposalCreate`, `ProposalSummaryResponse`, and `ProposalDetailResponse` schemas in `app/schemas.py`.
  - Created `app/routers/proposals.py` and mounted it in `app/main.py`:
    - `POST /proposals` (`get_current_user`, `201`): creates proposal from direct JSON text.
    - `POST /proposals/upload` (`get_current_user`, `201`): accepts multipart file upload + optional title, extracts text, stores metadata in `structured_data` and `source_filename`.
    - `GET /proposals` (`get_current_user`): lists only the logged-in user's proposals for reviewers, or all proposals (optionally filtered by `user_id`) for admins.
    - `GET /proposals/{proposal_id}` (`get_current_user`): returns proposal details only to the owner or an admin (`403` otherwise, `404` if missing).
  - Created `tests/test_proposals.py` testing unauthenticated (`401`), JSON creation, `.txt`/`.md`/`.docx`/`.pdf` uploads, invalid extension (`400`), empty/blank files (`400`), oversized file (`413`), blank JSON (`422`), cross-reviewer isolation (`403`), admin access (`200`), and MySQL persistence.
- **Files created:**
  - `app/services/document_parser.py`
  - `app/routers/proposals.py`
  - `tests/test_proposals.py`
- **Files modified:**
  - `app/schemas.py`
  - `app/main.py`
- **Commands executed:**
  - `.\venv\Scripts\python.exe -c "from sqlalchemy import inspect; ..."` (verified `proposals` table schema)
  - `.\venv\Scripts\python.exe -m pip install pypdf python-docx` (succeeded with `BypassSandbox: true` after sandbox network block)
  - `.\venv\Scripts\python.exe -m pytest -v`
- **Tests performed & actual results:**
  - `tests/test_auth.py::test_health_endpoint` — **PASSED**
  - `tests/test_auth.py::test_register_login_and_me_flow` — **PASSED**
  - `tests/test_policies.py::test_policy_crud_chunking_permissions_and_history_preservation` — **PASSED**
  - `tests/test_proposals.py::test_proposals_create_upload_validation_and_permissions` — **PASSED**
  - `tests/test_rbac.py::test_unauthenticated_requests_return_401` — **PASSED**
  - `tests/test_rbac.py::test_reviewer_and_admin_permissions` — **PASSED**
  - Total: `6 passed, 3 warnings in 7.98s`
- **Errors & fixes:**
  - Initial `pip install pypdf python-docx` failed inside sandbox due to no network access; retried with `BypassSandbox: true` and succeeded.
- **Current working state:** Auth, RBAC, Policy CRUD + chunking, and Proposal creation + multi-format document uploads are working and verified. Next up is Step 5: Policy retrieval and matching.

---

## Milestone 6: Step 5 — Policy Retrieval & Matching

- **Date:** 2026-12-16
- **What was implemented:**
  - Created `app/services/retrieval.py` (`retrieve_relevant_chunks`, `RetrievedPolicyChunk`, `RetrievalResult`) implementing pure-Python TF-IDF cosine similarity matching over active `policy_chunks` (`Policy.is_active == True`) with stopword removal and light suffix normalization.
  - Added configurable `top_k`, `min_score`, and optional `category` filtering, returning `policy_id`, `policy_name`, `policy_category`, `policy_version`, `chunk_id`, `chunk_index`, `section_ref`, `content`, `score`, and `matched_terms`.
  - Added `PolicyChunkMatchResponse` and `ProposalMatchesResponse` in `app/schemas.py`.
  - Added `GET /proposals/{proposal_id}/matches` and shared `get_authorized_proposal()` helper in `app/routers/proposals.py` (owner or admin access).
  - Created `tests/test_retrieval.py` verifying ranking accuracy, exclusion of inactive policies, `top_k` limit, security vs HR policy separation, and endpoint permissions (`401`/`403`/`200`).
- **Files created:**
  - `app/services/retrieval.py`
  - `tests/test_retrieval.py`
- **Files modified:**
  - `app/schemas.py`
  - `app/routers/proposals.py`
- **Commands executed:**
  - `.\venv\Scripts\python.exe -m pytest -v` (first run caught single-digit token noise; second run passed all tests)
- **Tests performed & actual results:**
  - `tests/test_auth.py::test_health_endpoint` — **PASSED**
  - `tests/test_auth.py::test_register_login_and_me_flow` — **PASSED**
  - `tests/test_policies.py::test_policy_crud_chunking_permissions_and_history_preservation` — **PASSED**
  - `tests/test_proposals.py::test_proposals_create_upload_validation_and_permissions` — **PASSED**
  - `tests/test_rbac.py::test_unauthenticated_requests_return_401` — **PASSED**
  - `tests/test_rbac.py::test_reviewer_and_admin_permissions` — **PASSED**
  - `tests/test_retrieval.py::test_policy_retrieval_ranking_active_filtering_and_limits` — **PASSED**
  - Total: `7 passed, 3 warnings in 8.34s`
- **Errors & fixes:**
  - Initial `test_retrieval.py` run failed because single-character digit tokens (e.g. `"1"` from `"TLS 1.3"` matching `"Section 1"`) caused an unrelated HR travel policy to match. Fixed `tokenize()` in `app/services/retrieval.py` to skip tokens shorter than 2 characters (`len(raw) < 2`), eliminating single-character false matches.
- **Current working state:** Auth, RBAC, Policy CRUD + chunking, Proposal upload/management, and TF-IDF Policy Retrieval are all passing. Next up is Step 6: AI-powered compliance review, violation detection, and reasoning steps.

---

## Milestone 7: Step 6 — AI-Powered Compliance Review, Violations & Reasoning Steps

- **Date:** 2026-12-16
- **What was implemented:**
  - Inspected live MySQL schema for `evaluations`, `violations`, and `reasoning_steps`.
  - Added optional LLM settings (`llm_provider`, `llm_api_key`, `openai_api_key`, `gemini_api_key`, `llm_model`, `llm_timeout_seconds`) to `app/config.py`.
  - Created `app/agents/__init__.py` and `app/agents/compliance_agent.py` (`run_compliance_evaluation`):
    - Reuses `retrieve_relevant_chunks` from `app/services/retrieval.py`.
    - Supports OpenAI Chat Completions and Gemini `generateContent` REST APIs via `httpx` when an API key is configured, and falls back cleanly to a deterministic clause-and-negation analyzer (`policypilot-rule-fallback-v1`) when no key is set.
    - Supports `compliant`, `non_compliant`, and `needs_review` (returning `needs_review` without inventing violations when active policy evidence is missing/insufficient or when proposal text contains ambiguous/TBD markers).
    - Persists `Evaluation` (`status`, `result`, `summary`, `model_name`, `duration_ms`, `error_message`, `completed_at`), `Violation` (`policy_chunk_id`, `severity` in `low`/`medium`/`high`/`critical`, `description`, `recommendation`), and sequential `ReasoningStep` rows (`step_order`, `step_type`, `content`).
    - Catches processing/validation failures and persists `status="failed"`, `error_message`, `duration_ms`, and an `"error"` reasoning step.
  - Created `tests/test_compliance_agent.py` testing `compliant`, `non_compliant`, `needs_review` (insufficient evidence), `needs_review` (ambiguous/TBD), `failed` (empty proposal text), and mocked OpenAI LLM JSON evaluation (including filtering out invalid/hallucinated `policy_chunk_id`s).
- **Files created:**
  - `app/agents/__init__.py`
  - `app/agents/compliance_agent.py`
  - `tests/test_compliance_agent.py`
- **Files modified:**
  - `app/config.py`
- **Commands executed:**
  - `.\venv\Scripts\python.exe -c "from sqlalchemy import inspect; ..."` (verified `evaluations`, `violations`, `reasoning_steps` MySQL schema)
  - `.\venv\Scripts\python.exe -m pytest -v`
- **Tests performed & actual results:**
  - `tests/test_auth.py::test_health_endpoint` — **PASSED**
  - `tests/test_auth.py::test_register_login_and_me_flow` — **PASSED**
  - `tests/test_compliance_agent.py::test_compliance_agent_outcomes_and_failure_scenarios` — **PASSED** (`compliant`, `non_compliant`, `needs_review` insufficient evidence, `needs_review` ambiguous, `failed`, and mocked LLM path)
  - `tests/test_policies.py::test_policy_crud_chunking_permissions_and_history_preservation` — **PASSED**
  - `tests/test_proposals.py::test_proposals_create_upload_validation_and_permissions` — **PASSED**
  - `tests/test_rbac.py::test_unauthenticated_requests_return_401` — **PASSED**
  - `tests/test_rbac.py::test_reviewer_and_admin_permissions` — **PASSED**
  - `tests/test_retrieval.py::test_policy_retrieval_ranking_active_filtering_and_limits` — **PASSED**
  - Total: `8 passed, 3 warnings in 9.87s`
- **Errors & fixes:**
  - Initial test run caught two issues: (1) `"encryption"` vs `"encrypt"` mismatch and missing-control heuristic firing on `"TBD"` drafts -> fixed by mapping synonymous control forms and skipping missing-control guesses on explicitly ambiguous drafts; (2) typo `}}` in the mocked LLM JSON string inside `tests/test_compliance_agent.py` -> fixed to `}`.
- **Current working state:** Core AI compliance evaluation engine is tested and persisting `evaluations`, `violations`, and `reasoning_steps` to MySQL. Next up is Step 7: Evaluation API endpoints (`POST /proposals/{proposal_id}/evaluate`, `GET /evaluations`, `GET /evaluations/{evaluation_id}`) and full end-to-end API tests.

---

## Milestone 8: Step 7 — Evaluation API Endpoints, History & End-to-End Testing

- **Date:** 2026-12-16
- **What was implemented:**
  - Added evaluation request/response schemas (`EvaluationRequest`, `ViolationResponse`, `ReasoningStepResponse`, `EvaluationSummaryResponse`, `EvaluationDetailResponse`) in `app/schemas.py`.
  - Created `app/routers/evaluations.py` and mounted it in `app/main.py`:
    - `POST /proposals/{proposal_id}/evaluate` (`201`): enforces owner-or-admin access, accepts optional `{top_k, category}` body, invokes `run_compliance_evaluation`, and returns complete evaluation details (`violations` enriched with `policy_name`/`section_ref`, plus ordered `reasoning_steps`).
    - `GET /evaluations`: lists evaluation history scoped to the current user's proposals (or all proposals for `admin`), filterable by `proposal_id`, `result`, and `status`.
    - `GET /evaluations/{evaluation_id}`: returns complete evaluation details (`401` unauthenticated, `403` for other reviewers, `404` if missing).
  - Created `.gitignore` excluding `.env`, `venv/`, `__pycache__/`, `.pytest_cache/`, and `.coverage`.
  - Created `tests/test_evaluations.py` covering the full end-to-end flow (Register -> Login -> Create Policy -> Create Proposal -> Retrieve Policies -> Evaluate Proposal -> View Evaluation History), all 3 outcomes (`compliant`, `non_compliant`, `needs_review`), `401`, `403`, `404`, and `422`.
- **Files created:**
  - `app/routers/evaluations.py`
  - `tests/test_evaluations.py`
  - `.gitignore`
- **Files modified:**
  - `app/schemas.py`
  - `app/main.py`
- **Commands executed:**
  - `.\venv\Scripts\python.exe -m pytest -v`
- **Tests performed & actual results:**
  - `tests/test_auth.py::test_health_endpoint` — **PASSED**
  - `tests/test_auth.py::test_register_login_and_me_flow` — **PASSED**
  - `tests/test_compliance_agent.py::test_compliance_agent_outcomes_and_failure_scenarios` — **PASSED**
  - `tests/test_evaluations.py::test_end_to_end_evaluation_workflow_outcomes_and_permissions` — **PASSED**
  - `tests/test_policies.py::test_policy_crud_chunking_permissions_and_history_preservation` — **PASSED**
  - `tests/test_proposals.py::test_proposals_create_upload_validation_and_permissions` — **PASSED**
  - `tests/test_rbac.py::test_unauthenticated_requests_return_401` — **PASSED**
  - `tests/test_rbac.py::test_reviewer_and_admin_permissions` — **PASSED**
  - `tests/test_retrieval.py::test_policy_retrieval_ranking_active_filtering_and_limits` — **PASSED**
  - Total: `9 passed, 3 warnings in 10.37s`
- **Errors & fixes:** None.
- **Current working state:** All core backend MVP features are complete, tested against the MySQL `policypilot` database, and ready for hackathon demonstration.
