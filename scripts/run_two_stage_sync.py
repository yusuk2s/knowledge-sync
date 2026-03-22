from __future__ import annotations

import argparse
import subprocess
import sys


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run two-stage sync: OpenProject -> Knowledge (PostgreSQL) -> OpenSearch"
    )
    parser.add_argument(
        "--embedding-mode",
        choices=["missing", "all", "none"],
        default="missing",
        help="Embedding mode passed to sync_openproject_to_knowledge.py",
    )
    parser.add_argument(
        "--recreate-index",
        action="store_true",
        help="Recreate OpenSearch index during second stage reindex",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress progress logs",
    )
    return parser


def run_cmd(args: list[str], quiet: bool = False) -> None:
    if not quiet:
        print("[RUN]", " ".join(args))
    completed = subprocess.run(args, check=False)
    if completed.returncode != 0:
        raise SystemExit(completed.returncode)


def run() -> None:
    args = build_parser().parse_args()

    print("=" * 70)
    print("[PIPELINE] Starting two-stage knowledge sync...")
    print("=" * 70)

    if not args.quiet:
        print()
        print("[STAGE 1/2] Syncing OpenProject work packages to PostgreSQL knowledge table")
        print("-" * 70)
    
    sync_cmd = [
        sys.executable,
        "scripts/sync_openproject_to_knowledge.py",
        "--embedding-mode",
        args.embedding_mode,
    ]
    if args.quiet:
        sync_cmd.append("--quiet")
    run_cmd(sync_cmd, quiet=args.quiet)
    
    if not args.quiet:
        print()
        print("[STAGE 2/2] Reindexing PostgreSQL knowledge table to OpenSearch")
        print("-" * 70)

    reindex_cmd = [sys.executable, "scripts/reindex_knowledge_to_opensearch.py"]
    if args.recreate_index:
        reindex_cmd.append("--recreate-index")
    if args.quiet:
        reindex_cmd.append("--quiet")
    run_cmd(reindex_cmd, quiet=args.quiet)

    print()
    print("=" * 70)
    print("[OK] Two-stage sync completed successfully")
    print("=" * 70)


if __name__ == "__main__":
    run()
