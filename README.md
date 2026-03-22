# OpenProject + OpenSearch (ローカル開発)

## このリポジトリで実現・検証すること

このリポジトリは、OpenProject 上の業務ナレッジを検索可能な形に統合し、
「構造化データ + 全文検索 + ベクトル検索」を組み合わせた実用的な知識基盤を
ローカル環境で再現・検証することを目的としています。

主な検証ポイント:
- OpenProject の Work Package を継続的に収集し、検索向けデータへ正規化できること
- PostgreSQL + pgvector を SoT（Single Source of Truth）として運用できること
- OpenSearch に再索引して、検索インデックスを安定更新できること
- CPU で Embedding を生成し、ベクトル検索基盤として実用的に動作すること
- 二段同期（OpenProject -> PostgreSQL -> OpenSearch）を一連の運用フローとして回せること

## 検証アーキテクチャ（具体構成）

本リポジトリは、以下の 3 層アーキテクチャで構成されています。

1. 収集・更新元（Source）
- OpenProject
- Work Package のタイトル/本文/関連情報を API 経由で取得

2. 正本データ層（SoT）
- PostgreSQL + pgvector
- `knowledge` テーブルに正規化データを集約
- Embedding ベクトルを保持し、後段検索更新の基準データとして利用

3. 検索提供層（Index）
- OpenSearch
- PostgreSQL `knowledge` を起点に再索引して検索インデックスを構築
- 全文検索フィールドと `knn_vector` による類似検索を提供

```mermaid
flowchart LR
	OP[OpenProject<br/>Work Packages] -->|Stage 1: 同期| SYNC[sync_openproject_to_knowledge.py]
	SYNC -->|正規化 + Embedding| PG[(PostgreSQL<br/>knowledge + pgvector)]
	PG -->|Stage 2: 再索引| REIDX[reindex_knowledge_to_opensearch.py]
	REIDX --> OS[(OpenSearch<br/>検索インデックス)]

	ORCH[run_two_stage_sync.py] -.一括実行.-> SYNC
	ORCH -.一括実行.-> REIDX

	USER[ユーザー検索 / 下流アプリ] --> OS
```

データフロー:
- Stage 1: OpenProject -> PostgreSQL（同期 + 必要に応じて Embedding 生成）
- Stage 2: PostgreSQL -> OpenSearch（再索引）

この構成により、検索インデックスを直接更新せず、常に PostgreSQL `knowledge` を正本として
再構築可能な運用を実現します。

このリポジトリは、以下を最小構成の Docker Compose で起動できるようにしています。
- OpenProject（OSS Community edition）
- OpenSearch
- PostgreSQL + pgvector

あわせて、次の処理を行うスクリプトを含みます。
- OpenProject へのテストデータ投入（2 プロジェクト、30 Work Package）
- OpenProject の Work Package を OpenSearch に索引
- タイトル、本文、添付メタデータ、関連リンク情報を横断した柔軟な検索

## 1) 環境変数ファイルの準備

```powershell
Copy-Item .env.example .env
```

`.env` の値を更新してください（特に `OPENPROJECT_SECRET_KEY_BASE` と各種パスワード）。

## 2) サービス起動

```powershell
docker compose up -d
```

起動されるサービス:
- OpenProject: http://localhost:8080
- OpenSearch: http://localhost:9200
- PostgreSQL: localhost:5432

## 3) Python 依存関係のインストール

```powershell
uv sync
```

## 4) エンドポイント確認

- OpenProject: http://localhost:8080
- OpenSearch: http://localhost:9200
- PostgreSQL: localhost:5432

## 5) API 認証設定

`.env` に API 認証情報を設定します。

推奨:
- `OPENPROJECT_AUTH_MODE=bearer`
- `OPENPROJECT_API_TOKEN=<your token>`

代替モード:
- `OPENPROJECT_AUTH_MODE=basic_apikey` と `OPENPROJECT_API_TOKEN`
- `OPENPROJECT_AUTH_MODE=basic_userpass` と `OPENPROJECT_USERNAME` / `OPENPROJECT_PASSWORD`

## 6) OpenProject にテストデータ投入

作成内容:
- プロジェクト `料理`（identifier: `cooking`）に Work Package 15 件
- プロジェクト `プログラミング`（identifier: `programming`）に Work Package 15 件

```powershell
uv run python scripts/seed_openproject_data.py
```

このスクリプトは subject ベースで冪等です（既存項目はスキップされます）。

## 7) OpenSearch へ索引

```powershell
uv run python scripts/index_openproject_to_opensearch.py
```

デフォルト索引名:
- `openproject_work_packages_v1`

## 7.5) Knowledge DB スキーマ初期化

```powershell
uv run python scripts/init_knowledge_db.py
```

作成されるもの:
- 拡張: `vector`, `pg_trgm`
- テーブル: `knowledge`
- issue_id、tags、全文検索、ベクトル類似検索のためのインデックス

