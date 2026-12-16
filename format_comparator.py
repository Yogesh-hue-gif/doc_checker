from __future__ import annotations

from pathlib import Path
from typing import Any

from format_profiler import extract_document_snapshot, match_format_profile


def compare_document_to_profile(doc_path: Path, profile: dict[str, Any]) -> dict[str, Any]:
    target_snap = extract_document_snapshot(doc_path)
    match_info = match_format_profile(doc_path, [profile])

    expected_ext = profile.get("extension") or profile.get("expected_extension")
    actual_ext = target_snap.get("extension")

    expected_headings = [str(h).strip() for h in profile.get("headings", []) if str(h).strip()]
    actual_headings = [str(h).strip() for h in target_snap.get("headings", []) if str(h).strip()]
    missing_headings = [h for h in expected_headings if h.lower() not in {x.lower() for x in actual_headings}]
    extra_headings = [h for h in actual_headings if h.lower() not in {x.lower() for x in expected_headings}]

    expected_cols = [str(c).strip() for c in profile.get("columns", []) if str(c).strip()]
    actual_cols = [str(c).strip() for c in target_snap.get("columns", []) if str(c).strip()]
    missing_columns = [c for c in expected_cols if c.lower() not in {x.lower() for x in actual_cols}]
    extra_columns = [c for c in actual_cols if c.lower() not in {x.lower() for x in expected_cols}]

    style_diffs: list[dict[str, Any]] = []
    if expected_ext and actual_ext and str(expected_ext).lower() != str(actual_ext).lower():
        style_diffs.append(
            {
                "field": "extension",
                "expected": expected_ext,
                "actual": actual_ext,
            }
        )
    for key in ("trailing_whitespace_lines", "repeated_space_count"):
        val = int(target_snap.get(key, 0) or 0)
        if val > 0:
            style_diffs.append({"field": key, "expected": 0, "actual": val})

    layout_diffs: list[dict[str, Any]] = []
    if missing_columns or extra_columns:
        layout_diffs.append(
            {
                "field": "columns",
                "missing": missing_columns,
                "extra": extra_columns,
            }
        )
    for metric in ("line_count", "word_count", "char_count"):
        ref_val = profile.get(f"avg_{metric}")
        cur_val = target_snap.get(metric)
        if isinstance(ref_val, (int, float)) and ref_val > 0 and isinstance(cur_val, (int, float)):
            ratio = cur_val / ref_val
            if ratio < 0.5 or ratio > 2.0:
                layout_diffs.append(
                    {
                        "field": metric,
                        "reference_avg": round(float(ref_val), 2),
                        "actual": cur_val,
                    }
                )

    section_diffs = {
        "missing_headings": missing_headings,
        "extra_headings": extra_headings,
    }

    return {
        "document": doc_path.name,
        "profile_name": profile.get("name", "unnamed_profile"),
        "match_summary": match_info,
        "style_diffs": style_diffs,
        "layout_diffs": layout_diffs,
        "section_diffs": section_diffs,
        "has_differences": bool(style_diffs or layout_diffs or missing_headings or extra_headings),
    }