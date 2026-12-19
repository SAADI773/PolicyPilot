# PolicyPilot: MVP setup (Streamlit)

## Files
- app.py          UI (run this)
- agents.py       Worker Agent + Policy Agent + status logic
- demo_checks.py  offline rule-based checker (Demo mode)
- rules.py        20 sample procurement rules (PRD Appendix A)
- requirements.txt, .env.example, .gitignore

## Run
    pip install -r requirements.txt
    streamlit run app.py          (Windows: py -m pip install -r requirements.txt, then py -m streamlit run app.py)

## Modes
- Demo mode (default): no key needed, offline rule-based checks.
- Groq mode: copy .env.example to .env and set GROQ_API_KEY. Never commit .env.

## Demo flow
1. Sidebar: Load sample proposal -> Check Compliance -> red "Violations Found"
2. Auto-fix -> items that need real approvals stay "[PENDING]" -> "Needs Review"
3. A human replaces the placeholders with real evidence -> Check again -> "Compliant"

Sample rules are illustrative, not real regulations or legal advice.
