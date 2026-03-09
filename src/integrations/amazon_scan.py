from __future__ import annotations

import html
import re
from decimal import Decimal
from typing import Iterable, Optional

import httpx

from src.db.enums import SourceType
from src.integrations.types import ScanCandidate


ASIN_PATTERN = re.compile(r'data-asin="([A-Z0-9]{10})"', re.IGNORECASE)
PRICE_PATTERN = re.compile(r"\$([0-9]+(?:\.[0-9]{2})?)")
TITLE_PATTERNS = [
    re.compile(r'alt="([^"]{6,300})"'),
    re.compile(r'aria-label="([^"]{6,300})"'),
    re.compile(r'<span[^>]*class="[^"]*a-size-base-plus[^"]*"[^>]*>(.*?)</span>', re.IGNORECASE | re.DOTALL),
]


class AmazonNewReleasesHttpScanner:
    def fetch(self, urls: list[str], *, limit: int) -> list[ScanCandidate]:
        if not urls:
            raise ValueError("AMAZON_NEW_RELEASES_URLS is required when AMAZON_SCAN_MODE=http_html")

        seen_asins: set[str] = set()
        results: list[ScanCandidate] = []
        headers = {
            "user-agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0 Safari/537.36"
            ),
            "accept-language": "en-US,en;q=0.9",
        }
        with httpx.Client(timeout=20.0, follow_redirects=True, headers=headers) as client:
            for url in urls:
                try:
                    response = client.get(url)
                    response.raise_for_status()
                except Exception:
                    continue
                candidates = parse_amazon_new_releases_html(response.text, source_value=url)
                for candidate in candidates:
                    if candidate.asin in seen_asins:
                        continue
                    seen_asins.add(candidate.asin)
                    results.append(candidate)
                    if len(results) >= limit:
                        return results
        return results


def parse_amazon_new_releases_html(html_text: str, *, source_value: str) -> list[ScanCandidate]:
    matches = list(ASIN_PATTERN.finditer(html_text))
    candidates: list[ScanCandidate] = []
    for rank, match in enumerate(matches, start=1):
        asin = match.group(1).upper()
        start = match.start()
        end = matches[rank].start() if rank < len(matches) else min(len(html_text), start + 4000)
        block = html_text[start:end]
        title = _extract_title(block) or f"Amazon New Release {asin}"
        price = _extract_price(block)
        candidates.append(
            ScanCandidate(
                asin=asin,
                title=title,
                source_type=SourceType.AMAZON_NEW_RELEASES,
                source_value=source_value,
                source_rank=rank,
                price=price,
            )
        )
    return _dedupe_candidates(candidates)


def _extract_title(block: str) -> Optional[str]:
    for pattern in TITLE_PATTERNS:
        match = pattern.search(block)
        if not match:
            continue
        candidate = re.sub(r"<[^>]+>", " ", match.group(1))
        candidate = html.unescape(" ".join(candidate.split()))
        if len(candidate) >= 6:
            return candidate
    return None


def _extract_price(block: str) -> Optional[Decimal]:
    match = PRICE_PATTERN.search(block)
    if not match:
        return None
    return Decimal(match.group(1))


def _dedupe_candidates(candidates: Iterable[ScanCandidate]) -> list[ScanCandidate]:
    deduped: list[ScanCandidate] = []
    seen: set[str] = set()
    for candidate in candidates:
        if candidate.asin in seen:
            continue
        seen.add(candidate.asin)
        deduped.append(candidate)
    return deduped
