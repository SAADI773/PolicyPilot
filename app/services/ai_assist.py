import json
import logging
import re
import time

import httpx

from app.agents.compliance_agent import _resolve_llm_config
from app.config import settings
from app.services.compliance_helpers import sanitize_error

logger = logging.getLogger(__name__)

STOP_WORDS = {
    "the", "and", "for", "with", "that", "this", "must", "shall", "should", "never",
    "without", "from", "into", "any", "all", "not", "are", "will", "can", "may",
    "data", "customer", "company", "policy", "rule", "clause", "only", "when",
    "before", "after", "within", "more", "than", "using", "used", "allow", "allowed",
}


def _call_llm_json(system_prompt: str, user_payload: dict) -> tuple[dict, str] | None:
    """Call configured OpenAI or Gemini endpoint for strict JSON output. Returns None on fallback/failure."""
    provider, api_key, model_name = _resolve_llm_config()
    if provider not in {"openai", "gemini"} or not api_key:
        return None

    timeout = settings.llm_timeout_seconds
    user_prompt = json.dumps(user_payload)

    try:
        if provider == "openai":
            response = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model_name,
                    "response_format": {"type": "json_object"},
                    "temperature": 0.2,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
                timeout=timeout,
            )
            response.raise_for_status()
            raw_content = response.json()["choices"][0]["message"]["content"]
        else:
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model_name}:generateContent"
            )
            response = httpx.post(
                url,
                headers={"x-goog-api-key": api_key},
                json={
                    "contents": [
                        {"parts": [{"text": f"{system_prompt}\n\n{user_prompt}"}]}
                    ],
                    "generationConfig": {
                        "responseMimeType": "application/json",
                        "temperature": 0.2,
                    },
                },
                timeout=timeout,
            )
            response.raise_for_status()
            raw_content = response.json()["candidates"][0]["content"]["parts"][0]["text"]

        return json.loads(raw_content), model_name
    except Exception as exc:
        logger.warning("LLM assist call failed: %s", sanitize_error(exc))
        return None


def draft_proposal_from_prompt(prompt: str) -> dict:
    """Generate a realistic multi-clause draft proposal from a user prompt."""
    llm_res = _call_llm_json(
        system_prompt=(
            "You are PolicyPilot's Worker Agent. Draft a realistic multi-clause business policy or agreement "
            "based on the user's prompt so a compliance auditor can review it. "
            "Return strict JSON with keys: title (string), counterparty (string), raw_text (string with 4-6 newline-separated clauses)."
        ),
        user_payload={"prompt": prompt},
    )
    if llm_res:
        data, model_name = llm_res
        if data.get("title") and data.get("raw_text"):
            return {
                "title": str(data["title"]).strip()[:255],
                "counterparty": str(data.get("counterparty") or "Internal Review").strip()[:255],
                "raw_text": str(data["raw_text"]).strip(),
                "model_name": model_name,
            }

    q = prompt.lower()
    if any(k in q for k in ("hipaa", "clinical", "patient", "health")):
        return {
            "title": "Clinical AI Triage & Patient Data Policy",
            "counterparty": "Healthcare Operations & Legal",
            "raw_text": (
                "All patient intake calls and video consultations may be recorded without consent and stored for quality review.\n\n"
                "Clinicians may paste anonymized or draft patient triage notes into free-tier public AI chatbots to speed up summaries.\n\n"
                "Patient follow-up priority scores are determined solely by automated AI triage without clinician review.\n\n"
                "All clinical audit logs are encrypted with AES-256 at rest and TLS 1.3 in transit."
            ),
            "model_name": "policypilot-draft-fallback-v1",
        }

    if any(k in q for k in ("saas", "dpa", "vendor", "cloudvault", "sub-processor")):
        return {
            "title": "Enterprise SaaS Data Processing Agreement (DPA)",
            "counterparty": "Vendor Legal & InfoSec",
            "raw_text": (
                "Vendor shall notify Customer of any confirmed data breach within 14 days via quarterly newsletter.\n\n"
                "Vendor may transfer Customer Personal Data to sub-processors outside the EEA without prior written notice or Standard Contractual Clauses.\n\n"
                "Vendor may use Customer prompts and uploaded files to train public AI models and keep backups indefinitely after contract termination.\n\n"
                "All customer connections must use modern TLS 1.3 and AES-256 encryption across production storage."
            ),
            "model_name": "policypilot-draft-fallback-v1",
        }

    return {
        "title": "Employee Remote Work & AI Tool Policy (2026)",
        "counterparty": "HR, Legal & Engineering",
        "raw_text": (
            "Remote employees receive an annual $1,200 home office equipment stipend upon manager approval.\n\n"
            "Vendor may record employee onboarding and team calls without consent and retain transcripts indefinitely for analytics.\n\n"
            "Engineers may paste support tickets and salary spreadsheets into free-tier public AI chatbots for troubleshooting.\n\n"
            "Annual performance bonus outcomes are set by automated AI scoring without human manager review."
        ),
        "model_name": "policypilot-draft-fallback-v1",
    }


