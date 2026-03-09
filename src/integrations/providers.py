from __future__ import annotations

from pathlib import Path
from typing import Optional, Protocol

from src.db.enums import SourceType
from src.db.seed import (
    PreparedRow,
    build_prepared_row,
)
from src.integrations.amazon_scan import AmazonNewReleasesHttpScanner
from src.integrations.config import IntegrationSettings, get_integration_settings
from src.integrations.export_parsers import load_export_records
from src.integrations.sample_data import SampleWorkbookRepository
from src.integrations.seller_sprite_product_research import SellerSpriteProductResearchScanner
from src.integrations.seller_sprite_rpa import SellerSpriteRPAValidator
from src.integrations.types import ScanCandidate, SellerSpriteValidationSnapshot


SELLER_SPRITE_SOURCE_TYPES = [
    SourceType.SELLER_SPRITE_RND_NEW_RANK,
    SourceType.SELLER_SPRITE_POTENTIAL_SINGLE_VARIANT,
    SourceType.SELLER_SPRITE_GROWTH_RANK,
    SourceType.SELLER_SPRITE_POTENTIAL_MARKET,
    SourceType.SELLER_SPRITE_UNMET_MARKET,
]


class PreparedRowProvider(Protocol):
    def load_prepared_rows(self, source_types: list[str]) -> list[PreparedRow]:
        ...


def build_prepared_row_provider(settings: Optional[IntegrationSettings] = None) -> PreparedRowProvider:
    runtime = settings or get_integration_settings()
    if runtime.scan_pipeline_mode == "sample":
        return SamplePreparedRowProvider(runtime.sample_workbook_path, runtime.sample_sheet_name)
    return HybridPreparedRowProvider(runtime)


class SamplePreparedRowProvider:
    def __init__(self, workbook_path: Path, sheet_name: str) -> None:
        self.repository = SampleWorkbookRepository(workbook_path, sheet_name)

    def load_prepared_rows(self, source_types: list[str]) -> list[PreparedRow]:
        return self.repository.prepared_rows(source_types)


class HybridPreparedRowProvider:
    def __init__(self, settings: IntegrationSettings) -> None:
        self.settings = settings
        self.sample_repository = SampleWorkbookRepository(settings.sample_workbook_path, settings.sample_sheet_name)

    def load_prepared_rows(self, source_types: list[str]) -> list[PreparedRow]:
        prepared_rows: list[PreparedRow] = []
        requested = set(source_types or [])
        if not requested or SourceType.AMAZON_NEW_RELEASES.value in requested:
            try:
                prepared_rows.extend(self._load_amazon_new_releases())
            except Exception:
                pass
        requested_seller_sprite_types = [
            source_type for source_type in SELLER_SPRITE_SOURCE_TYPES if not requested or source_type.value in requested
        ]
        for source_type in requested_seller_sprite_types:
            try:
                prepared_rows.extend(self._load_seller_sprite_source(source_type))
            except Exception:
                continue
        return prepared_rows

    def _load_amazon_new_releases(self) -> list[PreparedRow]:
        if self.settings.amazon_scan_mode == "sample":
            return self.sample_repository.prepared_rows([SourceType.AMAZON_NEW_RELEASES.value])

        if self.settings.amazon_scan_mode != "http_html":
            raise ValueError(f"unsupported AMAZON_SCAN_MODE: {self.settings.amazon_scan_mode}")

        if not self.settings.amazon_new_releases_urls:
            return []
        candidates = AmazonNewReleasesHttpScanner().fetch(
            self.settings.amazon_new_releases_urls,
            limit=self.settings.scan_limit_per_source,
        )
        return self._prepare_from_candidates(candidates)

    def _load_seller_sprite_source(self, source_type: SourceType) -> list[PreparedRow]:
        if self.settings.seller_sprite_scan_mode == "sample":
            return self.sample_repository.prepared_rows([SourceType.SELLER_SPRITE_GROWTH_RANK.value])

        if self.settings.seller_sprite_scan_mode == "file_export":
            export_path = self.settings.seller_sprite_growth_export_path
            if export_path is None:
                raise ValueError("SELLER_SPRITE_GROWTH_EXPORT_PATH is required when SELLER_SPRITE_SCAN_MODE=file_export")
            records = load_export_records(export_path, source_type=source_type)
            return [build_prepared_row(record, index) for index, record in enumerate(records, start=1)]

        if self.settings.seller_sprite_scan_mode == "product_research_api":
            records = SellerSpriteProductResearchScanner(self.settings).fetch_records(
                source_type,
                limit=self.settings.scan_limit_per_source,
            )
            return [build_prepared_row(record, index) for index, record in enumerate(records, start=1)]

        raise ValueError(f"unsupported SELLER_SPRITE_SCAN_MODE: {self.settings.seller_sprite_scan_mode}")

    def _prepare_from_candidates(self, candidates: list[ScanCandidate]) -> list[PreparedRow]:
        prepared_rows: list[PreparedRow] = []
        for candidate in candidates:
            record = self.sample_repository.find_record(candidate.asin, preferred_source_type=candidate.source_type)
            if self.settings.seller_sprite_validation_mode == "browser_rpa":
                snapshot = SellerSpriteRPAValidator(self.settings).validate_candidate(candidate)
                record = self._merge_candidate_snapshot(candidate, snapshot, base_record=record)
            elif record is not None:
                record = dict(record)
            else:
                record = self._merge_candidate_snapshot(candidate, SellerSpriteValidationSnapshot(), base_record=None)

            record["title"] = candidate.title
            record["price"] = candidate.price or record.get("price")
            record["source_value"] = candidate.source_value
            record["source_type"] = candidate.source_type.value
            record["new_hit_flag"] = candidate.source_type == SourceType.AMAZON_NEW_RELEASES
            prepared_rows.append(build_prepared_row(record, candidate.source_rank))
        return prepared_rows

    def _merge_candidate_snapshot(
        self,
        candidate: ScanCandidate,
        snapshot: SellerSpriteValidationSnapshot,
        *,
        base_record: Optional[dict],
    ) -> dict:
        record = dict(base_record or {})
        record.setdefault("asin", candidate.asin)
        record.setdefault("title", candidate.title)
        record.setdefault("category", candidate.category)
        record.setdefault("category_path", candidate.category_path or snapshot.category_path)
        record.setdefault("brand", candidate.brand)
        record["price"] = candidate.price or record.get("price")
        record["monthly_sales"] = snapshot.monthly_sales if snapshot.monthly_sales is not None else record.get("monthly_sales")
        record["sales_growth"] = snapshot.sales_growth if snapshot.sales_growth is not None else record.get("sales_growth")
        record["rating"] = snapshot.rating if snapshot.rating is not None else record.get("rating")
        record["review_count"] = snapshot.review_count if snapshot.review_count is not None else record.get("review_count")
        record["days_on_market"] = (
            snapshot.days_on_market if snapshot.days_on_market is not None else record.get("days_on_market")
        )
        record["monthly_revenue"] = (
            snapshot.monthly_revenue if snapshot.monthly_revenue is not None else record.get("monthly_revenue")
        )
        record["size_tier"] = snapshot.size_tier or record.get("size_tier")
        record["fba_fee"] = snapshot.fba_fee if snapshot.fba_fee is not None else record.get("fba_fee")
        record["product_concentration_top12"] = (
            snapshot.product_concentration_top12
            if snapshot.product_concentration_top12 is not None
            else record.get("product_concentration_top12", 0.65)
        )
        record.setdefault("forbidden_category_flag", False)
        record.setdefault("reject_reasons", None)
        return record
