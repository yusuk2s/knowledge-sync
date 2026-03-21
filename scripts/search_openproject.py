from __future__ import annotations

import argparse
import os
import textwrap
from typing import Any

from opensearchpy import OpenSearch
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table
from rich.text import Text

from common import load_env


console = Console()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Search indexed OpenProject work packages")
    parser.add_argument("query", nargs="?", help="Search keyword")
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
    parser.add_argument("--size", type=int, default=10, help="Result size")
    parser.add_argument(
        "--plain",
        action="store_true",
        help="Run a single search and exit without interactive prompt loop",
    )
    return parser


def build_query(keyword: str, size: int) -> dict[str, Any]:
    return {
        "size": size,
        "query": {
            "bool": {
                "should": [
                    {
                        "multi_match": {
                            "query": keyword,
                            "fields": ["title^3", "description^2", "search_text"],
                            "type": "best_fields",
                        }
                    },
                    {
                        "nested": {
                            "path": "attachments",
                            "query": {
                                "multi_match": {
                                    "query": keyword,
                                    "fields": ["attachments.filename^2", "attachments.content"],
                                }
                            },
                        }
                    },
                    {
                        "nested": {
                            "path": "related_links",
                            "query": {
                                "multi_match": {
                                    "query": keyword,
                                    "fields": ["related_links.link_id^2", "related_links.url"],
                                }
                            },
                        }
                    },
                ],
                "minimum_should_match": 1,
            }
        },
        "highlight": {
            "fields": {
                "title": {},
                "description": {},
                "attachments.filename": {},
                "attachments.content": {},
                "related_links.url": {},
            }
        },
        "sort": [{"_score": {"order": "desc"}}, {"updated_at": {"order": "desc"}}],
    }


def search(client: OpenSearch, index_name: str, query: str, size: int) -> dict[str, Any]:
    return client.search(index=index_name, body=build_query(query, size))


def format_highlights(highlights: dict[str, list[str]]) -> str:
    lines: list[str] = []
    for field, values in highlights.items():
        snippet = " | ".join(values)
        lines.append(f"- {field}: {snippet}")
    return "\n".join(lines) if lines else "なし"


def render_results(query: str, response: dict[str, Any]) -> list[dict[str, Any]]:
    hits = response.get("hits", {}).get("hits", [])
    total = response.get("hits", {}).get("total", {}).get("value", 0)

    summary = Table.grid(expand=True)
    summary.add_column(justify="left")
    summary.add_column(justify="right")
    summary.add_row(f"query: [bold cyan]{query}[/bold cyan]", f"total: [bold green]{total}[/bold green]")
    console.print(Panel(summary, title="OpenProject Search", border_style="blue"))

    if not hits:
        console.print(Panel("該当する検索結果はありません。", border_style="yellow"))
        return []

    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("#", style="bold", width=4)
    table.add_column("Title", overflow="fold")
    table.add_column("Project", width=18)
    table.add_column("Score", justify="right", width=8)
    table.add_column("Attachments", overflow="fold")

    for index, hit in enumerate(hits, start=1):
        source = hit.get("_source", {})
        attachments = source.get("attachments", [])
        attachment_names = ", ".join(a.get("filename", "") for a in attachments[:2])
        if len(attachments) > 2:
            attachment_names += " ..."

        table.add_row(
            str(index),
            source.get("title", ""),
            source.get("project_name", ""),
            f"{hit.get('_score', 0):.3f}",
            attachment_names or "-",
        )

    console.print(table)
    console.print(
        "[dim]番号で詳細表示 / Enterで再検索 / q で終了[/dim]"
    )
    return hits


def render_detail(hit: dict[str, Any], position: int) -> None:
    source = hit.get("_source", {})
    highlights = hit.get("highlight", {})

    detail = Table.grid(padding=(0, 1))
    detail.add_column(style="bold cyan", width=14)
    detail.add_column(overflow="fold")
    detail.add_row("順位", str(position))
    detail.add_row("タイトル", source.get("title", ""))
    detail.add_row(
        "プロジェクト",
        f"{source.get('project_name', '')} ({source.get('project_identifier', '')})",
    )
    detail.add_row("スコア", f"{hit.get('_score', 0):.4f}")
    detail.add_row("更新日時", source.get("updated_at", ""))
    detail.add_row("WorkPackage", source.get("work_package_id", ""))

    description = source.get("description", "")
    detail.add_row("説明", textwrap.shorten(description, width=220, placeholder=" ..."))

    attachments = source.get("attachments", [])
    if attachments:
        attachment_text = "\n".join(
            f"- {item.get('filename', '')}: {item.get('content', '')}" for item in attachments
        )
    else:
        attachment_text = "なし"
    detail.add_row("添付", attachment_text)

    related_links = source.get("related_links", [])
    if related_links:
        link_text = "\n".join(
            f"- {item.get('link_id', '')}: {item.get('url', '')}" for item in related_links[:5]
        )
    else:
        link_text = "なし"
    detail.add_row("関連リンク", link_text)
    detail.add_row("ハイライト", format_highlights(highlights))

    title = Text(f"Result #{position}", style="bold white")
    console.print(Panel(detail, title=title, border_style="green"))


def prompt_query(initial_query: str | None) -> str | None:
    if initial_query:
        return initial_query

    query = Prompt.ask("検索キーワードを入力", default="")
    normalized = query.strip()
    if not normalized:
        return None
    return normalized


def main() -> None:
    load_env()
    args = build_parser().parse_args()

    client = OpenSearch(
        hosts=[args.opensearch_url],
        http_compress=True,
        verify_certs=False,
        ssl_assert_hostname=False,
        ssl_show_warn=False,
    )

    if not client.indices.exists(index=args.index_name):
        raise SystemExit(
            f"Index '{args.index_name}' does not exist. Run index_openproject_to_opensearch.py first."
        )

    current_query = args.query

    while True:
        query = prompt_query(current_query)
        current_query = None
        if not query:
            console.print("[yellow]検索キーワードが空です。終了します。[/yellow]")
            return

        response = search(client, args.index_name, query, args.size)
        hits = render_results(query, response)

        if args.plain:
            for index, hit in enumerate(hits, start=1):
                render_detail(hit, index)
            return

        while hits:
            action = Prompt.ask("操作", default="").strip().lower()
            if action in {"", "s", "search"}:
                break
            if action in {"q", "quit", "exit"}:
                return
            if action.isdigit():
                selected = int(action)
                if 1 <= selected <= len(hits):
                    render_detail(hits[selected - 1], selected)
                    continue
            console.print("[yellow]有効な番号、Enter、または q を入力してください。[/yellow]")


if __name__ == "__main__":
    main()
