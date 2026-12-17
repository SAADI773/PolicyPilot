"""PolicyPilot - Streamlit MVP.   Run:  streamlit run app.py"""
import time
from datetime import datetime

import streamlit as st
from dotenv import load_dotenv

load_dotenv()

from agents import (PolicyAgent, WorkerAgent, llm_available,  # noqa: E402
                    overall_status, sample_draft, find_contradictions)

st.set_page_config(page_title="PolicyPilot", page_icon="🛡️", layout="wide")
st.markdown("""
<style>
:root {
    --navy: #101D35; --navy-light: #172B4D;
    --teal: #0F766E; --teal-dark: #115E59; --teal-muted: #6B9691; --teal-soft: #ECF7F6;
    --background: #F4F7FB; --white: #FFFFFF; --text: #172B4D; --muted: #64748B;
    --border: #E2E8F0; --input-border: #CBD5E1; --sidebar-text: #F1F5F9;
}

/* MAIN */
.stApp { background-color: var(--background) !important; color: var(--text) !important; font-family: sans-serif; }
.block-container { max-width: 1200px; padding-top: 2.5rem; padding-bottom: 3rem; }
header[data-testid="stHeader"] { background-color: transparent; }
h1 { color: var(--navy) !important; font-weight: 800 !important; letter-spacing: -1px; }
h2, h3 { color: var(--navy) !important; font-weight: 700 !important; }
.stApp p, .stApp .stMarkdown, .stApp label,
.stApp [data-testid="stWidgetLabel"] { color: var(--text) !important; }

/* SIDEBAR */
section[data-testid="stSidebar"] { background-color: var(--navy) !important; }
.stApp section[data-testid="stSidebar"] :is(p, label, span, h1, h2, h3, .stMarkdown, [data-testid="stWidgetLabel"]) {
    color: var(--sidebar-text) !important;
}
.stApp section[data-testid="stSidebar"] div[data-baseweb="select"] :is(div, span) { color: var(--text) !important; }

/* BUTTONS */
.stApp :is([data-testid="stButton"], [data-testid="stFormSubmitButton"], [data-testid="stDownloadButton"]) > button {
    background-color: var(--teal) !important;
    border: 1px solid var(--teal) !important;
    border-radius: 10px !important;
    font-size: 15px !important;
    font-weight: 700 !important;
    min-height: 44px !important;
    padding: 10px 20px !important;
}
.stApp :is([data-testid="stButton"], [data-testid="stFormSubmitButton"], [data-testid="stDownloadButton"]) > button:not(:disabled):hover {
    background-color: var(--teal-dark) !important;
    border-color: var(--teal-dark) !important;
}
.stApp :is([data-testid="stButton"], [data-testid="stFormSubmitButton"], [data-testid="stDownloadButton"]) > button:disabled {
    background-color: var(--teal-muted) !important;
    border-color: var(--teal-muted) !important;
    opacity: 1 !important;
    cursor: not-allowed !important;
}
.stApp :is([data-testid="stButton"], [data-testid="stFormSubmitButton"], [data-testid="stDownloadButton"]) button,
.stApp :is([data-testid="stButton"], [data-testid="stFormSubmitButton"], [data-testid="stDownloadButton"]) button * {
    color: var(--white) !important;
    -webkit-text-fill-color: var(--white) !important;
}

/* INPUTS */
.stApp :is([data-testid="stTextInputRootElement"], [data-testid="stTextAreaRootElement"], [data-testid="stNumberInputContainer"]) {
    background-color: var(--white) !important;
    border: 1px solid var(--input-border) !important;
    border-radius: 9px !important;
}
.stApp :is([data-testid="stTextInputRootElement"], [data-testid="stTextAreaRootElement"], [data-testid="stNumberInputContainer"]):focus-within {
    border-color: var(--teal) !important;
}
.stApp input, .stApp textarea {
    background-color: var(--white) !important;
    color: var(--text) !important;
    -webkit-text-fill-color: var(--text) !important;
}
.stApp input::placeholder, .stApp textarea::placeholder {
    color: var(--muted) !important;
    -webkit-text-fill-color: var(--muted) !important;
    opacity: 1 !important;
}
.stApp div[data-baseweb="select"] > div {
    background-color: var(--white) !important;
    border-color: var(--input-border) !important;
    border-radius: 9px !important;
}

/* TOGGLES */
.stApp [data-testid="stCheckbox"] label:has(input[role="switch"]) > span + div { background-color: #94A3B8 !important; }
.stApp [data-testid="stCheckbox"] label:has(input[role="switch"]:checked) > span + div { background-color: var(--teal) !important; }
.stApp [data-testid="stCheckbox"] label:has(input[role="switch"]) > span + div > div { background-color: var(--white) !important; }

/* METRICS */
div[data-testid="stMetric"] {
    background-color: var(--white) !important;
    padding: 18px;
    border: 1px solid var(--border);
    border-radius: 12px;
}
.stApp [data-testid="stMetricLabel"] p { color: var(--muted) !important; }
.stApp [data-testid="stMetricValue"] { color: var(--navy) !important; font-weight: 700 !important; }

/* TABS */
.stApp .stTabs [data-baseweb="tab"] p { color: var(--muted) !important; font-weight: 600; }
.stApp .stTabs [data-baseweb="tab"][aria-selected="true"] p { color: var(--teal) !important; }

/* ALERTS */
.stApp div[data-testid="stAlert"] {
    background-color: var(--teal-soft) !important;
    border: 1px solid var(--teal) !important;
    border-radius: 12px !important;
}
.stApp div[data-testid="stAlert"] :is([data-testid="stAlertContainer"], [data-baseweb="notification"]) {
    background-color: transparent !important;
}
.stApp div[data-testid="stAlert"] :is(p, li, span, [data-testid="stMarkdownContainer"]) {
    color: var(--text) !important;
    -webkit-text-fill-color: var(--text) !important;
}
.stApp div[data-testid="stAlert"] svg { color: var(--teal) !important; }

/* EXPANDERS, DIVIDERS, LINKS */
div[data-testid="stExpander"] {
    background-color: var(--white) !important;
    border: 1px solid var(--border) !important;
    border-radius: 10px !important;
}
.stApp section[data-testid="stSidebar"] div[data-testid="stExpander"] { background-color: var(--navy-light) !important; }
hr { border-color: var(--border) !important; }
.stApp a { color: var(--teal) !important; }

/* MOBILE */
@media screen and (max-width: 768px) {
    .block-container { padding: 1.5rem 1rem 3rem 1rem; }
    h1 { font-size: 2rem !important; }
    h2 { font-size: 1.5rem !important; }
    .stApp div[data-testid="stButton"] > button { width: 100%; }
}
</style>
""", unsafe_allow_html=True)

