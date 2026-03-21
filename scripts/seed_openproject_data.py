from __future__ import annotations

import os
from dataclasses import dataclass

from common import OpenProjectClient, build_auth_from_env, load_env


@dataclass
class SeedTask:
    subject: str
    overview: str
    attachment_filename: str
    attachment_content: str
    related_link_id: str
    related_url: str


def build_description(task: SeedTask) -> str:
    return "\n".join(
        [
            "## 概要",
            task.overview,
            "",
            "## 添付ファイル",
            f"- filename: {task.attachment_filename}",
            f"- content: {task.attachment_content}",
            "",
            "## 関連リンク",
            f"- id: {task.related_link_id}",
            f"- url: {task.related_url}",
        ]
    )


def cooking_tasks() -> list[SeedTask]:
    return [
        SeedTask(
            subject="季節野菜の作り置きレシピ整備",
            overview="旬の野菜を使った副菜レシピを整理し、平日5日分の献立に再利用できるようにする。",
            attachment_filename="cooking_batch_01.md",
            attachment_content="下茹で時間、保存日数、再加熱方法を表形式で記載。",
            related_link_id="COOK-LINK-001",
            related_url="https://example.com/cooking/prep/seasonal-vegetables",
        ),
        SeedTask(
            subject="30分以内で作る主菜テンプレート作成",
            overview="フライパン1つで完成する主菜を時間別工程で標準化する。",
            attachment_filename="cooking_main_30min.md",
            attachment_content="食材カット5分、加熱15分、仕上げ5分の手順を詳細化。",
            related_link_id="COOK-LINK-002",
            related_url="https://example.com/cooking/main/30min-template",
        ),
        SeedTask(
            subject="低糖質メニュー候補の比較表作成",
            overview="炭水化物量を基準に主食代替レシピを比較し、採用基準を定める。",
            attachment_filename="cooking_lowcarb_compare.xlsx",
            attachment_content="1食あたり糖質量、調理時間、コストの比較データ。",
            related_link_id="COOK-LINK-003",
            related_url="https://example.com/cooking/health/lowcarb",
        ),
        SeedTask(
            subject="スープレシピの味ブレ防止ガイド",
            overview="塩分濃度と煮込み時間の目安を定義し、再現性を高める。",
            attachment_filename="cooking_soup_quality.pdf",
            attachment_content="味見タイミングと濃度調整ルールをフローチャート化。",
            related_link_id="COOK-LINK-004",
            related_url="https://example.com/cooking/soup/quality-control",
        ),
        SeedTask(
            subject="魚料理の下処理チェックリスト整備",
            overview="臭み取りと火入れ手順を標準化し、失敗率を下げる。",
            attachment_filename="cooking_fish_checklist.docx",
            attachment_content="下処理順序、骨確認、中心温度のチェック項目。",
            related_link_id="COOK-LINK-005",
            related_url="https://example.com/cooking/fish/prep-checklist",
        ),
        SeedTask(
            subject="弁当向け冷めても美味しいおかず検証",
            overview="冷却後の食感・味評価を行い、弁当適性スコアを作成する。",
            attachment_filename="cooking_bento_validation.csv",
            attachment_content="冷却30分後の評価コメントと点数を記録。",
            related_link_id="COOK-LINK-006",
            related_url="https://example.com/cooking/bento/side-dishes",
        ),
        SeedTask(
            subject="アレルギー対応レシピの代替食材一覧",
            overview="主要アレルゲン不使用レシピの置換候補を体系化する。",
            attachment_filename="cooking_allergy_substitutes.md",
            attachment_content="卵・乳・小麦の代替候補と分量換算ルール。",
            related_link_id="COOK-LINK-007",
            related_url="https://example.com/cooking/allergy/substitute-guide",
        ),
        SeedTask(
            subject="発酵調味料を使った週次献立の試作",
            overview="味噌・塩麹・醤油麹を使った7日分の献立を試作する。",
            attachment_filename="cooking_fermented_weekly_plan.md",
            attachment_content="曜日ごとの主菜、副菜、汁物の組み合わせ案。",
            related_link_id="COOK-LINK-008",
            related_url="https://example.com/cooking/fermented/weekly-menu",
        ),
        SeedTask(
            subject="時短朝食レシピの動画台本作成",
            overview="10分以内に完成する朝食の調理手順を動画向けに構成する。",
            attachment_filename="cooking_breakfast_script.txt",
            attachment_content="カットごとのナレーションと手元作業の指示文。",
            related_link_id="COOK-LINK-009",
            related_url="https://example.com/cooking/breakfast/quick-script",
        ),
        SeedTask(
            subject="圧力鍋レシピの安全運用手順整備",
            overview="加圧時間・減圧手順の標準化により事故リスクを低減する。",
            attachment_filename="cooking_pressure_safety.pdf",
            attachment_content="禁止事項、圧力表示確認、減圧待機時間の手順。",
            related_link_id="COOK-LINK-010",
            related_url="https://example.com/cooking/pressure/safety",
        ),
        SeedTask(
            subject="和食の基本だし比較実験",
            overview="昆布、鰹、煮干しの旨味バランスを比較し用途を定義する。",
            attachment_filename="cooking_dashi_experiment.xlsx",
            attachment_content="抽出時間、温度、味評価の比較表。",
            related_link_id="COOK-LINK-011",
            related_url="https://example.com/cooking/japanese/dashi",
        ),
        SeedTask(
            subject="パスタソースの冷凍保存テスト",
            overview="ソース別の冷凍耐性を検証し、最適な解凍方法を策定する。",
            attachment_filename="cooking_pasta_freeze_test.md",
            attachment_content="トマト系・クリーム系・オイル系の保存結果。",
            related_link_id="COOK-LINK-012",
            related_url="https://example.com/cooking/pasta/freeze-test",
        ),
        SeedTask(
            subject="家庭用オーブンの焼成温度補正表作成",
            overview="機種差を吸収する温度補正表を作り焼きムラを改善する。",
            attachment_filename="cooking_oven_calibration.csv",
            attachment_content="設定温度と実測温度の差分データ。",
            related_link_id="COOK-LINK-013",
            related_url="https://example.com/cooking/baking/oven-calibration",
        ),
        SeedTask(
            subject="手作りドレッシングの配合パターン検討",
            overview="酸味・油分・甘味の比率を変えた配合パターンを評価する。",
            attachment_filename="cooking_dressing_formulas.md",
            attachment_content="用途別の推奨比率と保存日数を記載。",
            related_link_id="COOK-LINK-014",
            related_url="https://example.com/cooking/dressing/formulas",
        ),
        SeedTask(
            subject="ホームパーティー向け前日仕込み計画",
            overview="人数別に前日準備と当日仕上げの作業分担を定義する。",
            attachment_filename="cooking_party_prep_plan.docx",
            attachment_content="前日仕込みリスト、当日タイムライン、担当表。",
            related_link_id="COOK-LINK-015",
            related_url="https://example.com/cooking/party/prep-plan",
        ),
    ]


