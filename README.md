# OpenProject + OpenSearch (Local Dev)

This repository provides a minimal Docker Compose setup to boot:
- OpenProject (OSS Community edition)
- OpenSearch

Additionally, it includes scripts to:
- seed test data into OpenProject (2 projects, 30 work packages)
- index OpenProject work packages into OpenSearch
- run flexible search across title, description, attachment metadata, and related link information

## 1) Prepare env file

```powershell
Copy-Item .env.example .env
```

Update `.env` values (especially `OPENPROJECT_SECRET_KEY_BASE` and passwords).

## 2) Start services

```powershell
docker compose up -d
```

## 3) Install Python dependencies

```powershell
uv sync
```

## 4) Access endpoints

- OpenProject: http://localhost:8080
- OpenSearch: http://localhost:9200

## 5) Configure API access

Set API credentials in `.env`.

Recommended:
- `OPENPROJECT_AUTH_MODE=bearer`
- `OPENPROJECT_API_TOKEN=<your token>`

Alternative auth modes:
- `OPENPROJECT_AUTH_MODE=basic_apikey` with `OPENPROJECT_API_TOKEN`
- `OPENPROJECT_AUTH_MODE=basic_userpass` with `OPENPROJECT_USERNAME` and `OPENPROJECT_PASSWORD`

## 6) Seed OpenProject test data

Creates:
- project `料理` (identifier: `cooking`) with 15 work packages
- project `プログラミング` (identifier: `programming`) with 15 work packages

```powershell
uv run python scripts/seed_openproject_data.py
```

The script is idempotent by subject (existing items are skipped).

## 7) Index to OpenSearch

```powershell
uv run python scripts/index_openproject_to_opensearch.py
```

Default index name:
- `openproject_work_packages_v1`

Index design points:
- explicit mappings (no dynamic mapping)
- `text` + `keyword` multi-fields where appropriate
- nested fields for `attachments` and `related_links`
- consolidated `search_text` for broad full-text retrieval

## 8) Search

```powershell
uv run python scripts/search_openproject.py "レシピ"
uv run python scripts/search_openproject.py "COOK-LINK-005"
uv run python scripts/search_openproject.py "cooking_batch_01.md"
uv run python scripts/search_openproject.py
uv run python scripts/search_openproject.py "レシピ" --plain
```

Search target fields:
- title
- description
- attachment filename
- attachment content
- related link ID
- related link URL

CLI behavior:
- interactive rich console UI with result table
- enter a result number to open detailed view
- press Enter to run a new search
- use `q` to exit
- use `--plain` to run once and exit

## 9) Useful commands

```powershell
docker compose ps
docker compose logs -f --tail=200
docker compose down
docker compose down -v
```

## Notes

- `openproject` uses the official all-in-one container (`openproject/openproject`) with internal PostgreSQL.
- Persistent data is stored in `openproject_pgdata` and `openproject_assets` Docker volumes.
- OpenSearch security plugin is disabled for local development simplicity.
