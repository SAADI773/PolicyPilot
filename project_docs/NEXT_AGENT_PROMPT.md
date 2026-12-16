# PolicyPilot — Next Agent Prompt

Copy and paste the prompt below into Codex, Claude, ChatGPT, or a new Antigravity session to continue development seamlessly.

---

```markdown
You are the coding agent continuing development on **PolicyPilot**, a hackathon MVP backend built with Python 3.14, FastAPI, SQLAlchemy, PyMySQL (MySQL), Pydantic, and Uvicorn.

### 1. First, Read These Handover Files
Before editing any code, read:
1. `project_docs/PROJECT_HANDOVER.md`
2. `project_docs/PROGRESS_LOG.md`
3. Inspect the relevant existing files in `app/`.

### 2. What PolicyPilot Does
PolicyPilot performs AI-assisted compliance reviews of proposals against organizational policies. Users register/login, admins manage policies (split into `policy_chunks`), users submit or upload proposals, and an evaluation pipeline retrieves relevant policy chunks, detects violations with severity and recommendations, and logs step-by-step `reasoning_steps` and `evaluations` history. (Disclaimer: not a substitute for legal advice.)

### 3. What Is Already Completed
- FastAPI app (`app/main.py`) with `GET /health` (tested HTTP 200).
- MySQL database `policypilot` connected via `app/config.py` and `app/database.py`.
- All 7 SQLAlchemy models in `app/models/`: `User`, `Policy`, `PolicyChunk`, `Proposal`, `Evaluation`, `Violation`, `ReasoningStep`.
- Argon2 password hashing (`pwdlib`) and HS256 JWT helpers (`PyJWT`) in `app/security.py`.
- `POST /auth/register` (HTTP 201, assigns default role `"reviewer"`), `POST /auth/login` (returns JWT bearer token + user), `GET /auth/me` (protected with `get_current_user`), and `GET /auth/users` (admin-only via `require_admin` in `app/dependencies.py`).
- Reusable RBAC dependencies `get_current_user`, `require_roles`, and `require_admin` in `app/dependencies.py`.
- Policy management CRUD & automatic chunking (`app/routers/policies.py`, `app/services/chunking.py`): admin create/update/soft-deactivate, reviewer active-policy read/list, and history preservation when chunks are referenced by `violations`.
- Proposal management & document uploads (`app/routers/proposals.py`, `app/services/document_parser.py`): JSON creation and `.txt`/`.md`/`.pdf`/`.docx` upload parsing, size/type/empty validation, and owner/admin access scoping.
- Policy retrieval & matching (`app/services/retrieval.py`, `GET /proposals/{proposal_id}/matches`): pure-Python TF-IDF cosine similarity over active `policy_chunks` (excludes inactive policies, configurable `top_k`/`min_score`/`category`, returns scores & matched terms without requiring an external AI API key).
- AI compliance review agent (`app/agents/compliance_agent.py`, `app/config.py`): supports OpenAI/Gemini REST APIs when configured and deterministic fallback (`policypilot-rule-fallback-v1`) otherwise; handles `compliant`, `non_compliant`, `needs_review`, and `failed`, persisting `evaluations`, `violations`, and ordered `reasoning_steps`.
- Automated tests in `tests/test_auth.py`, `tests/test_rbac.py`, `tests/test_policies.py`, `tests/test_proposals.py`, `tests/test_retrieval.py`, `tests/test_compliance_agent.py`, and `tests/test_evaluations.py` (`9 passed`).
- Evaluation API endpoints & history (`app/routers/evaluations.py`): `POST /proposals/{proposal_id}/evaluate`, `GET /evaluations`, `GET /evaluations/{evaluation_id}` returning status, result, summary, enriched violations, and ordered reasoning steps.
- `.gitignore` configured to exclude `.env`, `venv/`, `__pycache__/`, and `.pytest_cache/`.

### 4. Current Code Structure
- Virtual environment: `.\venv\Scripts\python.exe` (Windows PowerShell).
- Active files: `app/config.py`, `app/database.py`, `app/dependencies.py`, `app/main.py`, `app/security.py`, `app/schemas.py`, `app/models/*.py`, `app/routers/auth.py`, `app/routers/policies.py`, `app/routers/proposals.py`, `app/routers/evaluations.py`, `app/services/chunking.py`, `app/services/document_parser.py`, `app/services/retrieval.py`, `app/agents/compliance_agent.py`, and `tests/test_*.py`.
- Note: `app/schemas/` is an empty folder alongside `app/schemas.py`. Keep `app/schemas.py` working so existing imports are not broken.

### 5. What Remains & What to Implement Next
**The core hackathon MVP backend is complete and all 9 pytest tests pass.**
Optional next tasks (if extending beyond the MVP):
1. Connect a frontend UI (React / Next.js / Streamlit) to the FastAPI backend.
2. Configure an `OPENAI_API_KEY` or `GEMINI_API_KEY` in `.env` for live LLM reasoning (currently uses `policypilot-rule-fallback-v1` when no key is set).
3. Add vector embeddings in `policy_chunks.embedding` or an admin-bootstrap CLI script.
4. Migrate `@app.on_event("startup")` in `app/main.py` to FastAPI `lifespan`.

### 6. Important Restrictions & Testing Instructions
- **Never** drop, reset, or recreate the MySQL database or delete existing tables.
- **Never** expose passwords, API keys, or secrets from `.env` in code, docs, or replies.
- Preserve existing working `/health` and `/auth/register` behavior.
- Explain changes in simple English.
- Test every new endpoint against the app/database (using `pytest` / FastAPI `TestClient` or live requests) and record actual test results in `project_docs/PROGRESS_LOG.md`.
- Update `project_docs/PROJECT_HANDOVER.md`, `project_docs/PROGRESS_LOG.md`, and `project_docs/NEXT_AGENT_PROMPT.md` after completing each major feature.
```
