# PolicyPilot — Render Deployment & Frontend Integration Guide

> **Note:** Replace `<RENDER_PUBLIC_URL>` with your live Render service URL (for example, `https://policypilot-api.onrender.com`) once Render finishes deploying.

---

## Part 1: Render Web Service Configuration

### 1. Service Settings
- **Repository:** `https://github.com/SAADI773/PolicyPilot`
- **Branch:** `backend-policypilot`
- **Root Directory:** *(leave blank if repo root contains `app/` and `requirements.txt`, or set to the backend subfolder if applicable)*
- **Runtime:** `Python 3` (`PYTHON_VERSION=3.12.8` recommended on Render; also tested locally on `3.14.7`)
- **Instance Type:** `Free`
- **Build Command:**
  ```bash
  pip install -r requirements.txt
  ```
- **Start Command:**
  ```bash
  uvicorn app.main:app --host 0.0.0.0 --port $PORT
  ```
- **Health Check Path:** `/health`

*(Alternatively, `render.yaml` is included in the project root so Render Blueprints can pre-fill these settings automatically.)*

### 2. Required Environment Variables in Render
Never commit `.env` or secrets to GitHub. Set these in **Render Dashboard → Environment**:

| Key | Value / Example | Notes |
| --- | --- | --- |
| `PYTHON_VERSION` | `3.12.8` | Ensures consistent Python wheel compatibility |
| `DB_HOST` | `<your-tidb-gateway-host>` | TiDB Cloud Starter host (Singapore) |
| `DB_PORT` | `4000` | TiDB MySQL-compatible port |
| `DB_USER` | `<your-tidb-username>` | TiDB Cloud username |
| `DB_PASSWORD` | `<your-tidb-password>` | TiDB Cloud password (Secret) |
| `DB_NAME` | `policypilot` | Target database |
| `DB_SSL_ENABLED` | `true` | Enables TLS encryption |
| `DB_SSL_CA` | `isrgrootx1.pem` | Bundled root CA certificate in repo root |
| `DB_SSL_VERIFY_IDENTITY` | `true` | Verifies TiDB server hostname |
| `JWT_SECRET_KEY` | `<strong-random-hex-secret>` | Generate via Render or `openssl rand -hex 32` |
| `JWT_ALGORITHM` | `HS256` | JWT signing algorithm |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | Token lifetime in minutes |
| `CORS_ORIGINS` | `http://localhost:5173,http://localhost:3000` | Update to include Muntaha's deployed frontend origin once live |
| `LLM_PROVIDER` | `auto` | Uses OpenAI/Gemini if key is set, else deterministic fallback |
| `OPENAI_API_KEY` | `<optional-openai-key>` | Optional; omit to use built-in fallback |
| `LLM_MODEL` | `gpt-4o-mini` | Optional model name |
| `LLM_TIMEOUT_SECONDS` | `30` | HTTP timeout for LLM API calls |

### 3. Updating CORS When Muntaha's Frontend Is Deployed
In `app/main.py`, `CORSMiddleware` reads `CORS_ORIGINS`:
- By default, `CORS_ORIGINS` is `http://localhost:5173,http://localhost:3000` with `allow_credentials=True` (wildcard `*` is never combined with `allow_credentials=True`).
- Once Muntaha deploys her frontend (for example on Vercel or Netlify), update `CORS_ORIGINS` in Render Environment to include her exact origin(s), comma-separated (no trailing slash):
  ```text
  https://policypilot-frontend.vercel.app,http://localhost:5173,http://localhost:3000
  ```
  Render will redeploy automatically and allow those explicit origins with credentials enabled.

---

## Part 2: Frontend Integration Guide (For Muntaha)

### 1. Base URL & Interactive Docs
- **Public Backend Base URL:** `<RENDER_PUBLIC_URL>` *(do NOT use `127.0.0.1:8000` or `localhost:8000`)*
- **Swagger UI Docs:** `<RENDER_PUBLIC_URL>/docs`
- **OpenAPI JSON:** `<RENDER_PUBLIC_URL>/openapi.json`

### 2. Frontend Environment Variable
In your frontend `.env` / hosting settings (Vercel, Netlify, etc.):
- **Vite / React:**
  ```env
  VITE_API_BASE_URL=<RENDER_PUBLIC_URL>
  ```
- **Next.js:**
  ```env
  NEXT_PUBLIC_API_BASE_URL=<RENDER_PUBLIC_URL>
  ```

### 3. Authentication Method (JWT Bearer)
1. Register (`POST /auth/register`) or log in (`POST /auth/login`).
2. Save `access_token` from the login response.
3. Send this header on every protected request:
   ```http
   Authorization: Bearer <access_token>
   ```
4. Note: `POST /auth/register` always creates users with `role: "reviewer"`. Admin-only actions (`POST /policies`, `PATCH /policies/{id}`, `DELETE /policies/{id}`, `GET /auth/users`) require a user with `role: "admin"`.

### 4. API Endpoint Reference

#### Health & Auth
- **`GET /health`** *(Public)*
  - Response `200`: `{"status": "ok", "database": "connected"}`
- **`POST /auth/register`** *(Public)*
  - Body JSON: `{"email": "user@example.com", "password": "min8charsPassword"}`
  - Response `201`: `{"id": "...", "email": "...", "role": "reviewer"}`
- **`POST /auth/login`** *(Public)*
  - Body JSON: `{"email": "user@example.com", "password": "min8charsPassword"}`
  - Response `200`:
    ```json
    {
      "access_token": "eyJ...",
      "token_type": "bearer",
      "user": { "id": "...", "email": "...", "role": "reviewer" }
    }
    ```
