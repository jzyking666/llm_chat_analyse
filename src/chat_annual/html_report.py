"""Public entry point for standalone, offline-readable HTML reports."""
from __future__ import annotations

import json
from typing import Any
from .reading_report import render_reading_report, reading_css


def render_html_report(analysis: dict[str, Any], llm_insights: dict[str, Any] | None = None) -> str:
    return render_reading_report(analysis, llm_insights)


def analysis_json_script(analysis: dict[str, Any], insights: dict[str, Any] | None = None) -> str:
    return json.dumps({'analysis':analysis,'insights':insights or {}},ensure_ascii=False)


def _css():
    return reading_css()
