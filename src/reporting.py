from __future__ import annotations

from io import BytesIO
from typing import Dict

import pandas as pd
from jinja2 import Template


def to_excel_bytes(sheets: Dict[str, pd.DataFrame]) -> bytes:
    bio = BytesIO()
    with pd.ExcelWriter(bio, engine="openpyxl") as writer:
        for name, df in sheets.items():
            safe_name = name[:31]
            df.to_excel(writer, sheet_name=safe_name, index=False)
    return bio.getvalue()


HTML_TEMPLATE = """
<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <title>投决卡报告</title>
  <style>
    body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; margin: 32px; }
    h1, h2 { margin-bottom: 8px; }
    .cards { display: flex; gap: 12px; margin: 12px 0 24px 0; }
    .card { border: 1px solid #ddd; border-radius: 8px; padding: 12px; min-width: 140px; }
    table { border-collapse: collapse; width: 100%; margin-top: 8px; }
    th, td { border: 1px solid #ddd; padding: 6px 8px; font-size: 12px; }
    th { background: #f5f5f5; }
    .muted { color: #666; font-size: 12px; }
  </style>
</head>
<body>
  <h1>海外选品自动化分析系统 - 投决卡</h1>
  <div class="cards">
    {% for k, v in cards.items() %}
    <div class="card"><strong>{{ k }}</strong><br/>{{ v }}</div>
    {% endfor %}
  </div>
  <h2>建议投放产品（Top 20）</h2>
  <p class="muted">规则：S0通过 + 毛利率>40% + ROI>15% + 合规通过</p>
  {{ table_html }}
</body>
</html>
"""


def to_html_report(cards: Dict[str, float], candidates: pd.DataFrame) -> str:
    table_html = candidates.head(20).to_html(index=False, escape=False)
    return Template(HTML_TEMPLATE).render(cards=cards, table_html=table_html)