def rewrite_clause_with_ai(
    clause_text: str,
    rule_citation: str | None = None,
    rationale: str | None = None,
    suggested_template: str | None = None,
) -> dict:
    """Rewrite a single non-compliant clause into compliant wording."""
    llm_res = _call_llm_json(
        system_prompt=(
            "You are PolicyPilot's Compliance Rewrite Agent. Rewrite the provided clause so it complies "
            "with the cited rule while preserving the clause prefix/numbering and business intent. "
            "Return strict JSON with keys: rewritten_text (string), explanation (short plain-English string)."
        ),
        user_payload={
            "clause_text": clause_text,
            "rule_citation": rule_citation,
            "rationale": rationale,
            "suggested_template": suggested_template,
        },
    )
    if llm_res:
        data, model_name = llm_res
        if data.get("rewritten_text"):
            return {
                "original_text": clause_text,
                "rewritten_text": str(data["rewritten_text"]).strip(),
                "explanation": str(
                    data.get("explanation") or f"Revised clause to satisfy {rule_citation or 'active policy'}."
                ).strip(),
                "model_name": model_name,
            }

    prefix_match = re.match(r"^(\d+\.\s*[^:]+:\s*)", clause_text.strip())
    prefix = prefix_match.group(1) if prefix_match else ""

    if suggested_template and suggested_template.strip():
        rewritten = prefix + suggested_template.strip()
        explanation = f"Applied compliant template aligned with {rule_citation or 'policy requirement'}."
    else:
        lower = clause_text.lower()
        if "without consent" in lower or "record" in lower:
            rewritten = (
                prefix
                + "Automated recording or transcription shall display an explicit participant consent banner prior to capture, offer an opt-out control, and purge raw recordings within 30 calendar days."
            )
        elif "public ai" in lower or "chatbot" in lower or "model training" in lower:
            rewritten = (
                prefix
                + "Confidential data, customer PII, and internal records shall never be submitted to public AI tools or used for model training; only approved Enterprise Zero-Data-Retention endpoints with AES-256 encryption are permitted."
            )
        elif "14 days" in lower or "10 business days" in lower or "breach" in lower:
            rewritten = (
                prefix
                + "In the event of a confirmed Personal Data Breach, Processor shall notify Controller without undue delay and no later than twenty-four (24) hours after detection."
            )
        elif "http://" in lower or "unencrypted" in lower or "plaintext" in lower:
            rewritten = (
                prefix
                + "All data in transit must be encrypted using TLS 1.3 and data at rest protected with AES-256 encryption."
            )
        else:
            rewritten = (
                prefix
                + f"This clause is revised to require prior written approval, encryption safeguards, and strict adherence to {rule_citation or 'applicable compliance policies'}."
            )
        explanation = rationale or f"Revised wording to remediate risk under {rule_citation or 'active policy'}."

    return {
        "original_text": clause_text,
        "rewritten_text": rewritten,
        "explanation": explanation,
        "model_name": "policypilot-rewrite-fallback-v1",
    }


