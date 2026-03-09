from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

import pandas as pd

from src.db.enums import SourceType
from src.db.seed import (
    PreparedRow,
    decimal_or_none,
    normalize_text,
    prepare_rows,
    select_source_type,
)


class SampleWorkbookRepository:
    def __init__(self, workbook_path: Path, sheet_name: str) -> None:
        self.workbook_path = workbook_path
        self.sheet_name = sheet_name

    def prepared_rows(self, source_types: Optional[list[str]] = None) -> list[PreparedRow]:
        rows = prepare_rows(self.workbook_path, self.sheet_name)
        if not source_types:
            return rows
        allowed = set(source_types)
        return [row for row in rows if row.source_type.value in allowed]

    def find_record(
        self,
        asin: str,
        *,
        preferred_source_type: Optional[SourceType] = None,
    ) -> Optional[dict[str, Any]]:
        asin_normalized = asin.strip().upper()
        candidates = [
            record
            for record in _load_sample_records(str(self.workbook_path), self.sheet_name)
            if str(record.get("asin", "")).strip().upper() == asin_normalized
        ]
        if not candidates:
            return None
        if preferred_source_type is not None:
            for record in candidates:
                source_type = select_source_type(
                    decimal_or_none(record.get("sales_growth"), scale="0.01"),
                    _bool_from_value(record.get("new_hit_flag")),
                )
                if source_type == preferred_source_type:
                    return dict(record)
        return dict(candidates[0])


@lru_cache(maxsize=4)
def _load_sample_records(workbook_path: str, sheet_name: str) -> list[dict[str, Any]]:
    dataframe = pd.read_excel(workbook_path, sheet_name=sheet_name)
    records: list[dict[str, Any]] = []
    for row in dataframe.to_dict(orient="records"):
        normalized = dict(row)
        normalized["asin"] = normalize_text(row.get("asin"))
        normalized["title"] = normalize_text(row.get("title"))
        normalized["category"] = normalize_text(row.get("category"))
        normalized["category_path"] = normalize_text(row.get("category_path"))
        normalized["brand"] = normalize_text(row.get("brand"))
        records.append(normalized)
    return records


def _bool_from_value(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "y", "是"}