NA = "Not Applicable"
ICON = {"Pass": "✅", "Violation": "❌", "Needs Review": "⚠️", NA: "➖"}
SEV_ORDER = {"High": 0, "Medium": 1, "Low": 2}

ss = st.session_state
for key, default in {"draft": "", "results": None, "status": None, "elapsed": None,
                     "run_check": False, "pending_draft": None, "history": []}.items():
    ss.setdefault(key, default)

# Must happen BEFORE the text_area widget is created
if ss.pending_draft is not None:
    ss.draft = ss.pending_draft
    ss.pending_draft = None

# ------------------------------------------------------------ sidebar
with st.sidebar:
    st.header("⚙️ Settings")
    has_key = llm_available()
    use_llm = st.toggle("Use Groq (real AI)", value=has_key, disabled=not has_key)
    if not has_key:
        st.caption("Demo mode: offline rule-based checks. Add GROQ_API_KEY in .env to use Groq.")
    show_na = st.toggle("Show non-applicable rules", value=False)
    if st.button("Load sample proposal (with deliberate problems)"):
        ss.pending_draft = sample_draft()
        ss.results = ss.status = None
        st.rerun()
    hist_box = st.container()

worker = WorkerAgent(use_llm)
policy = PolicyAgent(use_llm)


def run_check():
    results, start = [], time.time()
    try:
        with st.status("Checking against the knowledge base…", expanded=True) as box:
            for kind, payload in policy.check(ss.draft):
                if kind == "progress":
                    st.write(payload)
                else:
                    results.append(payload)
                    if payload["outcome"] != NA:
                        st.write(f"{ICON[payload['outcome']]} {payload['id']} "
                                 f"({payload['source']} {payload['section']}): {payload['outcome']}")
            box.update(label="Check complete", state="complete", expanded=False)
    except Exception as e:  # never show a false "Compliant" when something fails
        ss.results = ss.status = None
        st.error(f"The check failed: {e}. No verdict was produced. Please retry.")
        return
    ss.results = results
    ss.status = overall_status(results)
    ss.elapsed = time.time() - start
    ss.history.append({
        "time": datetime.now().strftime("%H:%M:%S"), "status": ss.status,
        "violations": sum(r["outcome"] == "Violation" for r in results)})


def build_report(draft, results, status):
    lines = ["# PolicyPilot Compliance Report",
             f"Generated: {datetime.now():%Y-%m-%d %H:%M}", "",
             f"**Overall status: {status}**", "", "## Reasoning trail"]
    for r in results:
        if r["outcome"] != NA:
            lines.append(f"- {r['id']} ({r['source']} {r['section']}): **{r['outcome']}**. {r['explanation']}")
    lines += ["", "## Findings"]
    for r in results:
        if r["outcome"] in ("Violation", "Needs Review"):
            lines += [f"### {r['id']} - {r['outcome']} ({r['severity']})",
                      f"- Rule ({r['source']} {r['section']}): {r['rule_text']}",
                      f"- Draft passage: {r['passage']}",
                      f"- Suggested fix: {r['fix']}", ""]
    lines += ["## Draft checked", "```", draft, "```", "",
              "_Decision support only. Not legal advice. Confirm high-stakes decisions with a human._"]
    return "\n".join(lines)