- **`GET /auth/me`** *(Bearer JWT)*
  - Response `200`: `{"id": "...", "email": "...", "role": "reviewer"}`
- **`GET /auth/users`** *(Admin JWT)*
  - Response `200`: `[{"id": "...", "email": "...", "role": "..."}]`

#### Policies
- **`POST /policies`** *(Admin JWT)*
  - Body JSON:
    ```json
    {
      "name": "Enterprise Security Policy",
      "category": "security",
      "version": "1.0",
      "effective_date": "2026-12-18",
      "is_active": true,
      "content": "# Section 1: Encryption\nAll customer PII must be encrypted at rest using AES-256.",
      "chunk_size": 800
    }
    ```
  - Response `201`: Policy object with `chunk_count` and `chunks: [{id, policy_id, section_ref, content, chunk_index}]`.
- **`GET /policies`** *(Bearer JWT)*
  - Optional query params: `category`, `include_inactive` *(admin only)*
  - Response `200`: Array of policy summaries (`id`, `name`, `category`, `version`, `effective_date`, `is_active`, `created_at`, `chunk_count`).
- **`GET /policies/{policy_id}`** *(Bearer JWT)*
  - Response `200`: Policy summary + `chunks` array.
- **`PATCH /policies/{policy_id}`** *(Admin JWT)*
  - Body JSON: any subset of `{name, category, version, effective_date, is_active, content, chunk_size}`.
  - Response `200`: Updated (or newly versioned) policy details with `archived_previous_policy_id` if old chunks were referenced by past violations.
- **`DELETE /policies/{policy_id}`** *(Admin JWT)*
  - Soft-deactivates the policy (`is_active: false`) to preserve audit history.

#### Proposals & Policy Matching
- **`POST /proposals`** *(Bearer JWT)*
  - Body JSON: `{"title": "Cloud Migration", "raw_text": "Proposal details..."}`
  - Response `201`: Proposal detail object (`id`, `user_id`, `title`, `raw_text`, `source_filename`, `structured_data`, `created_at`).
- **`POST /proposals/upload`** *(Bearer JWT, `multipart/form-data`)*
  - Form fields: `file` (`.txt`, `.md`, `.pdf`, or `.docx`, max 5 MB), optional `title`
  - Response `201`: Proposal detail object with extracted `raw_text` and `source_filename`.
- **`GET /proposals`** *(Bearer JWT)*
  - Reviewers receive their own proposals; admins receive all proposals (optional `user_id` filter).
- **`GET /proposals/{proposal_id}`** *(Bearer JWT, owner or admin)*
  - Response `200`: Proposal detail object.
- **`GET /proposals/{proposal_id}/matches`** *(Bearer JWT, owner or admin)*
  - Optional query params: `top_k` (1–50, default 5), `min_score` (0.0–1.0, default 0.01), `category`
  - Response `200`:
    ```json
    {
      "proposal_id": "...",
      "proposal_title": "...",
      "total_active_chunks_searched": 4,
      "matches": [
        {
          "policy_id": "...",
          "policy_name": "Enterprise Security Policy",
          "policy_category": "security",
          "policy_version": "1.0",
          "chunk_id": "...",
          "chunk_index": 0,
          "section_ref": "Section 1: Encryption",
          "content": "...",
          "score": 0.4215,
          "matched_terms": ["aes-256", "encrypt", "pii"]
        }
      ]
    }
    ```

#### Compliance Evaluation & History
- **`POST /proposals/{proposal_id}/evaluate`** *(Bearer JWT, owner or admin)*
  - Optional Body JSON: `{"top_k": 5, "category": "security"}` (body can be omitted `{}`)
  - Response `201`:
    ```json
    {
      "id": "...",
      "proposal_id": "...",
      "proposal_title": "...",
      "status": "completed",
      "result": "non_compliant",
      "summary": "Non-compliant: detected 1 policy violation(s)...",
      "model_name": "policypilot-rule-fallback-v1",
      "duration_ms": 18,
      "error_message": null,
      "created_at": "2026-12-18T11:30:00",
      "completed_at": "2026-12-18T11:30:00",
      "violation_count": 1,
      "violations": [
        {
          "id": "...",
          "policy_chunk_id": "...",
          "policy_id": "...",
          "policy_name": "Enterprise Security Policy",
          "section_ref": "Section 1: Encryption",
          "severity": "critical",
          "description": "...",
          "recommendation": "..."
        }
      ],
      "reasoning_steps": [
        {
          "id": "...",
          "step_order": 1,
          "step_type": "input_validation",
          "content": "...",
          "created_at": "2026-12-18T11:30:00"
        }
      ]
    }
    ```
  - Possible `result` values: `"compliant"`, `"non_compliant"`, `"needs_review"`.
  - Possible `severity` values: `"low"`, `"medium"`, `"high"`, `"critical"`.
- **`GET /evaluations`** *(Bearer JWT)*
  - Optional query params: `proposal_id`, `result`, `status`
  - Reviewers see evaluations for their own proposals; admins see all.
- **`GET /evaluations/{evaluation_id}`** *(Bearer JWT, owner or admin)*
  - Returns the full evaluation object with `violations` and ordered `reasoning_steps`.

### 5. Common HTTP Error Codes
- `400`: Invalid/empty uploaded file or unsupported file extension
- `401`: Missing, invalid, or expired JWT token (or wrong login credentials)
- `403`: Insufficient permissions (e.g., reviewer accessing admin route or another user's proposal/evaluation)
- `404`: Resource not found
- `409`: Email already registered (`POST /auth/register`)
- `413`: Uploaded file exceeds 5 MB limit
- `422`: Request validation error (check `detail` array)
