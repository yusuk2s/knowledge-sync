from __future__ import annotations

import argparse
import os
from dataclasses import dataclass
from typing import Any

from opensearchpy import OpenSearch, helpers

from common import OpenProjectClient, build_auth_from_env, extract_id_from_href, load_env


INDEX_SETTINGS: dict[str, Any] = {
    "number_of_shards": 1,
    "number_of_replicas": 0,
    "refresh_interval": "30s",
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

INDEX_MAPPINGS: dict[str, Any] = {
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
        "description": {
            "type": "text",
            "analyzer": "folding_analyzer",
            "copy_to": ["search_text"],
        },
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
        "search_text": {"type": "text", "analyzer": "folding_analyzer"},
        "updated_at": {"type": "date"},
        "self_href": {"type": "keyword"},
    },
}


@dataclass
class ExtractedMetadata:
    attachments: list[dict[str, str]]
    related_links: list[dict[str, str]]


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


def extract_hal_links(links_obj: dict[str, Any]) -> list[dict[str, str]]:
    extracted: list[dict[str, str]] = []

    def add_item(source: str, href: str) -> None:
        if not href:
            return
        extracted.append(
            {
                "source": source,
                "url": href,
                "link_id": extract_id_from_href(href) or source,
            }
        )

    for source, value in links_obj.items():
        if isinstance(value, dict):
            href = value.get("href")
            if isinstance(href, str):
                add_item(source, href)
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, dict) and isinstance(item.get("href"), str):
                    add_item(source, item["href"])

    # Deduplicate by (link_id, url)
    seen: set[tuple[str, str]] = set()
    deduped: list[dict[str, str]] = []
    for item in extracted:
        key = (item["link_id"], item["url"])
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return deduped


def ensure_index(client: OpenSearch, index_name: str) -> None:
    if client.indices.exists(index=index_name):
        return

    client.indices.create(
        index=index_name,
        body={
            "settings": INDEX_SETTINGS,
            "mappings": INDEX_MAPPINGS,
        },
    )
    print(f"[OK] Created index: {index_name}")


def build_documents(op_client: OpenProjectClient) -> list[dict[str, Any]]:
    projects = op_client.get_all_projects()
    project_by_id = {str(project["id"]): project for project in projects}

    work_packages = op_client.list_collection("/api/v3/work_packages", initial_params={"pageSize": 100})
    docs: list[dict[str, Any]] = []

    for wp in work_packages:
        project_href = wp.get("_links", {}).get("project", {}).get("href", "")
        project_id = extract_id_from_href(project_href) or ""
        project = project_by_id.get(project_id, {})

        description_raw = wp.get("description", {}).get("raw") or ""
        metadata = parse_markdown_metadata(description_raw)

        hal_related_links = extract_hal_links(wp.get("_links", {}))
        related_links = metadata.related_links + hal_related_links

        doc = {
            "work_package_id": str(wp.get("id", "")),
            "project_id": project_id,
            "project_identifier": project.get("identifier", ""),
            "project_name": project.get("name", ""),
            "title": wp.get("subject", ""),
            "description": description_raw,
            "attachments": metadata.attachments,
            "related_links": related_links,
            "updated_at": wp.get("updatedAt"),
            "self_href": wp.get("_links", {}).get("self", {}).get("href", ""),
        }
        docs.append(doc)

    return docs


def bulk_index(client: OpenSearch, index_name: str, docs: list[dict[str, Any]]) -> None:
    actions = [
        {
            "_index": index_name,
            "_id": doc["work_package_id"],
            "_source": doc,
        }
        for doc in docs
    ]

    success, _ = helpers.bulk(client, actions, request_timeout=60)
    client.indices.refresh(index=index_name)
    print(f"[OK] Indexed documents: {success}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Index OpenProject work packages into OpenSearch")
    parser.add_argument(
        "--openproject-url",
        default=os.getenv("OPENPROJECT_BASE_URL", "http://localhost:8080"),
        help="OpenProject base URL",
    )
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
    return parser


def main() -> None:
    load_env()
    args = build_parser().parse_args()

    op_client = OpenProjectClient(
        base_url=args.openproject_url,
        auth=build_auth_from_env(),
    )

    os_client = OpenSearch(
        hosts=[args.opensearch_url],
        http_compress=True,
        verify_certs=False,
        ssl_assert_hostname=False,
        ssl_show_warn=False,
    )

    ensure_index(os_client, args.index_name)

    docs = build_documents(op_client)
    if not docs:
        print("No work packages found. Run seed_openproject_data.py first.")
        return

    bulk_index(os_client, args.index_name, docs)


def run() -> None:
    main()


if __name__ == "__main__":
    run()