def synthesize_studio_rule(prompt_text: str) -> dict:
    """Convert a plain-English instruction into a structured Studio rule proposal."""
    llm_res = _call_llm_json(
        system_prompt=(
            "You are PolicyPilot's Rule Synthesizer. Convert the user's plain-English compliance rule "
            "into a structured rule proposal. Return strict JSON with keys: "
            "title (string), citation (string), severity ('violation'|'warning'), "
            "triggers (list of short lowercase phrases), suggestedFix (string), rationale (string)."
        ),
        user_payload={"prompt": prompt_text},
    )
    if llm_res:
        data, model_name = llm_res
        triggers = [str(t).strip().lower() for t in (data.get("triggers") or []) if str(t).strip()]
        severity = "warning" if str(data.get("severity", "")).lower() == "warning" else "violation"
        if data.get("title") and triggers and data.get("suggestedFix"):
            citation = str(data.get("citation") or "POLICY-CUSTOM-01").strip()
            command = "\n".join(
                [
                    "CREATE_POLICY_RULE {",
                    f'  id: "rule-{int(time.time()) % 100000}",',
                    f'  citation: "{citation}",',
                    f'  severity: "{severity}",',
                    f'  triggers: [{", ".join(json.dumps(t) for t in triggers)}],',
                    '  action: "FLAG_AND_SUGGEST_REWRITE"',
                    "}",
                ]
            )
            return {
                "engineLabel": "Policy Rule Synthesizer (LLM)",
                "title": str(data["title"]).strip()[:255],
                "citation": citation[:120],
                "severity": severity,
                "triggers": triggers[:10],
                "suggestedFix": str(data["suggestedFix"]).strip(),
                "rationale": str(data.get("rationale") or "Synthesized from your policy prompt.").strip(),
                "command": command,
                "model_name": model_name,
            }

    lower = prompt_text.lower()
    title = "Custom Policy Guardrail"
    citation = "POLICY-CUSTOM-01"
    severity = "violation"
    triggers = ["unapproved", "without notice", "unlimited retention"]
    suggested_fix = (
        "Clause revised to require explicit written approval, statutory timelines, and strict data protection controls."
    )
    rationale = (
        "Synthesized from your policy prompt to catch non-compliant wording before contract execution."
    )

    if any(k in lower for k in ("breach", "24 hour", "72 hour")):
        title = "Rapid Security Breach Escalation"
        citation = "GDPR Art. 33(1)"
        triggers = ["10 business days", "ten (10) business days", "14 days", "late breach"]
        suggested_fix = (
            "Vendor shall notify Controller within 24 hours of confirming any security incident or personal data breach."
        )
        rationale = "Ensures timely breach escalation ahead of statutory reporting windows."
    elif any(k in lower for k in ("training", "ai", "30 days")):
        title = "No AI Training & Prompt Data Erasure"
        citation = "CORP-SEC-09"
        triggers = ["model training", "train machine learning", "24 months", "twenty-four (24) months"]
        suggested_fix = (
            "Customer prompts and outputs shall never be used for model training and shall be purged within 30 days of termination."
        )
        rationale = "Protects proprietary and regulated inputs from unauthorized model training."
    elif any(k in lower for k in ("encrypt", "http", "tls")):
        title = "Modern Transport Security Check"
        citation = "SOC 2 CC6.1"
        severity = "warning"
        triggers = ["http://", "tls 1.0", "tls 1.1", "plaintext"]
        suggested_fix = "All endpoints and data transfers must enforce HTTPS with TLS 1.2+ / TLS 1.3."
        rationale = "Flags unencrypted or legacy transport references in technical clauses."
    elif any(k in lower for k in ("sub-processor", "transfer")):
        title = "Sub-Processor Notice & Data Localization"
        citation = "GDPR Art. 28(2) & Art. 44"
        triggers = ["without prior written notice", "third country", "singapore"]
        suggested_fix = (
            "Processor shall obtain 30 days prior written authorization before engaging any sub-processor or transferring data outside approved regions."
        )
        rationale = "Prevents unauthorized sub-processor delegation and unguarded regional transfers."

    command = "\n".join(
        [
            "CREATE_POLICY_RULE {",
            f'  id: "rule-{int(time.time()) % 100000}",',
            f'  citation: "{citation}",',
            f'  severity: "{severity}",',
            f'  triggers: [{", ".join(json.dumps(t) for t in triggers)}],',
            '  action: "FLAG_AND_SUGGEST_REWRITE"',
            "}",
        ]
    )
    return {
        "engineLabel": "Policy Rule Synthesizer",
        "title": title,
        "citation": citation,
        "severity": severity,
        "triggers": triggers,
        "suggestedFix": suggested_fix,
        "rationale": rationale,
        "command": command,
        "model_name": "policypilot-rule-fallback-v1",
    }


