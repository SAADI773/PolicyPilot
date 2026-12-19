from collections import Counter
from dataclasses import dataclass
import math
import re

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import Policy, PolicyChunk

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has",
    "have", "in", "is", "it", "its", "of", "on", "or", "that", "the", "their",
    "this", "to", "was", "were", "will", "with", "we", "our", "all", "any",
    "can", "could", "should", "shall", "must", "may", "such", "into", "using",
}

TOKEN_PATTERN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


@dataclass
class RetrievedPolicyChunk:
    policy_id: str
    policy_name: str
    policy_category: str | None
    policy_version: str
    chunk_id: str
    chunk_index: int
    section_ref: str | None
    content: str
    score: float
    matched_terms: list[str]


@dataclass
class RetrievalResult:
    total_active_chunks: int
    matches: list[RetrievedPolicyChunk]


def _normalize_token(token: str) -> str:
    """Apply lightweight suffix normalization for better keyword matching."""
    if len(token) > 5 and token.endswith("ing"):
        return token[:-3]
    if len(token) > 4 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 4 and token.endswith("ed"):
        return token[:-2]
    if len(token) > 4 and token.endswith("es"):
        return token[:-2]
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def tokenize(text: str) -> list[str]:
    """Extract normalized lowercase terms from text, excluding stopwords and 1-char noise."""
    raw_tokens = TOKEN_PATTERN.findall(text.lower())
    tokens: list[str] = []
    for raw in raw_tokens:
        if len(raw) < 2 or raw in STOPWORDS:
            continue
        norm = _normalize_token(raw)
        if len(norm) >= 2 and norm not in STOPWORDS:
            tokens.append(norm)
    return tokens


def _cosine_similarity(
    vec_a: dict[str, float],
    vec_b: dict[str, float],
) -> float:
    if not vec_a or not vec_b:
        return 0.0
    dot = sum(weight * vec_b[term] for term, weight in vec_a.items() if term in vec_b)
    if dot <= 0.0:
        return 0.0
    norm_a = math.sqrt(sum(w * w for w in vec_a.values()))
    norm_b = math.sqrt(sum(w * w for w in vec_b.values()))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def retrieve_relevant_chunks(
    db: Session,
    query_text: str,
    top_k: int = 5,
    min_score: float = 0.01,
    category: str | None = None,
) -> RetrievalResult:
    """Rank active policy chunks by TF-IDF cosine similarity against query_text."""
    if top_k < 1:
        raise ValueError("top_k must be at least 1")
    if not query_text or not query_text.strip():
        return RetrievalResult(total_active_chunks=0, matches=[])

    query_stmt = (
        db.query(PolicyChunk, Policy)
        .join(Policy, PolicyChunk.policy_id == Policy.id)
        .filter(Policy.is_active.is_(True))
    )
    if category and category.strip():
        query_stmt = query_stmt.filter(
            func.lower(Policy.category) == category.strip().lower()
        )

    rows = query_stmt.all()
    total_chunks = len(rows)
    if total_chunks == 0:
        return RetrievalResult(total_active_chunks=0, matches=[])

    query_tokens = tokenize(query_text)
    if not query_tokens:
        return RetrievalResult(total_active_chunks=total_chunks, matches=[])

    doc_tokens_list: list[list[str]] = []
    doc_freq: Counter[str] = Counter()

    for chunk, policy in rows:
        keywords_text = " ".join(
            str(kw) for kw in (chunk.keywords or []) if str(kw).strip()
        )
        searchable_text = " ".join(
            part
            for part in (
                policy.name,
                chunk.section_ref or "",
                chunk.title or "",
                chunk.content,
                keywords_text,
            )
            if part
        )
        tokens = tokenize(searchable_text)
        doc_tokens_list.append(tokens)
        doc_freq.update(set(tokens))

    # Smooth IDF across active policy chunks
    idf: dict[str, float] = {
        term: math.log((total_chunks + 1) / (df + 1)) + 1.0
        for term, df in doc_freq.items()
    }

    query_counts = Counter(query_tokens)
    query_len = len(query_tokens)
    query_vec: dict[str, float] = {
        term: (count / query_len) * idf.get(term, 1.0)
        for term, count in query_counts.items()
    }
    query_term_set = set(query_counts.keys())

    scored: list[RetrievedPolicyChunk] = []
    for (chunk, policy), tokens in zip(rows, doc_tokens_list):
        if not tokens:
            continue
        doc_counts = Counter(tokens)
        doc_len = len(tokens)
        doc_vec = {
            term: (count / doc_len) * idf[term]
            for term, count in doc_counts.items()
        }

        score = _cosine_similarity(query_vec, doc_vec)
        if score < min_score:
            continue

        overlap = sorted(query_term_set.intersection(doc_counts.keys()))
        scored.append(
            RetrievedPolicyChunk(
                policy_id=policy.id,
                policy_name=policy.name,
                policy_category=policy.category,
                policy_version=policy.version,
                chunk_id=chunk.id,
                chunk_index=chunk.chunk_index,
                section_ref=chunk.section_ref,
                content=chunk.content,
                score=round(score, 4),
                matched_terms=overlap,
            )
        )

    scored.sort(key=lambda item: (-item.score, item.chunk_index, item.policy_name))
    return RetrievalResult(
        total_active_chunks=total_chunks,
        matches=scored[:top_k],
    )
