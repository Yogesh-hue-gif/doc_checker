from datetime import datetime
from pathlib import Path
from docx import Document
from models import DocumentSession


def save_new_copy(session: DocumentSession, target_path: Path) -> Path:
    if target_path.resolve() == session.source_path.resolve():
        target_path = target_path.with_name(
            f"{target_path.stem}_corrected{target_path.suffix}"
        )

    rendered = session.rendered_blocks()
    ext = session.source_path.suffix.lower()

    if ext == ".docx":
        doc = Document(session.source_path)
        b_iter = iter(rendered)
        for p in doc.paragraphs:
            if p.text.strip():
                p.text = next(b_iter, p.text)
        for table in doc.tables:
            for row in table.rows:
                row_txt = " | ".join(c.text.strip() for c in row.cells)
                if row_txt.strip(" |"):
                    merged = next(b_iter, row_txt)
                    parts = [x.strip() for x in merged.split("|")]
                    for i, cell in enumerate(row.cells):
                        if i < len(parts):
                            cell.text = parts[i]
        out = target_path if target_path.suffix.lower() == ".docx" else target_path.with_suffix(".docx")
        doc.save(out)
    else:
        out = target_path if target_path.suffix else target_path.with_suffix(".txt")
        out.write_text("\n".join(rendered), encoding="utf-8")

    _write_audit_log(session, out)
    return out


def _write_audit_log(session: DocumentSession, saved_path: Path) -> None:
    log_path = saved_path.with_name(f"{saved_path.stem}_audit_log.txt")
    lines = [
        f"Source File (Untouched): {session.source_path}",
        f"Saved Copy: {saved_path}",
        f"Timestamp: {datetime.now().isoformat(timespec='seconds')}",
        f"Total Issues: {len(session.errors)}",
        "-" * 50,
    ]
    for err in session.errors:
        final_val = err.final_text if err.final_text is not None else err.original
        lines.append(
            f"{err.error_id} | {err.location} | {err.err_type} | "
            f"Decision={err.decision} | Original='{err.original}' -> Final='{final_val}'"
        )
    log_path.write_text("\n".join(lines), encoding="utf-8")
