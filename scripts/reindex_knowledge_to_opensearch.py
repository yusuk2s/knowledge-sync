from __future__ import annotations

import argparse
import os
from dataclasses import dataclass
from typing import Any

import psycopg
from opensearchpy import OpenSearch, helpers

from common import extract_id_from_href, load_env


INDEX_SETTINGS: dict[str, Any] = {
    "number_of_shards": 1,
    "number_of_replicas": 0,
    "refresh_interval": "30s",
    "index": {"knn": True},
    "analysis": {
        "analyzer": {
            "folding_analyzer": {
                "type": "custom",
                "tokenizer": "standard",
                "filter": ["lowercase", "asciifolding"],
            }
        }
    },
}


@dataclass
class ExtractedMetadata:
    attachments: list[dict[str, str]]
    related_links: list[dict[str, str]]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Reindex knowledge rows from PostgreSQL into OpenSearch")
    parser.add_argument(
        "--opensearch-url",
        default=os.getenv("OPENSEARCH_URL", "http://localhost:9200"),
        help="OpenSearch URL",
    )
    parser.add_argument(
        "--index-name",
        default=os.getenv("OPENSEARCH_INDEX_NAME", "openproject_work_packages_v1"),
        help="OpenSearch index name",
    )
    parser.add_argument(
        "--recreate-index",
        action="store_true",
        help="Drop and recreate OpenSearch index before indexing",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Limit number of rows for debugging (0 means all)",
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


def embedding_dim() -> int:
    raw = os.getenv("EMBEDDING_DIM", "768")
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError("EMBEDDING_DIM must be an integer.") from exc
    if value <= 0:
        raise ValueError("EMBEDDING_DIM must be > 0.")
    return value


def build_index_mappings(dim: int) -> dict[str, Any]:
    return {
        "dynamic": "strict",
        "properties": {
            "work_package_id": {"type": "keyword"},
            "project_id": {"type": "keyword"},
            "project_identifier": {"type": "keyword"},
            "project_name": {
                "type": "text",
                "analyzer": "folding_analyzer",
                "fields": {"keyword": {"type": "keyword", "ignore_above": 256}},
            },
            "title": {
                "type": "text",
                "analyzer": "folding_analyzer",
                "fields": {"keyword": {"type": "keyword", "ignore_above": 256}},
                "copy_to": ["search_text"],
            },
            "summary": {
                "type": "text",
                "analyzer": "folding_analyzer",
                "copy_to": ["search_text"],
            },
            "description": {
                "type": "text",
                "analyzer": "folding_analyzer",
                "copy_to": ["search_text"],
            },
            "tags": {"type": "keyword", "copy_to": ["search_text"]},
            "attachments": {
                "type": "nested",
                "properties": {
                    "filename": {
                        "type": "text",
                        "analyzer": "folding_analyzer",
                        "fields": {"keyword": {"type": "keyword", "ignore_above": 256}},
                        "copy_to": ["search_text"],
                    },
                    "content": {
                        "type": "text",
                        "analyzer": "folding_analyzer",
                        "copy_to": ["search_text"],
                    },
                },
            },
            "related_links": {
                "type": "nested",
                "properties": {
                    "link_id": {"type": "keyword", "copy_to": ["search_text"]},
                    "url": {"type": "keyword", "copy_to": ["search_text"]},
                    "source": {"type": "keyword"},
                },
            },
            "embedding_vector": {"type": "knn_vector", "dimension": dim, "method": {"name": "hnsw", "space_type": "cosinesimil", "engine": "lucene"}},
            "search_text": {"type": "text", "analyzer": "folding_analyzer"},
            "updated_at": {"type": "date"},
            "indexed_at": {"type": "date"},
            "self_href": {"type": "keyword"},
            "parameters": {"type": "object", "enabled": False},
        },
    }


def parse_markdown_metadata(description_raw: str) -> ExtractedMetadata:
    attachments: list[dict[str, str]] = []
    links: list[dict[str, str]] = []

    section = ""
    current_attachment: dict[str, str] = {}
    current_link: dict[str, str] = {}

    for raw_line in description_raw.splitlines():
        line = raw_line.strip()
        if line.lower().startswith("## 添付ファイル"):
            section = "attachment"
            continue
        if line.lower().startswith("## 関連リンク"):
            section = "link"
            continue
        if line.startswith("## "):
            section = ""
            continue

        if section == "attachment":
            if line.startswith("- filename:"):
                current_attachment["filename"] = line.split(":", 1)[1].strip()
            elif line.startswith("- content:"):
                current_attachment["content"] = line.split(":", 1)[1].strip()
                if "filename" in current_attachment:
                    attachments.append(current_attachment)
                    current_attachment = {}

        if section == "link":
            if line.startswith("- id:"):
                current_link["link_id"] = line.split(":", 1)[1].strip()
            elif line.startswith("- url:"):
                current_link["url"] = line.split(":", 1)[1].strip()
                if "link_id" in current_link:
                    links.append(current_link)
                    current_link = {}

    return ExtractedMetadata(attachments=attachments, related_links=links)


def ensure_index(client: OpenSearch, index_name: str, dim: int, recreate: bool, quiet: bool = False) -> None:
    if recreate and client.indices.exists(index=index_name):
        client.indices.delete(index=index_name)
        if not quiet:
            print(f"[OK] Deleted existing index: {index_name}")

    if client.indices.exists(index=index_name):
        if not quiet:
            print(f"[INFO] Index already exists: {index_name}")
        return

    if not quiet:
        print(f"[INFO] Creating OpenSearch index: {index_name} with knn_vector dimension={dim}")
    client.indices.create(
        index=index_name,
        body={
            "settings": INDEX_SETTINGS,
            "mappings": build_index_mappings(dim),
        },
    )
    print(f"[OK] Created index: {index_name}")


def fetch_knowledge_rows(conn: psycopg.Connection[Any], limit: int) -> list[dict[str, Any]]:
    sql = """
    SELECT
      issue_id,
      title,
      summary,
      detail,
      tags,
      parameters,
      source_updated_at,
      indexed_at,
      embedding
    FROM knowledge
    ORDER BY id ASC
    """

    if limit > 0:
        sql += " LIMIT %s"
        params: tuple[Any, ...] = (limit,)
    else:
        params = ()

    with conn.cursor(row_factory=psycopg.rows.dict_row) as cur:
        cur.execute(sql, params)
        return list(cur.fetchall())


def parse_embedding(embedding: Any) -> list[float] | None:
    if embedding is None:
        return None

    if isinstance(embedding, list):
        return [float(v) for v in embedding]

    if isinstance(embedding, tuple):
        return [float(v) for v in embedding]

    if isinstance(embedding, str):
        text = embedding.strip()
        if not text:
            return None
        if text.startswith("[") and text.endswith("]"):
            text = text[1:-1].strip()
        if not text:
            return []
        return [float(v.strip()) for v in text.split(",") if v.strip()]

    return [float(v) for v in list(embedding)]


def build_documents(rows: list[dict[str, Any]], dim: int) -> list[dict[str, Any]]:
    docs: list[dict[str, Any]] = []

    for row in rows:
        parameters = row.get("parameters") or {}
        if not isinstance(parameters, dict):
            parameters = {}

        description_raw = row.get("detail") or ""
        metadata = parse_markdown_metadata(description_raw)

        related_links = list(metadata.related_links)
        self_href = str(parameters.get("self_href", ""))
        if self_href:
            related_links.append(
                {
                    "source": "self",
                    "url": self_href,
                    "link_id": extract_id_from_href(self_href) or "self",
                }
            )

        doc = {
            "work_package_id": str(row.get("issue_id", "")),
            "project_id": str(parameters.get("project_id", "")),
            "project_identifier": str(parameters.get("project_identifier", "")),
            "project_name": str(parameters.get("project_name", "")),
            "title": str(row.get("title", "")),
            "summary": str(row.get("summary", "")),
            "description": description_raw,
            "tags": [str(tag) for tag in (row.get("tags") or [])],
            "attachments": metadata.attachments,
            "related_links": related_links,
            "updated_at": row.get("source_updated_at"),
            "indexed_at": row.get("indexed_at"),
            "self_href": self_href,
            "parameters": parameters,
        }

        vector = parse_embedding(row.get("embedding"))
        if vector is not None:
            if len(vector) != dim:
                raise RuntimeError(
                    f"embedding dimension mismatch for issue_id={doc['work_package_id']}: expected={dim}, got={len(vector)}"
                )
            doc["embedding_vector"] = vector

        docs.append(doc)

    return docs


def bulk_index(client: OpenSearch, index_name: str, docs: list[dict[str, Any]], quiet: bool = False) -> None:
    if not quiet:
        print(f"[INFO] Indexing {len(docs)} documents into OpenSearch...")

    actions = [
        {
            "_index": index_name,
            "_id": doc["work_package_id"],
            "_source": doc,
        }
        for doc in docs
    ]

    success, _ = helpers.bulk(client, actions, request_timeout=120)
    client.indices.refresh(index=index_name)
    print(f"[OK] Indexed documents: {success}")


def run() -> None:
    args = build_parser().parse_args()
    
    load_env()

    dim = embedding_dim()
    db_url = build_db_url()

    if not args.quiet:
        print(f"[INFO] Connecting to OpenSearch at {args.opensearch_url}")
    os_client = OpenSearch(
        hosts=[args.opensearch_url],
        http_compress=True,
        verify_certs=False,
        ssl_assert_hostname=False,
        ssl_show_warn=False,
    )
    
    if not args.quiet:
        print("[INFO] Ensuring index exists...")
    ensure_index(os_client, args.index_name, dim, recreate=args.recreate_index, quiet=args.quiet)

    if not args.quiet:
        print(f"[INFO] Connecting to PostgreSQL at {db_url}")
    with psycopg.connect(db_url) as conn:
        if not args.quiet:
            print("[INFO] Fetching knowledge rows from PostgreSQL...")
        rows = fetch_knowledge_rows(conn, limit=args.limit)

    if not rows:
        print("[WARN] No rows found in knowledge table.")
        return

    if not args.quiet:
        print(f"[OK] Fetched {len(rows)} rows from PostgreSQL")
        print("[INFO] Transforming rows to OpenSearch documents...")
    docs = build_documents(rows, dim=dim)
    if not args.quiet:
        print(f"[OK] Transformed {len(docs)} documents")

    bulk_index(os_client, args.index_name, docs, quiet=args.quiet)


if __name__ == "__main__":
    run()
