from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from format_profiler import extract_document_snapshot


def inspect_against_profile(doc_path: Path, profile: dict[str, Any]) -> dict[str, Any]:
    snap = extract_document_snapshot(doc_path)
    issues: list[dict[str, Any]] = []

    allowed_exts = [e.lower() for e in profile.get("allowed_extensions", [])]
    if allowed_exts and snap["extension"].lower() not in allowed_exts:
        issues.append(
            {
                "code": "extension_mismatch",
                "severity": "error",
                "auto_fixable": False,
                "message": f"Extension '{snap['extension']}' not in allowed types {allowed_exts}.",
                "suggested_fix": f"Use one of {allowed_exts}.",
            }
        )

    struct = profile.get("structure", {})
    doc_headings_lower = {h.lower() for h in snap["headings"]}
    for req_h in struct.get("required_headings", []):
        if req_h.lower() not in doc_headings_lower:
            issues.append(
                {
                    "code": "missing_required_heading",
                    "severity": "error",
                    "auto_fixable": False,
                    "message": f"Missing required heading: '{req_h}'.",
                    "suggested_fix": f"Add section '{req_h}'.",
                }
            )

    doc_cols_lower = {c.lower(): c for c in snap["columns"]}
    for req_c in struct.get("required_columns", []):
        low = req_c.lower()
        if low not in doc_cols_lower:
            issues.append(
                {
                    "code": "missing_required_column",
                    "severity": "error",
                    "auto_fixable": False,
                    "message": f"Missing required column: '{req_c}'.",
                    "suggested_fix": f"Add column '{req_c}'.",
                }
            )
        elif doc_cols_lower[low] != req_c:
            issues.append(
                {
                    "code": "normalize_column_casing",
                    "severity": "warning",
                    "auto_fixable": True,
                    "message": f"Column casing '{doc_cols_lower[low]}' differs from '{req_c}'.",
                    "suggested_fix": f"Rename '{doc_cols_lower[low]}' -> '{req_c}'.",
                    "target_from": doc_cols_lower[low],
                    "target_to": req_c,
                }
            )

    doc_keys_lower = {k.lower() for k in snap["json_keys"]}
    for req_k in struct.get("required_json_keys", []):
        if req_k.lower() not in doc_keys_lower:
            issues.append(
                {
                    "code": "missing_required_json_key",
                    "severity": "error",
                    "auto_fixable": False,
                    "message": f"Missing required JSON key: '{req_k}'.",
                    "suggested_fix": f"Add key '{req_k}'.",
                }
            )

    metrics = profile.get("metrics", {})
    min_w = metrics.get("min_words", 0)
    max_w = metrics.get("max_words", 10**9)
    if snap["word_count"] < min_w or snap["word_count"] > max_w:
        issues.append(
            {
                "code": "word_count_outlier",
                "severity": "warning",
                "auto_fixable": False,
                "message": f"Word count ({snap['word_count']}) outside [{min_w}, {max_w}].",
                "suggested_fix": "Verify completeness or profile selection.",
            }
        )

    if snap["trailing_whitespace_lines"] > 0:
        issues.append(
            {
                "code": "trim_trailing_whitespace",
                "severity": "info",
                "auto_fixable": True,
                "message": f"{snap['trailing_whitespace_lines']} line(s) have trailing whitespace.",
                "suggested_fix": "Trim trailing spaces/tabs.",
            }
        )

    if snap["repeated_space_count"] > 0:
        issues.append(
            {
                "code": "collapse_repeated_spaces",
                "severity": "info",
                "auto_fixable": True,
                "message": f"{snap['repeated_space_count']} repeated space sequence(s) found.",
                "suggested_fix": "Collapse repeated spaces.",
            }
        )

    return {
        "file_path": str(doc_path),
        "format_name": profile.get("format_name"),
        "profile_version": profile.get("version"),
        "snapshot": snap,
        "issues": issues,
    }


def apply_safe_fixes_and_audit(
    doc_path: Path,
    profile: dict[str, Any],
    output_dir: Path,
    apply_safe_fixes: bool = True,
) -> dict[str, Any]:
    report = inspect_against_profile(doc_path, profile)
    applied_fixes: list[str] = []
    output_dir.mkdir(parents=True, exist_ok=True)

    out_doc_path: Path | None = output_dir / f"{doc_path.stem}_out{doc_path.suffix}"
    ext = doc_path.suffix.lower()

    if apply_safe_fixes and ext in {".txt", ".csv", ".json"}:
        original = doc_path.read_text(encoding="utf-8-sig", errors="replace")
        content = original
        codes = {i["code"] for i in report["issues"] if i.get("auto_fixable")}

        if "trim_trailing_whitespace" in codes:
            content = "\n".join(ln.rstrip(" \t") for ln in content.splitlines()) + (
                "\n" if original.endswith("\n") else ""
            )
            applied_fixes.append("trim_trailing_whitespace")

        if "collapse_repeated_spaces" in codes:
            content = re.sub(r"[ \t]{2,}", " ", content)
            applied_fixes.append("collapse_repeated_spaces")

        for issue in report["issues"]:
            if issue.get("code") == "normalize_column_casing" and issue.get("auto_fixable"):
                src_col = issue["target_from"]
                dst_col = issue["target_to"]
                lines = content.splitlines()
                if lines and src_col in lines[0]:
                    lines[0] = lines[0].replace(src_col, dst_col, 1)
                    content = "\n".join(lines) + ("\n" if original.endswith("\n") else "")
                    applied_fixes.append(f"normalize_column_casing:{src_col}->{dst_col}")

        out_doc_path.write_text(content, encoding="utf-8")
    else:
        out_doc_path = None

    audit_payload = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "source_file": str(doc_path),
        "output_file": str(out_doc_path) if out_doc_path else None,
        "format_profile": profile.get("format_name"),
        "profile_version": profile.get("version"),
        "safe_fixes_applied": applied_fixes,
        "issues_detected": report["issues"],
    }
    audit_path = output_dir / f"{doc_path.stem}_audit.json"
    audit_path.write_text(json.dumps(audit_payload, indent=2), encoding="utf-8")

    return {
        "report": report,
        "output_file": str(out_doc_path) if out_doc_path else None,
        "audit_file": str(audit_path),
        "applied_fixes": applied_fixes,
    }
