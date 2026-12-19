"""Comprehensive unit tests for app/services/ai_assist.py and app/services/chunking.py."""

from __future__ import annotations

import json

import httpx
import pytest

from app.config import settings
from app.services.ai_assist import (
    _call_llm_json,
    draft_proposal_from_prompt,
    extract_rules_from_policy_doc,
    rewrite_clause_with_ai,
    synthesize_studio_rule,
)
from app.services.chunking import split_policy_text


class _FakeResponse:
    def __init__(self, payload: dict, status_code: int = 200):
        self._payload = payload
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            req = httpx.Request("POST", "https://api.example.com/v1?key=SECRET_KEY_123")
            resp = httpx.Response(self.status_code, request=req)
            raise httpx.HTTPStatusError("Upstream error", request=req, response=resp)

    def json(self) -> dict:
        return self._payload


def test_call_llm_json_openai_gemini_and_error_fallback(monkeypatch):
    # OpenAI success
    monkeypatch.setattr(settings, "llm_provider", "openai")
    monkeypatch.setattr(settings, "openai_api_key", "sk-test-openai-key-1234567890")
    monkeypatch.setattr(settings, "llm_model", "gpt-4o-mini")
    monkeypatch.setattr(
        httpx,
        "post",
        lambda *_a, **_kw: _FakeResponse(
            {"choices": [{"message": {"content": json.dumps({"title": "AI Title", "raw_text": "Clause 1"})}}]}
        ),
    )
    res_openai = _call_llm_json("sys", {"prompt": "hi"})
    assert res_openai is not None
    assert res_openai[0]["title"] == "AI Title"

    draft_llm = draft_proposal_from_prompt("Draft a vendor agreement")
    assert draft_llm["title"] == "AI Title"
    assert draft_llm["model_name"] == "gpt-4o-mini"

    # Gemini success
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", "AIzaFakeGeminiKey1234567890")
    monkeypatch.setattr(settings, "llm_model", "gemini-3.5-flash-lite")
    monkeypatch.setattr(
        httpx,
        "post",
        lambda *_a, **_kw: _FakeResponse(
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "rewritten_text": "Compliant clause.",
                                            "explanation": "Fixed.",
                                            "title": "Synth Rule",
                                            "citation": "POL-9",
                                            "severity": "warning",
                                            "triggers": ["bad phrase"],
                                            "suggestedFix": "Good phrase.",
                                            "rationale": "Why.",
                                            "rules": [
                                                {
                                                    "title": "Extracted",
                                                    "citation": "EXT-01",
                                                    "severity": "warning",
                                                    "triggers": ["plaintext"],
                                                    "suggested_fix": "Encrypt it.",
                                                    "rationale": "Security.",
                                                }
                                            ],
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ]
            }
        ),
    )
    rw_llm = rewrite_clause_with_ai("Bad clause", rule_citation="R-01")
    assert rw_llm["rewritten_text"] == "Compliant clause."

    synth_llm = synthesize_studio_rule("Flag bad phrases")
    assert synth_llm["title"] == "Synth Rule"
    assert synth_llm["severity"] == "warning"
    assert "LLM" in synth_llm["engineLabel"]

    ext_llm = extract_rules_from_policy_doc("Sec", "sec.txt", "Encrypt all data.")
    assert len(ext_llm) == 1
    assert ext_llm[0]["title"] == "Extracted"

    # Error returns None cleanly (no exception propagated)
    monkeypatch.setattr(httpx, "post", lambda *_a, **_kw: _FakeResponse({}, status_code=500))
    assert _call_llm_json("sys", {"prompt": "fail"}) is None


