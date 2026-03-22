from __future__ import annotations

import argparse
import os
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import psycopg
from psycopg.types.json import Json
from sentence_transformers import SentenceTransformer

from common import OpenProjectClient, build_auth_from_env, extract_id_from_href, load_env


@dataclass
class KnowledgeRow:
    issue_id: str
    title: str
    summary: str
    detail: str
    tags: list[str]
    parameters: dict[str, Any]
    document_text: str
    source_updated_at: str | None
    indexed_at: datetime
    embedding: list[float] | None = None


@dataclass
class EmbeddingConfig:
    model_id: str
    device: str
    batch_size: int
    max_seq_length: int
    document_prefix: str


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Sync OpenProject work packages into knowledge table and optionally embed document_text"
    )
    parser.add_argument(
        "--embedding-mode",
        choices=["missing", "all", "none"],
        default=os.getenv("EMBEDDING_MODE", "missing"),
        help="missing: only rows without embedding, all: re-embed all rows, none: skip embedding",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress progress logs",
    )
    return parser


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


def build_embedding_config() -> EmbeddingConfig:
    model_id = os.getenv("EMBEDDING_MODEL_ID", "cl-nagoya/ruri-v3-310m")
    device = os.getenv("EMBEDDING_DEVICE", "cpu")
    batch_size = int(os.getenv("EMBEDDING_BATCH_SIZE", "8"))
    max_seq_length = int(os.getenv("EMBEDDING_MAX_SEQ_LENGTH", "1024"))
    document_prefix = os.getenv("EMBEDDING_DOCUMENT_PREFIX", "検索文書: ")
    return EmbeddingConfig(
        model_id=model_id,
        device=device,
        batch_size=batch_size,
        max_seq_length=max_seq_length,
        document_prefix=document_prefix,
    )


def summarize_description(description_raw: str, fallback: str) -> str:
    for line in description_raw.splitlines():
        text = line.strip()
        if not text:
            continue
        if text.startswith("##") or text.startswith("-"):
            continue
        return text[:240]
    return fallback[:240]


def build_rows(op_client: OpenProjectClient) -> list[KnowledgeRow]:
    projects = op_client.get_all_projects()
    project_by_id = {str(p.get("id")): p for p in projects}

    work_packages = op_client.list_collection("/api/v3/work_packages", initial_params={"pageSize": 100})
    now = datetime.now(timezone.utc)

    rows: list[KnowledgeRow] = []
    for wp in work_packages:
        wp_id = str(wp.get("id", "")).strip()
        if not wp_id:
            continue

        title = str(wp.get("subject", "")).strip()
        description_raw = (wp.get("description", {}) or {}).get("raw") or ""

        project_href = ((wp.get("_links", {}) or {}).get("project", {}) or {}).get("href", "")
        project_id = extract_id_from_href(project_href) or ""
        project = project_by_id.get(project_id, {})

        params = {
            "project_id": project_id,
            "project_identifier": project.get("identifier", ""),
            "project_name": project.get("name", ""),
            "self_href": ((wp.get("_links", {}) or {}).get("self", {}) or {}).get("href", ""),
        }

        summary = summarize_description(description_raw, fallback=title)
        doc_text = f"{title}\n\n{description_raw}".strip()

        rows.append(
            KnowledgeRow(
                issue_id=wp_id,
                title=title,
                summary=summary,
                detail=description_raw,
                tags=[],
                parameters=params,
                document_text=doc_text,
                source_updated_at=wp.get("updatedAt"),
                indexed_at=now,
            )
        )

    return rows


def fetch_existing_issue_ids(conn: psycopg.Connection[Any]) -> set[str]:
    with conn.cursor() as cur:
        cur.execute("SELECT issue_id FROM knowledge;")
        return {row[0] for row in cur.fetchall()}


def fetch_issue_ids_with_embedding(conn: psycopg.Connection[Any]) -> set[str]:
    with conn.cursor() as cur:
        cur.execute("SELECT issue_id FROM knowledge WHERE embedding IS NOT NULL;")
        return {row[0] for row in cur.fetchall()}


def fetch_embedding_column_dimension(conn: psycopg.Connection[Any]) -> int | None:
    sql = """
    SELECT format_type(a.atttypid, a.atttypmod)
    FROM pg_attribute a
    JOIN pg_class c ON c.oid = a.attrelid
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE c.relname = 'knowledge'
      AND n.nspname = 'public'
      AND a.attname = 'embedding'
      AND a.attnum > 0
      AND NOT a.attisdropped;
    """
    with conn.cursor() as cur:
        cur.execute(sql)
        row = cur.fetchone()
    if not row or not row[0]:
        return None

    text = str(row[0])
    match = re.search(r"vector\((\d+)\)", text)
    if not match:
        return None
    return int(match.group(1))


def vector_literal(values: list[float] | None) -> str | None:
    if values is None:
        return None
    return "[" + ",".join(f"{v:.8f}" for v in values) + "]"


