from __future__ import annotations

import os
import sys
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.db import Base
from src.db.config import get_database_url
from src.db.seed import DEFAULT_SHEET, DEFAULT_WORKBOOK, prepare_rows, seed_database
from src.db.session import build_engine, build_session_factory
from src.integrations import build_prepared_row_provider, get_integration_settings
from src.ui.i18n import translate_dataframe, translate_record


SMOKE_DB = ROOT / "data" / "smoke_mvp.db"


def main() -> None:
    if SMOKE_DB.exists():
        SMOKE_DB.unlink()

    os.environ["DATABASE_URL"] = f"sqlite:///./data/{SMOKE_DB.name}"
    os.environ["SCAN_PIPELINE_MODE"] = "sample"
    os.environ["AMAZON_SCAN_MODE"] = "sample"
    os.environ["SELLER_SPRITE_SCAN_MODE"] = "sample"
    os.environ["SELLER_SPRITE_VALIDATION_MODE"] = "sample"
    os.environ["GOOGLE_TRENDS_MODE"] = "sample"

    engine = build_engine(get_database_url())
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)

    prepared_rows = prepare_rows(DEFAULT_WORKBOOK, DEFAULT_SHEET)
    with session_factory() as session:
        result = seed_database(session, prepared_rows)
        session.commit()

    print("seed_result", result)

    translated = translate_record({"current_status": "recommended", "is_priority": True})
    assert translated["当前状态"] == "推荐立项"
    assert translated["优先级商品"] == "是"
    translated_df = translate_dataframe(
        pd.DataFrame([{"current_status": "recommended", "decision_result": "recommend"}])
    )
    assert "当前状态" in translated_df.columns
    assert "决策结果" in translated_df.columns

    provider = build_prepared_row_provider(get_integration_settings())
    provider_rows = provider.load_prepared_rows(["amazon_new_releases"])
    assert provider_rows

    os.environ["SCAN_PIPELINE_MODE"] = "hybrid"
    os.environ["AMAZON_SCAN_MODE"] = "sample"
    os.environ["SELLER_SPRITE_SCAN_MODE"] = "sample"
    os.environ["SELLER_SPRITE_VALIDATION_MODE"] = "sample"
    hybrid_provider = build_prepared_row_provider(get_integration_settings())
    hybrid_rows = hybrid_provider.load_prepared_rows(["amazon_new_releases", "seller_sprite_growth_rank"])
    assert hybrid_rows
    os.environ["SCAN_PIPELINE_MODE"] = "sample"

    from src.api.app import app

    client = TestClient(app)

    health = client.get("/api/v1/health")
    assert health.status_code == 200

    overview = client.get("/api/v1/dashboard/overview")
    assert overview.status_code == 200
    overview_data = overview.json()["data"]
    assert "today_scanned" in overview_data
    assert "today_validated" in overview_data

    products = client.get("/api/v1/products?page=1&page_size=5")
    assert products.status_code == 200
    product_items = products.json()["data"]["items"]
    assert product_items
    first_product = product_items[0]
    product_id = first_product["id"]

    product_detail = client.get(f"/api/v1/products/{product_id}")
    assert product_detail.status_code == 200
    detail_data = product_detail.json()["data"]
    assert detail_data["latest_validation"] is not None
    assert detail_data["latest_google_trend"] is not None
    assert detail_data["latest_cost_estimate"] is not None
    assert detail_data["latest_score"] is not None

    reject_without_tag = client.post(
        f"/api/v1/products/{product_id}/decisions",
        json={
            "decision_stage": "smoke_test",
            "decision_result": "reject",
            "reason_tags": [],
            "reason_text": "",
            "operator_name": "Smoke Test",
        },
    )
    assert reject_without_tag.status_code == 400

    recommend_without_text = client.post(
        f"/api/v1/products/{product_id}/decisions",
        json={
            "decision_stage": "smoke_test",
            "decision_result": "recommend",
            "reason_tags": ["ok"],
            "reason_text": "",
            "operator_name": "Smoke Test",
        },
    )
    assert recommend_without_text.status_code == 400

    valid_decision = client.post(
        f"/api/v1/products/{product_id}/decisions",
        json={
            "decision_stage": "smoke_test",
            "decision_result": "watch",
            "reason_tags": ["smoke_test"],
            "reason_text": "flow works",
            "operator_name": "Smoke Test",
        },
    )
    assert valid_decision.status_code == 200
    assert valid_decision.json()["data"]["current_status"] == "watchlist"

    decisions = client.get("/api/v1/decisions?operator_name=Smoke%20Test")
    assert decisions.status_code == 200
    assert decisions.json()["data"]["pagination"]["total"] >= 1

    tasks = client.get("/api/v1/tasks?page=1&page_size=5")
    assert tasks.status_code == 200
    assert tasks.json()["data"]["pagination"]["total"] >= 1

    new_task = client.post(
        "/api/v1/tasks/scan/run",
        json={
            "source_types": ["amazon_new_releases", "seller_sprite_growth_rank"],
            "force": False,
        },
    )
    assert new_task.status_code == 200
    retry_task_id = new_task.json()["data"]["task_run_id"]

    scheduler_run = client.post("/api/v1/tasks/scheduler/run?execute=true&allow_early=true")
    assert scheduler_run.status_code == 200
    scheduler_data = scheduler_run.json()["data"]
    assert scheduler_data["created"] is True
    assert scheduler_data["executed"] is True
    assert scheduler_data["created_task_run_id"] is not None

    scheduler_run_again = client.post("/api/v1/tasks/scheduler/run?execute=true&allow_early=true")
    assert scheduler_run_again.status_code == 200
    scheduler_data_again = scheduler_run_again.json()["data"]
    assert scheduler_data_again["created"] is False
    assert scheduler_data_again["skipped_reason"] == "already_scheduled"

    execute_task = client.post(f"/api/v1/tasks/{retry_task_id}/execute")
    assert execute_task.status_code == 200
    execution_data = execute_task.json()["data"]
    assert execution_data["status"] == "success"
    assert execution_data["raw_scan_records"] > 0
    assert execution_data["processed_products"] > 0

    retry = client.post(f"/api/v1/tasks/{retry_task_id}/retry")
    assert retry.status_code == 200
    assert retry.json()["data"]["status"] == "pending"

    execute_pending = client.post("/api/v1/tasks/execute-pending?limit=1")
    assert execute_pending.status_code == 200
    pending_items = execute_pending.json()["data"]["items"]
    assert pending_items
    assert pending_items[0]["status"] == "success"

    overview_after_execution = client.get("/api/v1/dashboard/overview")
    assert overview_after_execution.status_code == 200
    overview_after_data = overview_after_execution.json()["data"]
    assert overview_after_data["today_scanned"] > 0
    assert overview_after_data["today_validated"] > 0
    assert overview_after_data["unread_push_items"] > 0

    inbox = client.get("/api/v1/inbox?unread_only=true&limit=5")
    assert inbox.status_code == 200
    inbox_data = inbox.json()["data"]
    assert inbox_data["unread_count"] > 0
    assert inbox_data["items"]
    inbox_item_id = inbox_data["items"][0]["id"]

    read_item = client.post(f"/api/v1/inbox/items/{inbox_item_id}/read")
    assert read_item.status_code == 200
    assert read_item.json()["data"]["id"] == inbox_item_id

    rules = client.get("/api/v1/config/rules")
    assert rules.status_code == 200
    assert rules.json()["data"]["version_name"]

    gates = client.get("/api/v1/config/category-gates")
    assert gates.status_code == 200
    assert gates.json()["data"]["items"]

    cost = client.get("/api/v1/config/cost-parameters")
    assert cost.status_code == 200
    assert cost.json()["data"]["current_cost_parameters"] is not None
    assert cost.json()["data"]["active_fee_schedule"] is not None

    push_batches = client.get("/api/v1/push-batches?page=1&page_size=1")
    assert push_batches.status_code == 200
    push_items = push_batches.json()["data"]["items"]
    assert push_items
    batch_id = push_items[0]["id"]

    push_detail = client.get(f"/api/v1/push-batches/{batch_id}")
    assert push_detail.status_code == 200
    assert push_detail.json()["data"]["items"]

    resend = client.post(f"/api/v1/push-batches/{batch_id}/resend")
    assert resend.status_code == 501

    print("smoke_test_passed", True)
    print("validated_product_id", product_id)
    print("validated_push_batch_id", batch_id)


if __name__ == "__main__":
    main()