def test_ai_assist_fallback_branches(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "fallback")

    # Draft fallback branches
    assert "Clinical" in draft_proposal_from_prompt("HIPAA patient triage")["title"]
    assert "SaaS" in draft_proposal_from_prompt("Enterprise SaaS vendor DPA")["title"]
    assert "Remote Work" in draft_proposal_from_prompt("General office policy")["title"]

    # Rewrite fallback branches (template + each keyword heuristic + generic)
    r_tpl = rewrite_clause_with_ai("1. Security: Bad.", rule_citation="R-1", suggested_template="Use AES-256.")
    assert r_tpl["rewritten_text"] == "1. Security: Use AES-256."
    assert "consent banner" in rewrite_clause_with_ai("May record without consent")["rewritten_text"].lower()
    assert "zero-data-retention" in rewrite_clause_with_ai("Paste into public ai chatbot")["rewritten_text"].lower()
    assert "twenty-four (24) hours" in rewrite_clause_with_ai("Notify breach in 14 days")["rewritten_text"].lower()
    assert "tls 1.3" in rewrite_clause_with_ai("Serve over http:// plaintext")["rewritten_text"].lower()
    assert "prior written approval" in rewrite_clause_with_ai("Unusual clause text", rule_citation="POL-X")["rewritten_text"].lower()

    # Synthesize fallback branches
    assert synthesize_studio_rule("Report security breach within 24 hours")["citation"] == "GDPR Art. 33(1)"
    assert synthesize_studio_rule("Block AI model training after 30 days")["citation"] == "CORP-SEC-09"
    assert synthesize_studio_rule("Require TLS encryption over http")["severity"] == "warning"
    assert synthesize_studio_rule("Control sub-processor data transfer")["citation"] == "GDPR Art. 28(2) & Art. 44"
    assert synthesize_studio_rule("General unspecified policy")["citation"] == "POLICY-CUSTOM-01"

    # Extract rules fallback branches covering all categories + generic long/short lines
    policy_doc = "\n".join(
        [
            "1. Confirm any security breach notification within 24 hours.",
            "2. Obtain explicit consent before any call recording or transcript.",
            "3. Never submit confidential text to a public AI chatbot or model training.",
            "4. Notify before any sub-processor transfer to a third country.",
            "5. Enforce TLS encryption and prohibit plaintext or USB password sharing.",
            "6. Every vendor invoice must match the purchase order and approved budget line item.",
        ]
    )
    extracted = extract_rules_from_policy_doc("Global Policy", "global.txt", policy_doc)
    assert len(extracted) == 6
    titles = " | ".join(r["title"] for r in extracted)
    assert "Breach" in titles
    assert "Consent" in titles
    assert "Safe AI" in titles
    assert "Transfer" in titles
    assert "Security Control" in titles
    assert extracted[-1]["title"].endswith("...")

    # Empty policy text returns []
    assert extract_rules_from_policy_doc("Empty", "empty.txt", "   ") == []


def test_chunking_validation_headings_and_long_paragraphs():
    with pytest.raises(ValueError, match="empty"):
        split_policy_text("   \n\n  ")
    with pytest.raises(ValueError, match="at least 100"):
        split_policy_text("Valid policy text.", max_chars=50)

    # Headings-only fallback
    headings_only = split_policy_text("# Title Only\n\nSection 1: Overview")
    assert len(headings_only) == 1
    assert headings_only[0].chunk_index == 0

    # Mixed headings, merging within same section, flushing on new section, long sentences & ultra-long word
    long_word = "X" * 240
    long_sentence = " ".join(["clause"] * 45) + "."
    doc = (
        "# Heading One\n"
        "First short sentence.\n\n"
        "Second short paragraph in same section.\n\n"
        "Section 2: Detailed Rules\n"
        f"{long_sentence}\n\n"
        f"Intro before long word. {long_word} trailing words.\n\n"
        "Tiny sentence A. " + ("Word " * 25) + "end. " + ("More " * 25) + "done."
    )
    chunks = split_policy_text(doc, max_chars=120)
    assert len(chunks) >= 6
    assert all(len(c.content) <= 120 for c in chunks)
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    assert any(c.section_ref == "Heading One" for c in chunks)
    assert any(c.section_ref and "Section 2" in c.section_ref for c in chunks)