進捗ログを抑制する場合:
```powershell
uv run python scripts/init_knowledge_db.py --quiet
```

## 7.6) OpenProject から Knowledge DB へ同期

```powershell
uv run python scripts/sync_openproject_to_knowledge.py
```

OpenProject の Work Package を `issue_id` をキーに `knowledge` テーブルへ upsert します。
初回は全件 insert、以後は変更分が update されます。

Embedding（CPU）設定:
- モデル: `cl-nagoya/ruri-v3-310m`
- 文書プレフィックス（既定）: `検索文書: `
- 出力次元: `768`

Embedding モード:

```powershell
# 既定: embedding が NULL の行のみ生成
uv run python scripts/sync_openproject_to_knowledge.py --embedding-mode missing

# 全行を再 embedding
uv run python scripts/sync_openproject_to_knowledge.py --embedding-mode all

# embedding は生成せず、メタデータ/本文のみ同期
uv run python scripts/sync_openproject_to_knowledge.py --embedding-mode none
```

進捗ログを抑制する場合:
```powershell
uv run python scripts/sync_openproject_to_knowledge.py --embedding-mode missing --quiet
```

主な進捗ログ内容:
- OpenProject 接続状況
- 取得した Work Package 件数
- Embedding モデルとデバイス情報
- Embedding 進捗バー（SentenceTransformer バッチ）
- Upsert 結果（inserted / updated 件数）

重要:
- `scripts/init_knowledge_db.py` 実行前に `.env` の `EMBEDDING_DIM=768` を確認してください。
- スキーマ次元とモデル出力次元が不一致の場合、明示的なエラーで停止します。

## 7.7) Knowledge DB（SoT）から OpenSearch へ再索引

```powershell
# 既存 index を再作成して全件再索引
uv run python scripts/reindex_knowledge_to_opensearch.py --recreate-index

# index は残したまま再索引
uv run python scripts/reindex_knowledge_to_opensearch.py
```

このステップにより、検索更新の SoT（Single Source of Truth）を PostgreSQL `knowledge` に統一できます。

進捗ログを抑制する場合:
```powershell
uv run python scripts/reindex_knowledge_to_opensearch.py --quiet
uv run python scripts/reindex_knowledge_to_opensearch.py --recreate-index --quiet
```

主な進捗ログ内容:
- OpenSearch 接続状況
- index 作成/削除状況
- PostgreSQL 取得件数
- ドキュメント変換進捗
- バルク索引結果

## 7.8) 二段同期を 1 コマンドで実行

```powershell
# OpenProject -> Knowledge -> OpenSearch（index 再作成あり）
uv run python scripts/run_two_stage_sync.py --embedding-mode missing --recreate-index

# 全件再 embedding のうえ再索引
uv run python scripts/run_two_stage_sync.py --embedding-mode all --recreate-index
```

すべての進捗ログを抑制する場合:
```powershell
uv run python scripts/run_two_stage_sync.py --embedding-mode missing --quiet
uv run python scripts/run_two_stage_sync.py --embedding-mode missing --recreate-index --quiet
```

パイプライン段階:
1. `sync_openproject_to_knowledge.py`（OpenProject -> PostgreSQL）
2. `reindex_knowledge_to_opensearch.py`（PostgreSQL -> OpenSearch）

進捗表示:
- 二段同期を示すパイプラインヘッダー
- ステージ単位の区切り表示
- 各子スクリプトの詳細ログ
- `--quiet` で非クリティカルログを抑制

インデックス設計ポイント:
- 明示的マッピング（dynamic mapping 不使用）
- 必要箇所で `text` + `keyword` のマルチフィールド
- `attachments` と `related_links` は nested
- 横断全文検索用に `search_text` を集約

## 8) 検索

```powershell
uv run python scripts/search_openproject.py "レシピ"
uv run python scripts/search_openproject.py "COOK-LINK-005"
uv run python scripts/search_openproject.py "cooking_batch_01.md"
uv run python scripts/search_openproject.py
uv run python scripts/search_openproject.py "レシピ" --plain
```

検索対象フィールド:
- title
- description
- 添付ファイル名
- 添付内容
- 関連リンク ID
- 関連リンク URL

CLI の挙動:
- rich ベースの対話 UI（結果テーブル表示）
- 結果番号入力で詳細表示
- Enter で新しい検索を実行
- `q` で終了
- `--plain` で 1 回実行して終了

## 9) よく使うコマンド

```powershell
docker compose ps
docker compose logs -f --tail=200
docker compose down
docker compose down -v
```

## 補足

- `openproject` は公式オールインワンイメージ（`openproject/openproject`）を使用し、内部 PostgreSQL を利用します。
- 永続データは Docker volume `openproject_pgdata` と `openproject_assets` に保存されます。
- OpenSearch の security plugin はローカル開発の簡略化のため無効化しています。
- Knowledge DB の永続データは `knowledge_pgdata` volume に保存されます。