# ------------------------------------------------------------ header + input
st.title("🛡️ PolicyPilot")
st.caption("AI-Powered Compliance, Made Simple · Draft → Verify → Show → Fix")
st.info("Decision support only, not legal advice. For high-stakes decisions, have a human confirm.", icon="ℹ️")

st.subheader("1. Draft")
c1, c2 = st.columns([4, 1])
prompt = c1.text_input("Ask the Worker Agent to draft",
                       placeholder="Draft a proposal to onboard Vendor X for $250,000",
                       label_visibility="collapsed")
if c2.button("✍️ Draft", disabled=not prompt, use_container_width=True):
    try:
        with st.spinner("Worker Agent is drafting…"):
            ss.pending_draft = worker.draft(prompt)
        ss.results = ss.status = None
        st.rerun()
    except Exception as e:
        st.error(f"Drafting failed: {e}")

st.text_area("Proposal draft (paste text or edit)", key="draft", height=260)

_bad = find_contradictions(ss.draft)
if _bad:
    st.warning(
        "⚠️ **Contradictory line(s) in the draft:** they say something is already done but also mark it "
        "[PENDING]. A reader could believe it is done. Please fix the wording.\n\n"
        + "\n".join(f"- `{l[:140]}`" for l in _bad))

if st.button("🔍 Check Compliance", type="primary", disabled=not ss.draft.strip()):
    ss.run_check = True
if ss.run_check:
    ss.run_check = False
    run_check()

with hist_box:  # drawn after the check so the newest run is included
    if ss.history:
        st.subheader("🕑 History (this session)")
        for h in reversed(ss.history[-5:]):
            st.caption(f"{h['time']} · {h['status']} · {h['violations']} violation(s)")

# ------------------------------------------------------------ results
if ss.results is not None:
    results, status = ss.results, ss.status
    st.subheader("2. Result")

    if status == "Compliant":
        st.success("✅ **Compliant**: no violations found against the rules checked.")
    elif status == "Violations Found":
        st.error("❌ **Violations Found**: see the findings below.")
    elif status == "Needs Review":
        st.warning("⚠️ **Needs Review**: some checks need a human decision.")
    else:
        st.info("➖ **Out of Scope**: no rule in the knowledge base covers this document.")

    applicable = [r for r in results if r["outcome"] != NA]
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Rules checked", len(applicable))
    m2.metric("Violations", sum(r["outcome"] == "Violation" for r in results))
    m3.metric("Needs review", sum(r["outcome"] == "Needs Review" for r in results))
    m4.metric("Time", f"{ss.elapsed:.1f}s")

    tab_trail, tab_find, tab_rules = st.tabs(["🧭 Reasoning Trail", "🔎 Findings", "📚 Applicable Rules"])

    with tab_trail:
        for r in results:
            if r["outcome"] == NA and not show_na:
                continue
            st.markdown(f"{ICON[r['outcome']]} **{r['id']}**: checked against "
                        f"*{r['source']} {r['section']}* → **{r['outcome']}**")
            st.caption(r["explanation"])

    with tab_find:
        findings = sorted([r for r in results if r["outcome"] in ("Violation", "Needs Review")],
                          key=lambda r: SEV_ORDER[r["severity"]])
        if not findings:
            st.success("No findings. All applicable rules passed.")
        for r in findings:
            with st.expander(f"{ICON[r['outcome']]} {r['id']} · {r['outcome']} · {r['severity']} severity · "
                             f"{r['source']} {r['section']}"):
                left, right = st.columns(2)
                left.markdown("**Draft passage**")
                left.text(r["passage"] or "(none)")
                right.markdown("**Rule text**")
                right.text(r["rule_text"])
                st.markdown(f"**Why:** {r['explanation']}")
                st.markdown(f"**Suggested fix:** {r['fix']}")

    with tab_rules:
        st.dataframe(
            [{"Rule": r["id"], "Source": r["source"], "Section": r["section"],
              "Severity": r["severity"], "Outcome": f"{ICON[r['outcome']]} {r['outcome']}"}
             for r in results if show_na or r["outcome"] != NA],
            hide_index=True)

    # --------------------------------------------------- fix + export
    a, b = st.columns(2)
    if status in ("Violations Found", "Needs Review"):
        if a.button("🪄 Auto-fix with Worker Agent", type="primary", use_container_width=True):
            try:
                with st.spinner("Worker Agent is revising the draft…"):
                    ss.pending_draft = worker.revise(ss.draft, results)
                ss.run_check = True
                st.rerun()
            except Exception as e:
                st.error(f"Auto-fix failed: {e}")
    b.download_button("📄 Download report (.md)", data=build_report(ss.draft, results, status),
                      file_name="compliance_report.md", use_container_width=True)