def programming_tasks() -> list[SeedTask]:
    return [
        SeedTask(
            subject="Python API設計ガイドライン整理",
            overview="エンドポイント命名規約、バージョニング、エラーハンドリング方針を統一する。",
            attachment_filename="programming_api_guidelines.md",
            attachment_content="REST設計原則、HTTPステータス運用、例外レスポンス仕様。",
            related_link_id="PROG-LINK-001",
            related_url="https://example.com/programming/api/guidelines",
        ),
        SeedTask(
            subject="OpenSearchクエリテンプレート集の作成",
            overview="検索用途別に再利用可能なDSLテンプレートを整備する。",
            attachment_filename="programming_opensearch_templates.json",
            attachment_content="match、bool、nested、highlightのサンプル群。",
            related_link_id="PROG-LINK-002",
            related_url="https://example.com/programming/opensearch/query-templates",
        ),
        SeedTask(
            subject="CIパイプラインの静的解析強化",
            overview="lintと型チェックを必須化し、品質ゲートを改善する。",
            attachment_filename="programming_ci_quality_gate.yml",
            attachment_content="flake8、mypy、pytestを段階実行する定義。",
            related_link_id="PROG-LINK-003",
            related_url="https://example.com/programming/ci/quality-gate",
        ),
        SeedTask(
            subject="ドメイン駆動設計のサンプル実装作成",
            overview="エンティティ、値オブジェクト、リポジトリの責務分離を実演する。",
            attachment_filename="programming_ddd_sample.zip",
            attachment_content="アプリケーション層とドメイン層の実装例。",
            related_link_id="PROG-LINK-004",
            related_url="https://example.com/programming/architecture/ddd",
        ),
        SeedTask(
            subject="障害対応ランブック整備",
            overview="アラート発生時の一次対応、エスカレーション、復旧確認手順を整理する。",
            attachment_filename="programming_incident_runbook.pdf",
            attachment_content="障害レベル別の対応フローと連絡先一覧。",
            related_link_id="PROG-LINK-005",
            related_url="https://example.com/programming/ops/runbook",
        ),
        SeedTask(
            subject="SQLチューニング事例のナレッジ化",
            overview="実案件での遅延クエリ改善事例を再利用できる形でまとめる。",
            attachment_filename="programming_sql_tuning_cases.md",
            attachment_content="実行計画の比較、インデックス追加前後の性能差。",
            related_link_id="PROG-LINK-006",
            related_url="https://example.com/programming/database/sql-tuning",
        ),
        SeedTask(
            subject="フロントエンド状態管理の比較検証",
            overview="複数の状態管理手法を比較し、採用指針を明確化する。",
            attachment_filename="programming_state_management_compare.pptx",
            attachment_content="Redux系、軽量ストア、サーバ状態管理の比較。",
            related_link_id="PROG-LINK-007",
            related_url="https://example.com/programming/frontend/state-management",
        ),
        SeedTask(
            subject="テストデータ生成ユーティリティ開発",
            overview="再現性のあるダミーデータ生成基盤を作り、テスト効率を向上する。",
            attachment_filename="programming_testdata_generator.py",
            attachment_content="固定シード、パターン定義、CSV出力機能。",
            related_link_id="PROG-LINK-008",
            related_url="https://example.com/programming/testing/data-generator",
        ),
        SeedTask(
            subject="ログ標準フォーマット統一",
            overview="構造化ログのキー設計を統一し、検索性と可観測性を高める。",
            attachment_filename="programming_logging_standard.md",
            attachment_content="trace_id、user_id、event_name等の必須キー定義。",
            related_link_id="PROG-LINK-009",
            related_url="https://example.com/programming/observability/logging-standard",
        ),
        SeedTask(
            subject="クラウドコスト最適化の分析",
            overview="サービス別コスト内訳を可視化し、優先改善対象を特定する。",
            attachment_filename="programming_cloud_cost_analysis.xlsx",
            attachment_content="月次コスト推移、高額リソース、削減提案。",
            related_link_id="PROG-LINK-010",
            related_url="https://example.com/programming/cloud/cost-optimization",
        ),
        SeedTask(
            subject="GraphQL導入可否の技術評価",
            overview="既存REST APIとの整合性、運用負荷、学習コストを評価する。",
            attachment_filename="programming_graphql_assessment.docx",
            attachment_content="スキーマ設計案、N+1対策、認可モデルの検討結果。",
            related_link_id="PROG-LINK-011",
            related_url="https://example.com/programming/api/graphql-evaluation",
        ),
        SeedTask(
            subject="セキュリティヘッダ適用チェック",
            overview="主要HTTPセキュリティヘッダの適用状況を監査し改善する。",
            attachment_filename="programming_security_headers.csv",
            attachment_content="CSP、HSTS、X-Frame-Optionsの適用結果一覧。",
            related_link_id="PROG-LINK-012",
            related_url="https://example.com/programming/security/headers",
        ),
        SeedTask(
            subject="バックアップ/リストア演習計画",
            overview="障害復旧時間短縮のため、定期演習の手順と判定基準を策定する。",
            attachment_filename="programming_backup_restore_plan.md",
            attachment_content="演習シナリオ、復旧目標、検証チェックリスト。",
            related_link_id="PROG-LINK-013",
            related_url="https://example.com/programming/infra/backup-restore",
        ),
        SeedTask(
            subject="コードレビュー観点チェックシート",
            overview="可読性、性能、セキュリティ観点でのレビュー品質を平準化する。",
            attachment_filename="programming_code_review_sheet.pdf",
            attachment_content="レビュー項目、重大度基準、指摘テンプレート。",
            related_link_id="PROG-LINK-014",
            related_url="https://example.com/programming/team/code-review",
        ),
        SeedTask(
            subject="運用メトリクスのSLO再設計",
            overview="事業目標と整合するSLO/SLIを再定義し監視基盤へ反映する。",
            attachment_filename="programming_slo_redesign.md",
            attachment_content="可用性・遅延・エラー率の目標値と測定方法。",
            related_link_id="PROG-LINK-015",
            related_url="https://example.com/programming/observability/slo-redesign",
        ),
    ]


