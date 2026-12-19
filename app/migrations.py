import logging

from sqlalchemy import Engine, inspect, text

logger = logging.getLogger(__name__)

# Additive columns added to align the backend with the PolicyPilot frontend.
# Maps table_name -> list of (column_name, sqlite_ddl, mysql_ddl)
_ADDITIVE_COLUMNS: dict[str, list[tuple[str, str, str]]] = {
    "users": [
        ("full_name", "VARCHAR(255)", "VARCHAR(255) NULL"),
        ("organization", "VARCHAR(255)", "VARCHAR(255) NULL"),
        ("plan", "VARCHAR(50) NOT NULL DEFAULT 'Team Pro'", "VARCHAR(50) NOT NULL DEFAULT 'Team Pro'"),
        ("monthly_rewrite_credits_used", "INTEGER NOT NULL DEFAULT 0", "INT NOT NULL DEFAULT 0"),
    ],
    "policies": [
        ("code", "VARCHAR(100)", "VARCHAR(100) NULL"),
        ("tags", "JSON", "JSON NULL"),
        ("updated_at", "DATETIME", "DATETIME NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
    ],
    "policy_chunks": [
        ("title", "VARCHAR(255)", "VARCHAR(255) NULL"),
        ("keywords", "JSON", "JSON NULL"),
        ("compliant_template", "TEXT", "TEXT NULL"),
        ("rationale", "TEXT", "TEXT NULL"),
        ("severity", "VARCHAR(20)", "VARCHAR(20) NULL"),
    ],
    "proposals": [
        ("counterparty", "VARCHAR(255)", "VARCHAR(255) NULL"),
        ("author", "VARCHAR(100)", "VARCHAR(100) NULL"),
        ("regulations", "JSON", "JSON NULL"),
    ],
    "evaluations": [
        ("compliance_score", "INTEGER", "INT NULL"),
        ("verification_hash", "VARCHAR(64)", "VARCHAR(64) NULL"),
        ("agent_messages", "JSON", "JSON NULL"),
        ("parent_evaluation_id", "VARCHAR(36)", "CHAR(36) NULL"),
        ("original_result", "VARCHAR(20)", "VARCHAR(20) NULL"),
        ("original_score", "INTEGER", "INT NULL"),
        ("review_complete", "BOOLEAN NOT NULL DEFAULT 0", "TINYINT(1) NOT NULL DEFAULT 0"),
        ("reviewed_at", "DATETIME", "DATETIME NULL"),
        ("reviewed_by", "VARCHAR(36)", "CHAR(36) NULL"),
    ],
    "violations": [
        ("clause_id", "VARCHAR(64)", "VARCHAR(64) NULL"),
        ("section", "VARCHAR(100)", "VARCHAR(100) NULL"),
        ("title", "VARCHAR(255)", "VARCHAR(255) NULL"),
        ("original_text", "TEXT", "TEXT NULL"),
        ("suggested_fix", "TEXT", "TEXT NULL"),
        ("confidence", "FLOAT", "FLOAT NULL"),
        ("score_impact", "INTEGER", "INT NULL"),
        ("review_status", "VARCHAR(20) NOT NULL DEFAULT 'open'", "VARCHAR(20) NOT NULL DEFAULT 'open'"),
        ("edited_text", "TEXT", "TEXT NULL"),
        ("decision_note", "TEXT", "TEXT NULL"),
        ("reviewed_by", "VARCHAR(36)", "CHAR(36) NULL"),
        ("reviewed_by_email", "VARCHAR(255)", "VARCHAR(255) NULL"),
        ("reviewed_at", "DATETIME", "DATETIME NULL"),
    ],
    "reasoning_steps": [
        ("clause_id", "VARCHAR(64)", "VARCHAR(64) NULL"),
        ("violation_id", "VARCHAR(64)", "VARCHAR(64) NULL"),
        ("section", "VARCHAR(100)", "VARCHAR(100) NULL"),
        ("retrieved_doc", "VARCHAR(255)", "VARCHAR(255) NULL"),
        ("verdict", "VARCHAR(32)", "VARCHAR(32) NULL"),
        ("confidence", "FLOAT", "FLOAT NULL"),
        ("latency_ms", "INTEGER", "INT NULL"),
        ("rag_passage", "TEXT", "TEXT NULL"),
    ],
}


def ensure_schema_columns(engine: Engine) -> list[str]:
    """Idempotently add missing columns to existing tables (MySQL/TiDB & SQLite safe)."""
    added: list[str] = []
    dialect_name = engine.dialect.name
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())

    with engine.begin() as conn:
        for table_name, columns in _ADDITIVE_COLUMNS.items():
            if table_name not in existing_tables:
                continue
            existing_cols = {col["name"] for col in inspector.get_columns(table_name)}
            for col_name, sqlite_ddl, mysql_ddl in columns:
                if col_name in existing_cols:
                    continue
                col_ddl = sqlite_ddl if dialect_name == "sqlite" else mysql_ddl
                stmt = f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_ddl}"
                try:
                    conn.execute(text(stmt))
                    added.append(f"{table_name}.{col_name}")
                    logger.info("Added missing column %s.%s", table_name, col_name)
                except Exception as exc:  # pragma: no cover - defensive for managed DB drift
                    logger.warning("Could not add column %s.%s: %s", table_name, col_name, exc)

        # Widen evaluations.result from ENUM to VARCHAR(20) on MySQL/TiDB so
        # newer result values like 'out_of_scope' can be persisted safely.
        if dialect_name != "sqlite" and "evaluations" in existing_tables:
            eval_cols = {col["name"]: col for col in inspector.get_columns("evaluations")}
            result_col = eval_cols.get("result")
            if result_col is not None:
                col_type_str = str(result_col.get("type", "")).upper()
                is_already_wide_varchar = (
                    "VARCHAR" in col_type_str
                    and getattr(result_col.get("type"), "length", 0) >= 20
                )
                if not is_already_wide_varchar:
                    try:
                        conn.execute(
                            text("ALTER TABLE evaluations MODIFY COLUMN result VARCHAR(20) NULL")
                        )
                        added.append("evaluations.result:VARCHAR(20)")
                        logger.info("Modified evaluations.result to VARCHAR(20) NULL")
                    except Exception as exc:  # pragma: no cover - defensive for managed DB drift
                        logger.warning("Could not modify evaluations.result: %s", exc)

    return added
