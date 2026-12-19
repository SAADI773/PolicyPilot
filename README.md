# 🛡️ PolicyPilot

**AI-Powered Compliance, Made Simple.** Draft → Verify → Show → Fix.

PolicyPilot checks a business proposal against a set of rules, flags violations *before* they become problems, and shows the full reasoning trail so the result can be trusted. This repo is a working **MVP demo** built with Streamlit, for the procurement domain.

> **Decision support only.** Not legal advice. Rules in this repo are illustrative samples, not real regulations. A human should confirm high-stakes decisions.

## What it does

| Component | Role |
|---|---|
| **Worker Agent** | Drafts a proposal from a short prompt, and revises it (Auto-fix) from the Policy Agent's findings. It never invents approvals: anything that needs real evidence is written as `[PENDING: ...]`. |
| **Policy Agent** | Checks the draft against 20 sample procurement rules and returns Pass / Violation / Needs Review per rule, with severity, the cited rule, the draft passage and a suggested fix. |
| **Transparent UI** | Status badge, Reasoning Trail, Findings (draft passage next to rule text), Applicable Rules table, report download. |

**Statuses:** `Compliant` · `Violations Found` · `Needs Review` · `Out of Scope` (no rule covers the document, so a false "Compliant" is never shown).

**Trust features:** every violation must cite a real rule (validated in code), `[PENDING]` is never treated as done, rules whose trigger is absent are marked Not Applicable by code, and contradictory lines ("approved" + `[PENDING]`) trigger a warning.

## Demo flow (about 2 minutes)

1. Sidebar → **Load sample proposal** → **Check Compliance** → red *Violations Found*.
2. Open **Findings** to see the draft passage beside the exact rule text.
3. **Auto-fix** → the Worker fixes what it can; real approvals stay `[PENDING]` → *Needs Review*.
4. A human replaces the placeholders with real evidence → **Check** again → green *Compliant*.
5. Try random text (e.g. a lunch menu) → *Out of Scope*.

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py          # Windows: py -m streamlit run app.py
```

- **Demo mode** (default): no key needed, offline keyword-based checks.
- **Groq mode:** copy `.env.example` to `.env` and set `GROQ_API_KEY`. Never commit `.env`.

## Deploy on Streamlit Community Cloud

1. Push this repo to GitHub (files in the repo root).
2. share.streamlit.io → **Create app** → pick the repo, branch `main`, main file `app.py`.
3. **Advanced settings → Secrets:**
   ```toml
   GROQ_API_KEY = "your_key"
   POLICYPILOT_MODEL = "openai/gpt-oss-120b"
   ```
4. Deploy. Do not upload real confidential documents to a public demo.

## Project structure

```
app.py           Streamlit UI
agents.py        Worker Agent, Policy Agent, status logic, guards
demo_checks.py   Offline rule-based checker (Demo mode) + rule trigger logic
rules.py         20 sample procurement rules (PRD Appendix A)
requirements.txt Python dependencies
.env.example     Template for your API key (copy to .env)
```

## Known limitations (MVP)

- Text input only: no PDF/DOCX upload, no admin rule upload, no rule versioning yet.
- History lives only in the browser session; there is no persistent audit log or user accounts.
- Demo mode is keyword-based; Groq mode depends on the model and can vary between runs.
- Accuracy targets from the PRD (recall, false alarms) have not been measured on a test set yet.
- Draft text is sent to the Groq API in AI mode.

## Roadmap

**Phase 1: Now (demo / MVP, done)**
- Worker Agent + Policy Agent, 20 sample procurement rules, Groq or offline Demo mode
- Status badge, Reasoning Trail, Findings, Applicable Rules, `.md` report download
- Honesty guards: no invented approvals, `[PENDING]` is never "done", Out of Scope instead of false Compliant

**Phase 2: Next ~1 month (make it measurable and persistent)**
- Seeded-violation test set (20 to 30 proposals) to measure recall and false alarms against the PRD targets (90% / 10%)
- PDF and DOCX upload (FR-3), PDF report export (FR-17)
- Persistent audit history in a database (FR-21)
- Wrap `agents.py` in a FastAPI service so any frontend can call it (`POST /check`)
- Prompt-injection test cases; tune prompts from reviewer feedback

**Phase 3: Before a real launch (production)**
- Login and roles: employee, reviewer, admin
- Admin rule upload with sections, indexing, retrieval and rule versions (FR-19, FR-20)
- Real regulations and company policies instead of sample rules
- Production frontend (React/Next.js) on top of the API; Streamlit stays as an internal tool if useful
- Private hosting, encryption at rest, and a data-privacy agreement with the AI provider
- Human comment / override on findings, recorded in the audit log (FR-22)