def ensure_project(
    client: OpenProjectClient, identifier: str, name: str, description: str
) -> dict:
    existing = client.find_project_by_identifier(identifier)
    if existing:
        print(f"[SKIP] Project exists: {identifier}")
        return existing

    created = client.create_project(identifier=identifier, name=name, description_raw=description)
    print(f"[OK] Created project: {identifier}")
    return created


def seed_tasks(client: OpenProjectClient, project: dict, tasks: list[SeedTask]) -> tuple[int, int]:
    project_id = project["id"]
    type_href = client.get_project_type_href(str(project_id))

    existing_subjects = {
        wp.get("subject", "") for wp in client.list_project_work_packages(str(project_id))
    }

    created_count = 0
    skipped_count = 0
    for task in tasks:
        if task.subject in existing_subjects:
            skipped_count += 1
            print(f"[SKIP] Work package exists: {task.subject}")
            continue

        client.create_work_package(
            str(project_id),
            type_href=type_href,
            subject=task.subject,
            description_raw=build_description(task),
        )
        created_count += 1
        print(f"[OK] Created work package: {task.subject}")

    return created_count, skipped_count


def main() -> None:
    load_env()
    client = OpenProjectClient(
        base_url=os.getenv("OPENPROJECT_BASE_URL", "http://localhost:8080"),
        auth=build_auth_from_env(),
    )

    cooking_project = ensure_project(
        client,
        identifier="cooking",
        name="料理",
        description="料理のレシピ関連の案件リスト",
    )
    programming_project = ensure_project(
        client,
        identifier="programming",
        name="プログラミング",
        description="プログラミング関連の情報整理プロジェクト",
    )

    c_created, c_skipped = seed_tasks(client, cooking_project, cooking_tasks())
    p_created, p_skipped = seed_tasks(client, programming_project, programming_tasks())

    print("\n=== Seed Result ===")
    print(f"料理 project: created={c_created}, skipped={c_skipped}")
    print(f"プログラミング project: created={p_created}, skipped={p_skipped}")
    print(f"total created={c_created + p_created}, total skipped={c_skipped + p_skipped}")


if __name__ == "__main__":
    main()
