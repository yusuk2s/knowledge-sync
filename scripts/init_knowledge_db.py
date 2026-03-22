from __future__ import annotations

import argparse
import os
import sys

import psycopg

from common import load_env


def build_db_url() -> str:
    explicit = os.getenv("KNOWLEDGE_DB_URL")
    if explicit:
        return explicit

    user = os.getenv("KNOWLEDGE_DB_USER", "knowledge")
    password = os.getenv("KNOWLEDGE_DB_PASSWORD", "knowledge")
    host = os.getenv("KNOWLEDGE_DB_HOST", "localhost")
    port = os.getenv("KNOWLEDGE_DB_PORT", "5432")
    db_name = os.getenv("KNOWLEDGE_DB_NAME", "knowledge")
    return f"postgresql://{user}:{password}@{host}:{port}/{db_name}"


def embedding_dim() -> int:
    raw = os.getenv("EMBEDDING_DIM", "384")
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError("EMBEDDING_DIM must be an integer.") from exc

    if value <= 0:
        raise ValueError("EMBEDDING_DIM must be > 0.")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Initialize PostgreSQL knowledge schema with pgvector support"
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress progress logs",
    )
    return parser


def log(message: str, quiet: bool) -> None:
    if not quiet:
        print(message)


def run() -> None:
    args = build_parser().parse_args()
    
    load_env()

    db_url = build_db_url()
    dim = embedding_dim()

    log(f"[INFO] Initializing knowledge schema at {db_url}", args.quiet)
    with psycopg.connect(db_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            log("[INFO] Creating extensions: vector, pg_trgm", args.quiet)
            cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
            cur.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")
            log("[OK] Extensions created", args.quiet)

            log(f"[INFO] Creating knowledge table with embedding dimension={dim}", args.quiet)
            cur.execute(
                f"""
                CREATE TABLE IF NOT EXISTS knowledge (
                  id BIGSERIAL PRIMARY KEY,
                  issue_id TEXT NOT NULL UNIQUE,
                  title TEXT NOT NULL,
                  summary TEXT NOT NULL DEFAULT '',
                  detail TEXT NOT NULL DEFAULT '',
                  tags JSONB NOT NULL DEFAULT '[]'::jsonb,
                  parameters JSONB NOT NULL DEFAULT '{{}}'::jsonb,
                  document_text TEXT NOT NULL DEFAULT '',
                  embedding VECTOR({dim}),
                  source_updated_at TIMESTAMPTZ,
                  indexed_at TIMESTAMPTZ,
                  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                """
            )
            log("[OK] Knowledge table created", args.quiet)

            log("[INFO] Creating trigger for auto-updated_at", args.quiet)
            cur.execute(
                """
                CREATE OR REPLACE FUNCTION touch_updated_at()
                RETURNS TRIGGER AS $$
                BEGIN
                  NEW.updated_at = NOW();
                  RETURN NEW;
                END;
                $$ LANGUAGE plpgsql;
                """
            )

            cur.execute("DROP TRIGGER IF EXISTS trg_knowledge_updated_at ON knowledge;")
            cur.execute(
                """
                CREATE TRIGGER trg_knowledge_updated_at
                BEFORE UPDATE ON knowledge
                FOR EACH ROW
                EXECUTE FUNCTION touch_updated_at();
                """
            )
            log("[OK] Trigger created", args.quiet)

            log("[INFO] Creating indexes", args.quiet)
            cur.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_knowledge_issue_id
                ON knowledge (issue_id);
                """
            )
            log("  - idx_knowledge_issue_id (issue_id)", args.quiet)

            cur.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_knowledge_source_updated_at
                ON knowledge (source_updated_at DESC);
                """
            )
            log("  - idx_knowledge_source_updated_at (source_updated_at DESC)", args.quiet)

            cur.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_knowledge_tags
                ON knowledge
                USING GIN (tags jsonb_path_ops);
                """
            )
            log("  - idx_knowledge_tags (tags JSONB GIN)", args.quiet)

            cur.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_knowledge_document_text_trgm
                ON knowledge
                USING GIN (document_text gin_trgm_ops);
                """
            )
            log("  - idx_knowledge_document_text_trgm (document_text trigram)", args.quiet)

            cur.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_knowledge_embedding
                ON knowledge
                USING ivfflat (embedding vector_cosine_ops)
                WITH (lists = 100);
                """
            )
            log(f"  - idx_knowledge_embedding (embedding {dim}-dim IVFFlat)", args.quiet)
            log("[OK] All indexes created", args.quiet)

    print("[OK] Knowledge schema is ready.")


if __name__ == "__main__":
    run()