def encode_document_embeddings(rows: list[KnowledgeRow], config: EmbeddingConfig, quiet: bool = False) -> int:
    if not rows:
        return 0

    if not quiet:
        print(
            "[INFO] Loading embedding model: {} (device={})".format(
                config.model_id,
                config.device,
            )
        )
    model = SentenceTransformer(config.model_id, device=config.device)
    model.max_seq_length = config.max_seq_length

    if not quiet:
        print(f"[INFO] Encoding {len(rows)} documents...")

    texts = [f"{config.document_prefix}{row.document_text}" for row in rows]
    vectors = model.encode(
        texts,
        batch_size=config.batch_size,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=not quiet,
    )

    for idx, row in enumerate(rows):
        row.embedding = vectors[idx].tolist()

    if not quiet:
        print(f"[OK] Encoded {len(rows)} documents")

    return len(rows)


def upsert_rows(conn: psycopg.Connection[Any], rows: Iterable[KnowledgeRow]) -> tuple[int, int]:
    existing_ids = fetch_existing_issue_ids(conn)
    inserted = 0
    updated = 0

    sql = """
    INSERT INTO knowledge (
      issue_id,
      title,
      summary,
      detail,
      tags,
      parameters,
      document_text,
            embedding,
      source_updated_at,
      indexed_at
    )
        VALUES (%(issue_id)s, %(title)s, %(summary)s, %(detail)s, %(tags)s, %(parameters)s, %(document_text)s,
                        %(embedding)s::vector,
            %(source_updated_at)s, %(indexed_at)s)
    ON CONFLICT (issue_id)
    DO UPDATE SET
      title = EXCLUDED.title,
      summary = EXCLUDED.summary,
      detail = EXCLUDED.detail,
      tags = EXCLUDED.tags,
      parameters = EXCLUDED.parameters,
      document_text = EXCLUDED.document_text,
            embedding = COALESCE(EXCLUDED.embedding, knowledge.embedding),
      source_updated_at = EXCLUDED.source_updated_at,
      indexed_at = EXCLUDED.indexed_at;
    """

    with conn.cursor() as cur:
        for row in rows:
            cur.execute(
                sql,
                {
                    "issue_id": row.issue_id,
                    "title": row.title,
                    "summary": row.summary,
                    "detail": row.detail,
                    "tags": Json(row.tags),
                    "parameters": Json(row.parameters),
                    "document_text": row.document_text,
                    "embedding": vector_literal(row.embedding),
                    "source_updated_at": row.source_updated_at,
                    "indexed_at": row.indexed_at,
                },
            )
            if row.issue_id in existing_ids:
                updated += 1
            else:
                inserted += 1

    conn.commit()
    return inserted, updated


def run() -> None:
    args = build_parser().parse_args()
    
    load_env()

    op_base_url = os.getenv("OPENPROJECT_BASE_URL", "http://localhost:8080")
    db_url = build_db_url()
    embedding_config = build_embedding_config()

    if not args.quiet:
        print(f"[INFO] Connecting to OpenProject at {op_base_url}")
    op_client = OpenProjectClient(base_url=op_base_url, auth=build_auth_from_env())

    if not args.quiet:
        print("[INFO] Fetching work packages from OpenProject...")
    rows = build_rows(op_client)
    if not rows:
        print("[WARN] No work packages fetched from OpenProject.")
        return

    if not args.quiet:
        print(f"[OK] Fetched {len(rows)} work packages")

    if not args.quiet:
        print(f"[INFO] Connecting to PostgreSQL at {db_url}")
    with psycopg.connect(db_url) as conn:
        ids_with_embedding = fetch_issue_ids_with_embedding(conn)
        if not args.quiet:
            print(f"[INFO] Found {len(ids_with_embedding)} rows with existing embeddings")

        if args.embedding_mode != "none":
            if args.embedding_mode == "all":
                target_rows = rows
            else:
                target_rows = [row for row in rows if row.issue_id not in ids_with_embedding]

            if target_rows:
                if not args.quiet:
                    print(
                        "[INFO] Embedding {} rows with model={} device={} batch_size={} max_seq_length={}".format(
                            len(target_rows),
                            embedding_config.model_id,
                            embedding_config.device,
                            embedding_config.batch_size,
                            embedding_config.max_seq_length,
                        )
                    )
                encoded_count = encode_document_embeddings(target_rows, embedding_config, quiet=args.quiet)
                output_dim = len(target_rows[0].embedding or [])
                schema_dim = fetch_embedding_column_dimension(conn)
                if schema_dim is not None and schema_dim != output_dim:
                    raise RuntimeError(
                        "embedding dimension mismatch: schema={} model={}. "
                        "Set EMBEDDING_DIM={} and re-run scripts/init_knowledge_db.py (or migrate column).".format(
                            schema_dim,
                            output_dim,
                            output_dim,
                        )
                    )
                if not args.quiet:
                    print(f"[OK] Embedded {encoded_count} rows, output_dim={output_dim}")
            else:
                if not args.quiet:
                    print("[INFO] No rows required embedding update (all have embeddings)")

        if not args.quiet:
            print("[INFO] Upserting rows into knowledge table...")
        inserted, updated = upsert_rows(conn, rows)
        if not args.quiet:
            print(f"[OK] Upserted rows: inserted={inserted}, updated={updated}")

    print(
        "[OK] Synced work packages into knowledge table. "
        f"inserted={inserted}, updated={updated}, embedding_mode={args.embedding_mode}"
    )


if __name__ == "__main__":
    run()
