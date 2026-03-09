from __future__ import annotations

from enum import Enum


class UserRole(str, Enum):
    ADMIN = "admin"
    OPERATOR = "operator"
    OWNER = "owner"
    VIEWER = "viewer"


class SourceType(str, Enum):
    AMAZON_NEW_RELEASES = "amazon_new_releases"
    SELLER_SPRITE_RND_NEW_RANK = "seller_sprite_rnd_new_rank"
    SELLER_SPRITE_POTENTIAL_SINGLE_VARIANT = "seller_sprite_potential_single_variant"
    SELLER_SPRITE_GROWTH_RANK = "seller_sprite_growth_rank"
    SELLER_SPRITE_POTENTIAL_MARKET = "seller_sprite_potential_market"
    SELLER_SPRITE_UNMET_MARKET = "seller_sprite_unmet_market"
    CATEGORY_SCAN = "category_scan"
    KEYWORD_SCAN = "keyword_scan"


class GateStatus(str, Enum):
    PENDING = "pending"
    BLOCKED = "blocked"
    PASSED = "passed"
    MANUAL_PASSED = "manual_passed"


class PolicyLevel(str, Enum):
    HARD_BLOCK = "hard_block"
    SOFT_BLOCK = "soft_block"
    PREFERRED = "preferred"


class ValidationStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    MANUAL_OVERRIDE = "manual_override"


class TrendDirection(str, Enum):
    UP = "up"
    FLAT = "flat"
    DOWN = "down"
    UNKNOWN = "unknown"


class ProductStatus(str, Enum):
    NEW = "new"
    VERIFYING = "verifying"
    VERIFIED = "verified"
    RANKED = "ranked"
    PUSHED = "pushed"
    MANUAL_REVIEW = "manual_review"
    REJECTED = "rejected"
    WATCHLIST = "watchlist"
    NEXT_ROUND = "next_round"
    RECOMMENDED = "recommended"


class DecisionResult(str, Enum):
    REJECT = "reject"
    WATCH = "watch"
    NEXT_ROUND = "next_round"
    RECOMMEND = "recommend"


class MarginConfidence(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class SendStatus(str, Enum):
    PENDING = "pending"
    SUCCESS = "success"
    FAILED = "failed"


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    PARTIAL_SUCCESS = "partial_success"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskType(str, Enum):
    SCAN = "scan"
    CATEGORY_GATE = "category_gate"
    SELLER_SPRITE_VALIDATION = "seller_sprite_validation"
    GOOGLE_TREND_VALIDATION = "google_trend_validation"
    COST_ESTIMATE = "cost_estimate"
    SCORING = "scoring"
    PUSH = "push"
    IMPORT = "import"


LEGACY_DEFAULT_SCAN_SOURCE_TYPES = [
    SourceType.AMAZON_NEW_RELEASES.value,
    SourceType.SELLER_SPRITE_GROWTH_RANK.value,
]

DEFAULT_SCAN_SOURCE_TYPES = [
    SourceType.AMAZON_NEW_RELEASES.value,
    SourceType.SELLER_SPRITE_RND_NEW_RANK.value,
    SourceType.SELLER_SPRITE_POTENTIAL_SINGLE_VARIANT.value,
    SourceType.SELLER_SPRITE_GROWTH_RANK.value,
    SourceType.SELLER_SPRITE_POTENTIAL_MARKET.value,
    SourceType.SELLER_SPRITE_UNMET_MARKET.value,
]


def preferred_scan_source_types(source_types: list[str] | None = None) -> list[str]:
    if not source_types:
        return list(DEFAULT_SCAN_SOURCE_TYPES)
    normalized = [value for value in source_types if value]
    if set(normalized) == set(LEGACY_DEFAULT_SCAN_SOURCE_TYPES):
        return list(DEFAULT_SCAN_SOURCE_TYPES)
    return normalized
