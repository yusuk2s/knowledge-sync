# OpenProject + OpenSearch (Local Dev)

This repository provides a minimal Docker Compose setup to boot:
- OpenProject (OSS Community edition)
- OpenSearch

## 1) Prepare env file

```powershell
Copy-Item .env.example .env
```

Update `.env` values (especially `OPENPROJECT_SECRET_KEY_BASE` and passwords).

## 2) Start services

```powershell
docker compose up -d
```

## 3) Access endpoints

- OpenProject: http://localhost:8080
- OpenSearch: http://localhost:9200

## 4) Useful commands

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