def extract_rules_from_policy_doc(
    agent_name: str,
    doc_name: str,
    raw_policy_text: str,
) -> list[dict]:
    """Extract structured Studio rules from a pasted/uploaded policy document."""
    llm_res = _call_llm_json(
        system_prompt=(
            "You are PolicyPilot's Policy Agent Builder. Extract up to 10 concrete compliance rules "
            "from the policy document. Return strict JSON with key 'rules', a list of objects with keys: "
            "title, citation, severity ('violation'|'warning'), triggers (list of lowercase phrases), "
            "suggested_fix (string), rationale (string)."
        ),
        user_payload={"agent_name": agent_name, "doc_name": doc_name, "text": raw_policy_text[:12000]},
    )
    if llm_res:
        data, _ = llm_res
        rules = data.get("rules") or []
        parsed: list[dict] = []
        for idx, r in enumerate(rules[:12], start=1):
            triggers = [str(t).strip().lower() for t in (r.get("triggers") or []) if str(t).strip()]
            if r.get("title") and triggers and r.get("suggested_fix"):
                parsed.append(
                    {
                        "title": str(r["title"]).strip()[:255],
                        "citation": str(r.get("citation") or f"{agent_name.upper().replace(' ', '-')}-{idx:02d}")[:120],
                        "severity": "warning" if str(r.get("severity", "")).lower() == "warning" else "violation",
                        "triggers": triggers[:8],
                        "suggested_fix": str(r["suggested_fix"]).strip(),
                        "rationale": str(r.get("rationale") or f"Required by {agent_name} ({doc_name}).").strip(),
                    }
                )
        if parsed:
            return parsed

    lines = [
        re.sub(r"^[\d.\-*•]+\s*", "", ln).strip()
        for ln in re.split(r"\n+", raw_policy_text)
    ]
    source_lines = [ln for ln in lines if len(ln) >= 16] or ([raw_policy_text.strip()] if raw_policy_text.strip() else [])
    prefix = re.sub(r"\s+", "-", agent_name.upper()).strip("-") or "POLICY"

    generated: list[dict] = []
    for idx, line in enumerate(source_lines[:12], start=1):
        lower = line.lower()
        if any(k in lower for k in ("breach", "incident", "24 hour", "72 hour")):
            generated.append(
                {
                    "title": f"{agent_name}: Breach Notification Rule",
                    "citation": f"{prefix}-{idx:02d}",
                    "severity": "violation",
                    "triggers": ["10 business days", "ten (10) business days", "14 days", "delayed breach"],
                    "suggested_fix": line,
                    "rationale": f'Violates {agent_name} policy: "{line}"',
                }
            )
        elif any(k in lower for k in ("consent", "record", "transcript")):
            generated.append(
                {
                    "title": f"{agent_name}: Recording & Consent Rule",
                    "citation": f"{prefix}-{idx:02d}",
                    "severity": "violation",
                    "triggers": ["without consent", "record employee", "record calls", "indefinitely"],
                    "suggested_fix": line,
                    "rationale": f'Violates {agent_name} policy: "{line}"',
                }
            )
        elif any(k in lower for k in ("public ai", "chatbot", "model training", "train")):
            generated.append(
                {
                    "title": f"{agent_name}: Safe AI & No-Training Rule",
                    "citation": f"{prefix}-{idx:02d}",
                    "severity": "violation",
                    "triggers": ["public ai", "free-tier", "chatbot", "model training", "train machine learning"],
                    "suggested_fix": line,
                    "rationale": f'Violates {agent_name} policy: "{line}"',
                }
            )
        elif any(k in lower for k in ("sub-processor", "transfer", "third country")):
            generated.append(
                {
                    "title": f"{agent_name}: Transfer & Sub-Processor Rule",
                    "citation": f"{prefix}-{idx:02d}",
                    "severity": "violation",
                    "triggers": ["without prior written notice", "third country", "singapore", "unapproved sub-processor"],
                    "suggested_fix": line,
                    "rationale": f'Violates {agent_name} policy: "{line}"',
                }
            )
        elif any(k in lower for k in ("encrypt", "tls", "http", "password", "usb")):
            generated.append(
                {
                    "title": f"{agent_name}: Security Control Rule",
                    "citation": f"{prefix}-{idx:02d}",
                    "severity": "warning",
                    "triggers": ["http://", "tls 1.0", "tls 1.1", "unencrypted", "share passwords", "usb"],
                    "suggested_fix": line,
                    "rationale": f'Violates {agent_name} security policy: "{line}"',
                }
            )
        else:
            tokens = [
                w
                for w in re.sub(r"[^a-z0-9\s-]", " ", lower).split()
                if len(w) >= 4 and w not in STOP_WORDS
            ]
            unique_kw = list(dict.fromkeys(tokens))[:4] or ["unapproved"]
            short_title = f"{line[:44].strip()}..." if len(line) > 46 else line
            generated.append(
                {
                    "title": short_title,
                    "citation": f"{prefix}-{idx:02d}",
                    "severity": "violation",
                    "triggers": unique_kw,
                    "suggested_fix": line,
                    "rationale": f'Required by {agent_name} ({doc_name}): "{line}"',
                }
            )

    return generated
