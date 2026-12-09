import json
import re
from collections import Counter
from pathlib import Path
from typing import Dict, List, Tuple
from models import DocBlock, DetectedError

RULES_DIR = Path(__file__).resolve().parent.parent / "rules"
OFFLINE_RULES_PATH = RULES_DIR / "offline_rules.json"
TEMPLATE_RULES_PATH = RULES_DIR / "template_rules.json"


def _load_json(path: Path, default: dict) -> dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8-sig"))
    return default


def run_all_engines(blocks: List[DocBlock], enabled_engines: set[str] | None = None) -> List[DetectedError]:
    rules = _load_json(
        OFFLINE_RULES_PATH,
        {"tech_typos": {}, "ambiguous_terms": [], "unit_conversions": {}, "pid_tag_pattern": ""},
    )
    tpl_rules = _load_json(TEMPLATE_RULES_PATH, {"required_sections": []})

    active = enabled_engines or {
        "formatting",
        "hierarchy",
        "toc_table",
        "grammar_vocab",
        "unit_param",
        "template",
        "ambiguity",
        "consistency",
        "standards",
    }

    errors: List[DetectedError] = []
    seq = 1

    def add_err(
        block_idx: int,
        location: str,
        engine: str,
        original: str,
        probable: str | None,
        confidence: str,
        reason: str,
    ) -> None:
        nonlocal seq
        errors.append(
            DetectedError(
                error_id=f"E{seq:03d}",
                block_idx=block_idx,
                location=location,
                err_type=engine,
                original=original,
                probable=probable,
                confidence=confidence,
                reason=reason,
            )
        )
        seq += 1

    # --- 1. Formatting Analyzer (font sizes + leading/trailing whitespace) ---
    if "formatting" in active:
        sizes = [b.meta.get("font_size") for b in blocks if b.meta.get("font_size") is not None]
        common_sz = Counter(sizes).most_common(1)[0][0] if sizes else None
        for idx, b in enumerate(blocks):
            sz = b.meta.get("font_size")
            if common_sz is not None and sz is not None and abs(sz - common_sz) >= 3.0:
                add_err(
                    idx,
                    b.location,
                    "formatting",
                    f"{sz}pt",
                    f"{common_sz}pt",
                    "Medium",
                    f"Font size {sz}pt differs from dominant {common_sz}pt body size.",
                )
            if b.text != b.text.strip():
                add_err(
                    idx,
                    b.location,
                    "formatting",
                    b.text,
                    b.text.strip(),
                    "High",
                    "Leading or trailing whitespace detected.",
                )

    # --- 2. Structural Hierarchy Analyzer ---
    if "hierarchy" in active:
        last_sec_num: int | None = None
        for idx, b in enumerate(blocks):
            m = re.match(r"^\s*(\d+)\.0\b\s+(.+)", b.text)
            if m:
                sec_no = int(m.group(1))
                if last_sec_num is not None and sec_no != last_sec_num + 1:
                    expected_str = f"{last_sec_num + 1}.0"
                    add_err(
                        idx,
                        b.location,
                        "hierarchy",
                        f"{sec_no}.0",
                        expected_str,
                        "Medium",
                        f"Section numbering jump from {last_sec_num}.0 to {sec_no}.0; confirm {expected_str}.",
                    )
                last_sec_num = sec_no

    # --- 3. Table of Contents & Engineering Table Engine ---
    if "toc_table" in active:
        heading_pages: Dict[str, int] = {}
        for b in blocks:
            pg = b.meta.get("page")
            if pg is not None:
                m_sec = re.match(r"^\s*(?:[IVX]+\.|[0-9]+(?:\.[0-9]+)*)\s+(.+)$", b.text.strip())
                if m_sec:
                    key = m_sec.group(1).strip().lower()[:40]
                    heading_pages.setdefault(key, pg)

        for idx, b in enumerate(blocks):
            # TOC entry pattern: "Title ..... 12"
            m_toc = re.match(r"^\s*(.+?)\s*\.{3,}\s*(\d+)\s*$", b.text.strip())
            if m_toc:
                toc_title = m_toc.group(1).strip().lower()[:40]
                toc_pg = int(m_toc.group(2))
                for h_key, actual_pg in heading_pages.items():
                    if toc_title and (toc_title in h_key or h_key in toc_title) and toc_pg != actual_pg:
                        add_err(
                            idx,
                            b.location,
                            "toc_table",
                            f"p.{toc_pg}",
                            f"p.{actual_pg}",
                            "Medium",
                            f"TOC page reference p.{toc_pg} differs from detected section page p.{actual_pg}.",
                        )
                        break

            # Table column alignment check
            cols = b.meta.get("cols")
            exp_cols = b.meta.get("expected_cols")
            if cols is not None and exp_cols is not None and exp_cols > 1 and cols != exp_cols:
                add_err(
                    idx,
                    b.location,
                    "toc_table",
                    f"{cols} cols",
                    f"{exp_cols} cols",
                    "Medium",
                    f"Row has {cols} columns vs {exp_cols} expected columns in table.",
                )

    # --- 4. Technical Grammar & Vocabulary Engine ---
    if "grammar_vocab" in active:
        typos: Dict[str, str] = rules.get("tech_typos", {})
        for idx, b in enumerate(blocks):
            txt = b.text
            for m in re.finditer(r"\b([A-Za-z]+)\s+\1\b", txt, flags=re.IGNORECASE):
                add_err(idx, b.location, "grammar_vocab", m.group(0), m.group(1), "High", "Duplicate consecutive word.")

            for m in re.finditer(r"([.,!?;:])\1+", txt):
                add_err(idx, b.location, "grammar_vocab", m.group(0), m.group(1), "High", "Repeated punctuation mark.")

            for m in re.finditer(r"(?<!^)[ ]{2,}", txt):
                add_err(idx, b.location, "grammar_vocab", m.group(0), " ", "High", "Multiple consecutive spaces.")

            for m in re.finditer(r"\b([A-Za-z]+)\b", txt):
                w = m.group(1)
                low = w.lower()
                if low in typos:
                    fix = typos[low]
                    if w.istitle() and fix.islower():
                        fix = fix.capitalize()
                    add_err(idx, b.location, "grammar_vocab", w, fix, "High", f"Technical typo/spelling check -> '{fix}'.")

    # --- 5. Parameter Extraction & Unit Normalizer ---
    if "unit_param" in active:
        for idx, b in enumerate(blocks):
            txt = b.text
            for m in re.finditer(r"\b(\d+(?:\.\d+)?)(°C|°F|K|mm|cm|m|kg|g|bar|Pa|kPa|MPa|Hz|kHz|MHz|GHz)\b", txt):
                num, unit = m.group(1), m.group(2)
                add_err(
                    idx,
                    b.location,
                    "unit_param",
                    m.group(0),
                    f"{num} {unit}",
                    "High",
                    "Missing space between numeric value and SI/engineering unit.",
                )

            for m in re.finditer(r"\b(\d+(?:\.\d+)?)\s*°F\b", txt):
                f_val = float(m.group(1))
                c_val = round((f_val - 32.0) * 5.0 / 9.0, 2)
                add_err(
                    idx,
                    b.location,
                    "unit_param",
                    m.group(0),
                    f"{c_val} °C",
                    "Medium",
                    f"Imperial °F value ({f_val} °F) detected; probable SI equivalent is {c_val} °C.",
                )

    # --- 6. Fixed Template Analyzer ---
    if "template" in active and blocks:
        req_sections = tpl_rules.get("required_sections", [])
        full_text_low = "\n".join(b.text.lower() for b in blocks)
        for sec in req_sections:
            if sec.lower() not in full_text_low:
                add_err(
                    0,
                    "Document",
                    "template",
                    f"Missing '{sec}'",
                    None,
                    "High",
                    f"Required template section '{sec}' not found in document.",
                )

    # --- 7. Semantic Ambiguity Engine ---
    if "ambiguity" in active:
        amb_terms = [t.lower() for t in rules.get("ambiguous_terms", [])]
        for idx, b in enumerate(blocks):
            low_txt = b.text.lower()
            for term in amb_terms:
                if term in low_txt:
                    m = re.search(re.escape(term), b.text, flags=re.IGNORECASE)
                    if m:
                        add_err(
                            idx,
                            b.location,
                            "ambiguity",
                            m.group(0),
                            None,
                            "Medium",
                            f"Ambiguous/unmeasurable term '{m.group(0)}'; replace with concrete value manually.",
                        )

    # --- 8. Logical Consistency Analyzer ---
    if "consistency" in active:
        seen_params: Dict[str, Tuple[str, int, str]] = {}
        for idx, b in enumerate(blocks):
            for m in re.finditer(r"\b([A-Za-z][A-Za-z0-9_ -]{1,25}?)\s*[:=]\s*(\d+(?:\.\d+)?)\b", b.text):
                key = m.group(1).strip().lower()
                val = m.group(2)
                if key in seen_params and seen_params[key][0] != val:
                    prev_val, _, prev_loc = seen_params[key]
                    add_err(
                        idx,
                        b.location,
                        "consistency",
                        val,
                        prev_val,
                        "Medium",
                        f"Conflicting value for '{m.group(1).strip()}': '{val}' here vs '{prev_val}' at {prev_loc}.",
                    )
                else:
                    seen_params[key] = (val, idx, b.location)

    # --- 9. Local Standards Compliance (IEEE & P&ID) ---
    if "standards" in active:
        for idx, b in enumerate(blocks):
            if re.match(r"^\s*Abstract\s*--\s*", b.text):
                add_err(
                    idx,
                    b.location,
                    "standards",
                    "Abstract--",
                    "Abstract—",
                    "High",
                    "IEEE style uses em-dash (Abstract—) rather than double hyphen (--).",
                )
            for m in re.finditer(r"\b(TI|PI|FI|LI|FIC|PIC|TIC|XV|HV|PV)(\d{2,4})\b", b.text):
                prefix, num = m.group(1), m.group(2)
                add_err(
                    idx,
                    b.location,
                    "standards",
                    m.group(0),
                    f"{prefix}-{num}",
                    "Medium",
                    f"P&ID instrument/valve tag missing hyphen; probable format '{prefix}-{num}'.",
                )

    return errors
