import html
import sys
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QTextBlockFormat, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
    QPushButton, QSplitter, QTextEdit, QVBoxLayout, QWidget
)
from engines.suite import run_all_engines
from exporter import save_new_copy
from models import DocumentSession
from parsers import SUPPORTED_EXTS, parse_file


ENGINE_LABELS = [
    ("formatting", "Formatting"),
    ("hierarchy", "Hierarchy"),
    ("toc_table", "TOC & Tables"),
    ("grammar_vocab", "Grammar & Vocab"),
    ("unit_param", "Units & Params"),
    ("template", "Template"),
    ("ambiguity", "Ambiguity"),
    ("consistency", "Consistency"),
    ("standards", "Standards"),
]

APP_STYLESHEET = """
QMainWindow, QWidget#rootCanvas {
    background-color: #FFFBF7;
    color: #1F2937;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 13px;
}

QFrame#headerCard, QFrame#paneCard, QFrame#inspectorCard {
    background-color: #FFFFFF;
    border: 1px solid #F1E5D8;
    border-radius: 12px;
}

QCheckBox {
    color: #1F2937;
    font-weight: 600;
    font-size: 12px;
    spacing: 5px;
    padding: 4px 8px;
    background-color: #FFF7ED;
    border: 1px solid #FED7AA;
    border-radius: 6px;
}

QCheckBox:checked {
    background-color: #FFEDD5;
    color: #9A3412;
    border-color: #FB923C;
}

QLabel#appTitle {
    font-size: 18px;
    font-weight: 700;
    color: #111827;
}

QLabel#appSubtitle {
    font-size: 12px;
    color: #6B7280;
}

QLabel#sectionTitle {
    font-size: 13px;
    font-weight: 700;
    color: #9A3412;
    padding-bottom: 4px;
}

QLabel#statBadge {
    background-color: #FFF7ED;
    color: #C2410C;
    border: 1px solid #FED7AA;
    border-radius: 10px;
    padding: 4px 10px;
    font-weight: 600;
    font-size: 12px;
}

QLabel#actionBanner {
    background-color: #FFEDD5;
    color: #9A3412;
    border-radius: 6px;
    padding: 5px 10px;
    font-weight: 600;
    font-size: 12px;
}

QLabel#detailBox {
    background-color: #FFF9F2;
    border: 1px solid #FDE68A;
    border-radius: 8px;
    padding: 10px;
    color: #1F2937;
}

QPushButton {
    border-radius: 8px;
    padding: 8px 12px;
    font-weight: 600;
    border: 1px solid #D1D5DB;
    background-color: #FFFFFF;
    color: #1F2937;
}

QPushButton:hover {
    background-color: #FFF7ED;
    border-color: #F97316;
}

QPushButton:disabled {
    background-color: #F3F4F6;
    color: #9CA3AF;
    border-color: #E5E7EB;
}

QPushButton#primaryBtn {
    background-color: #EA580C;
    color: #FFFFFF;
    border: none;
}

QPushButton#primaryBtn:hover {
    background-color: #C2410C;
}

QPushButton#confirmBtn {
    background-color: #16A34A;
    color: #FFFFFF;
    border: none;
}

QPushButton#confirmBtn:hover {
    background-color: #15803D;
}

QPushButton#saveBtn {
    background-color: #1F2937;
    color: #FFFFFF;
    border: none;
}

QPushButton#saveBtn:hover {
    background-color: #111827;
}

QTextEdit {
    background-color: #FFFFFF;
    border: 1px solid #F1E5D8;
    border-radius: 8px;
    padding: 16px 20px;
    font-family: "Georgia", "Segoe UI", serif;
    font-size: 14px;
    color: #1F2937;
}

QListWidget {
    background-color: #FFFEFC;
    border: 1px solid #F3E8DD;
    border-radius: 8px;
    padding: 4px;
    outline: none;
}

QListWidget::item {
    padding: 7px 10px;
    margin: 2px 0px;
    border-radius: 6px;
    color: #1F2937;
}

QListWidget::item:selected {
    background-color: #FFEDD5;
    color: #9A3412;
    font-weight: 700;
}

QLineEdit {
    background-color: #FFFFFF;
    border: 1px solid #FDBA74;
    border-radius: 8px;
    padding: 8px 10px;
    color: #111827;
}

QLineEdit:focus {
    border: 2px solid #EA580C;
}
"""


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("DocVerify Offline — Paper & Document Integrity Reviewer")
        self.resize(1420, 900)
        self.session: DocumentSession | None = None
        self.engine_checks: dict[str, QCheckBox] = {}

        root = QWidget()
        root.setObjectName("rootCanvas")
        self.setCentralWidget(root)
        main_layout = QVBoxLayout(root)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(10)

        # 1. Header Card
        header = QFrame()
        header.setObjectName("headerCard")
        h_lay = QHBoxLayout(header)
        h_lay.setContentsMargins(16, 12, 16, 12)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        lbl_title = QLabel("DocVerify Offline Paper Inspector")
        lbl_title.setObjectName("appTitle")
        self.lbl_info = QLabel("100% Offline • Natural Paper View • Non-Destructive Copy Export")
        self.lbl_info.setObjectName("appSubtitle")
        title_col.addWidget(lbl_title)
        title_col.addWidget(self.lbl_info)
        h_lay.addLayout(title_col, 1)

        self.badge_blocks = QLabel("Sections: 0")
        self.badge_blocks.setObjectName("statBadge")
        self.badge_pending = QLabel("Pending: 0")
        self.badge_pending.setObjectName("statBadge")
        self.badge_resolved = QLabel("Resolved: 0")
        self.badge_resolved.setObjectName("statBadge")

        h_lay.addWidget(self.badge_blocks)
        h_lay.addWidget(self.badge_pending)
        h_lay.addWidget(self.badge_resolved)
        h_lay.addSpacing(8)

        self.btn_open = QPushButton("Open Document")
        self.btn_open.setObjectName("primaryBtn")
        self.btn_save = QPushButton("Save New Copy")
        self.btn_save.setObjectName("saveBtn")
        self.btn_save.setEnabled(False)

        h_lay.addWidget(self.btn_open)
        h_lay.addWidget(self.btn_save)
        main_layout.addWidget(header)

        # 1b. Engine Toggle Strip
        engine_bar = QFrame()
        engine_bar.setObjectName("headerCard")
        e_lay = QHBoxLayout(engine_bar)
        e_lay.setContentsMargins(12, 8, 12, 8)
        e_lay.setSpacing(6)
        lbl_eng = QLabel("Engines:")
        lbl_eng.setStyleSheet("font-weight: 700; color: #374151;")
        e_lay.addWidget(lbl_eng)
        for key, label in ENGINE_LABELS:
            cb = QCheckBox(label)
            cb.setChecked(True)
            cb.setMinimumWidth(112)
            cb.stateChanged.connect(self.re_run_engines)
            self.engine_checks[key] = cb
            e_lay.addWidget(cb)
        e_lay.addStretch(1)
        main_layout.addWidget(engine_bar)

        # 2. Side-by-Side Normal Paper Splitter
        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(8)

        left_card = QFrame()
        left_card.setObjectName("paneCard")
        l_lay = QVBoxLayout(left_card)
        l_lay.setContentsMargins(12, 12, 12, 12)
        lbl_left = QLabel("ORIGINAL PAPER (READ-ONLY — UNTOUCHED)")
        lbl_left.setObjectName("sectionTitle")
        self.txt_orig = QTextEdit()
        self.txt_orig.setReadOnly(True)
        self.txt_orig.setLineWrapMode(QTextEdit.WidgetWidth)
        l_lay.addWidget(lbl_left)
        l_lay.addWidget(self.txt_orig)

        right_card = QFrame()
        right_card.setObjectName("paneCard")
        r_lay = QVBoxLayout(right_card)
        r_lay.setContentsMargins(12, 12, 12, 12)
        lbl_right = QLabel("REVIEWED COPY (LIVE SIDE-BY-SIDE)")
        lbl_right.setObjectName("sectionTitle")
        self.txt_new = QTextEdit()
        self.txt_new.setReadOnly(True)
        self.txt_new.setLineWrapMode(QTextEdit.WidgetWidth)
        r_lay.addWidget(lbl_right)
        r_lay.addWidget(self.txt_new)

        splitter.addWidget(left_card)
        splitter.addWidget(right_card)
        main_layout.addWidget(splitter, 3)

        # 3. Bottom Review & Action Card
        inspector = QFrame()
        inspector.setObjectName("inspectorCard")
        bottom = QHBoxLayout(inspector)
        bottom.setContentsMargins(12, 12, 12, 12)
        bottom.setSpacing(14)

        list_col = QVBoxLayout()
        lbl_list = QLabel("DETECTED ISSUES (CLICK TO JUMP DIRECTLY)")
        lbl_list.setObjectName("sectionTitle")
        self.error_list = QListWidget()
        list_col.addWidget(lbl_list)
        list_col.addWidget(self.error_list)
        bottom.addLayout(list_col, 3)

        ctrl_col = QVBoxLayout()
        ctrl_col.setSpacing(8)
        lbl_ctrl = QLabel("REVIEW & VERIFICATION")
        lbl_ctrl.setObjectName("sectionTitle")

        self.lbl_action_status = QLabel("Ready — click 'Open Document' to begin.")
        self.lbl_action_status.setObjectName("actionBanner")
        self.lbl_action_status.setWordWrap(True)

        self.lbl_err_detail = QLabel("Click any detected issue to jump directly to the error spot in the paper.")
        self.lbl_err_detail.setObjectName("detailBox")
        self.lbl_err_detail.setWordWrap(True)

        confirm_row = QHBoxLayout()
        self.btn_confirm_prob = QPushButton("Confirm Probable Value")
        self.btn_confirm_prob.setObjectName("confirmBtn")
        self.btn_confirm_prob.setEnabled(False)
        self.btn_confirm_high = QPushButton("Confirm All High-Confidence")
        confirm_row.addWidget(self.btn_confirm_prob, 1)
        confirm_row.addWidget(self.btn_confirm_high, 1)

        manual_row = QHBoxLayout()
        self.edit_manual = QLineEdit()
        self.edit_manual.setPlaceholderText("Type manual correction...")
        self.btn_apply_manual = QPushButton("Apply Manual Value")
        self.btn_ignore = QPushButton("Keep Original")
        manual_row.addWidget(self.edit_manual, 2)
        manual_row.addWidget(self.btn_apply_manual)
        manual_row.addWidget(self.btn_ignore)

        ctrl_col.addWidget(lbl_ctrl)
        ctrl_col.addWidget(self.lbl_action_status)
        ctrl_col.addWidget(self.lbl_err_detail, 1)
        ctrl_col.addLayout(confirm_row)
        ctrl_col.addLayout(manual_row)
        bottom.addLayout(ctrl_col, 3)

        main_layout.addWidget(inspector, 2)

        # Signals
        self.btn_open.clicked.connect(self.open_file)
        self.btn_save.clicked.connect(self.save_copy)
        self.error_list.currentRowChanged.connect(self.on_select_error)
        self.error_list.itemClicked.connect(self.on_item_clicked)
        self.btn_confirm_prob.clicked.connect(self.on_confirm_probable)
        self.btn_confirm_high.clicked.connect(self.on_confirm_all_high)
        self.btn_apply_manual.clicked.connect(self.on_apply_manual)
        self.btn_ignore.clicked.connect(self.on_ignore)

    def _apply_paper_spacing(self, editor: QTextEdit) -> None:
        """Applies comfortable reading line-spacing (1.4x) and paragraph gap like a normal paper."""
        doc = editor.document()
        cursor = QTextCursor(doc)
        cursor.select(QTextCursor.Document)
        b_fmt = QTextBlockFormat()
        b_fmt.setLineHeight(140.0, 1)
        b_fmt.setTopMargin(4.0)
        b_fmt.setBottomMargin(10.0)
        cursor.mergeBlockFormat(b_fmt)

    def _active_engine_set(self) -> set[str]:
        return {k for k, cb in self.engine_checks.items() if cb.isChecked()}

    def re_run_engines(self):
        if not self.session:
            return
        self.session.errors = run_all_engines(self.session.blocks, self._active_engine_set())
        self.lbl_action_status.setText(f"Re-scanned with active engines — {len(self.session.errors)} issues.")
        self.refresh_views()

    def _require_selection(self):
        if not self.session:
            self.lbl_action_status.setText("Pehle 'Open Document' se file load karo.")
            return None
        err = self._current_error()
        if not err:
            self.lbl_action_status.setText("Koi issue select nahi hai.")
            return None
        return err

    def open_file(self):
        exts = " ".join(f"*{e}" for e in sorted(SUPPORTED_EXTS))
        path_str, _ = QFileDialog.getOpenFileName(
            self, "Select Document", "", f"Supported Files ({exts});;All Files (*.*)"
        )
        if not path_str:
            return
        path = Path(path_str)
        try:
            blocks = parse_file(path)
            sess = DocumentSession(path, blocks)
            sess.errors = run_all_engines(blocks, self._active_engine_set())
            self.session = sess
            self.btn_save.setEnabled(True)
            self.lbl_info.setText(f"Paper: {path.name}  •  Original file remains untouched")
            self.lbl_action_status.setText(f"Loaded '{path.name}' — {len(sess.errors)} issues found.")
            self.refresh_views()
        except Exception as exc:
            self.lbl_action_status.setText(f"Error loading file: {exc}")
            QMessageBox.critical(self, "Error", str(exc))

    def _compose_clean_paper(self, texts: list[str]) -> tuple[str, list[tuple[int, int]]]:
        """Composes clean natural paragraphs separated by blank lines without bracket prefixes."""
        parts: list[str] = []
        spans: list[tuple[int, int]] = []
        cursor = 0
        sep = "\n\n"
        for idx, body in enumerate(texts):
            start = cursor
            end = start + len(body)
            spans.append((start, end))
            parts.append(body)
            cursor = end + (len(sep) if idx < len(texts) - 1 else 0)
        return sep.join(parts), spans

    def _apply_highlights_and_jump(self, active_err=None):
        if not self.session:
            return
        orig_texts = [b.text for b in self.session.blocks]
        new_texts = self.session.rendered_blocks()

        orig_plain, orig_spans = self._compose_clean_paper(orig_texts)
        new_plain, new_spans = self._compose_clean_paper(new_texts)

        if self.txt_orig.toPlainText() != orig_plain:
            self.txt_orig.setPlainText(orig_plain)
            self._apply_paper_spacing(self.txt_orig)
        if self.txt_new.toPlainText() != new_plain:
            self.txt_new.setPlainText(new_plain)
            self._apply_paper_spacing(self.txt_new)

        orig_sels: list[QTextEdit.ExtraSelection] = []
        new_sels: list[QTextEdit.ExtraSelection] = []

        def make_sel(doc, pos: int, length: int, bg_hex: str, fg_hex: str, underline: bool = False) -> QTextEdit.ExtraSelection:
            sel = QTextEdit.ExtraSelection()
            c = QTextCursor(doc)
            c.setPosition(pos)
            c.setPosition(min(pos + length, len(doc.toPlainText())), QTextCursor.KeepAnchor)
            sel.cursor = c
            fmt = QTextCharFormat()
            fmt.setBackground(QColor(bg_hex))
            fmt.setForeground(QColor(fg_hex))
            fmt.setFontWeight(700)
            if underline:
                fmt.setFontUnderline(True)
            sel.format = fmt
            return sel

        orig_doc = self.txt_orig.document()
        new_doc = self.txt_new.document()
        jump_orig_pos: int | None = None
        jump_new_pos: int | None = None

        for err in self.session.errors:
            is_selected = active_err is not None and err.error_id == active_err.error_id
            b_idx = err.block_idx
            if 0 <= b_idx < len(orig_spans):
                b_start, b_end = orig_spans[b_idx]
                sub_orig = orig_plain[b_start:b_end]
                if err.original and err.original in sub_orig:
                    rel = sub_orig.index(err.original)
                    abs_pos = b_start + rel
                    if is_selected:
                        orig_sels.append(make_sel(orig_doc, abs_pos, len(err.original), "#FACC15", "#111827", True))
                        jump_orig_pos = abs_pos
                    else:
                        orig_sels.append(make_sel(orig_doc, abs_pos, len(err.original), "#FEE2E2", "#991B1B", False))

            if 0 <= b_idx < len(new_spans):
                nb_start, nb_end = new_spans[b_idx]
                sub_new = new_plain[nb_start:nb_end]
                target_new = err.final_text if err.decision in ("confirmed", "manual") and err.final_text is not None else err.original
                if target_new and target_new in sub_new:
                    n_rel = sub_new.index(target_new)
                    n_abs = nb_start + n_rel
                    if is_selected:
                        new_sels.append(make_sel(new_doc, n_abs, len(target_new), "#86EFAC", "#14532D", True))
                        jump_new_pos = n_abs
                    elif err.decision in ("confirmed", "manual"):
                        new_sels.append(make_sel(new_doc, n_abs, len(target_new), "#DCFCE7", "#166534", False))

        self.txt_orig.setExtraSelections(orig_sels)
        self.txt_new.setExtraSelections(new_sels)

        if jump_orig_pos is not None:
            c = self.txt_orig.textCursor()
            c.setPosition(jump_orig_pos)
            self.txt_orig.setTextCursor(c)
            self.txt_orig.ensureCursorVisible()
        elif active_err is not None and 0 <= active_err.block_idx < len(orig_spans):
            c = self.txt_orig.textCursor()
            c.setPosition(orig_spans[active_err.block_idx][0])
            self.txt_orig.setTextCursor(c)
            self.txt_orig.ensureCursorVisible()

        if jump_new_pos is not None:
            c = self.txt_new.textCursor()
            c.setPosition(jump_new_pos)
            self.txt_new.setTextCursor(c)
            self.txt_new.ensureCursorVisible()
        elif active_err is not None and 0 <= active_err.block_idx < len(new_spans):
            c = self.txt_new.textCursor()
            c.setPosition(new_spans[active_err.block_idx][0])
            self.txt_new.setTextCursor(c)
            self.txt_new.ensureCursorVisible()

    def refresh_views(self):
        if not self.session:
            return

        pending = sum(1 for e in self.session.errors if e.decision == "pending")
        resolved = len(self.session.errors) - pending
        self.badge_blocks.setText(f"Sections: {len(self.session.blocks)}")
        self.badge_pending.setText(f"Pending: {pending}")
        self.badge_resolved.setText(f"Resolved: {resolved}")

        status_icon = {
            "pending": "⏳",
            "confirmed": "✅",
            "manual": "✏️",
            "ignored": "⏭️",
        }

        cur_row = self.error_list.currentRow()
        self.error_list.blockSignals(True)
        self.error_list.clear()
        for err in self.session.errors:
            icon = status_icon.get(err.decision, "•")
            prob_tag = f"  →  Probable: '{err.probable}'" if err.probable else ""
            item = QListWidgetItem(
                f"{icon} [{err.decision.upper()}] {err.location}: '{err.original}'{prob_tag}"
            )
            self.error_list.addItem(item)
        self.error_list.blockSignals(False)

        if 0 <= cur_row < self.error_list.count():
            self.error_list.setCurrentRow(cur_row)
        elif self.error_list.count() > 0:
            self.error_list.setCurrentRow(0)
        self.on_select_error()

    def _current_error(self):
        row = self.error_list.currentRow()
        if not self.session or row < 0 or row >= len(self.session.errors):
            return None
        return self.session.errors[row]

    def on_item_clicked(self, _item: QListWidgetItem):
        self.on_select_error()

    def on_select_error(self):
        err = self._current_error()
        if not err:
            self.lbl_err_detail.setText("No issues detected or selected.")
            self.btn_confirm_prob.setEnabled(False)
            self._apply_highlights_and_jump(None)
            return
        prob_display = f"'{err.probable}'" if err.probable is not None else "Manual input required"
        self.lbl_err_detail.setText(
            f"<b>{err.error_id}</b> • {err.err_type} ({err.confidence}) at <b>{err.location}</b><br>"
            f"<b>Detected:</b> '{html.escape(err.original)}' &nbsp;|&nbsp; "
            f"<b>Probable Suggestion:</b> {html.escape(prob_display)}<br>"
            f"<b>Reason:</b> {html.escape(err.reason)}"
        )
        self.btn_confirm_prob.setEnabled(err.probable is not None)
        self.edit_manual.setText(err.final_text if err.final_text is not None else (err.probable or err.original))
        self._apply_highlights_and_jump(err)
        self.lbl_action_status.setText(f"Jumped to {err.error_id} ({err.location}): '{err.original}'")

    def on_confirm_probable(self):
        err = self._require_selection()
        if not err or not self.session:
            return
        self.session.confirm_probable(err.error_id)
        self.lbl_action_status.setText(f"Confirmed {err.error_id}: '{err.original}' → '{err.probable}'")
        self.refresh_views()

    def on_confirm_all_high(self):
        if not self.session:
            self.lbl_action_status.setText("Pehle 'Open Document' se file load karo.")
            return
        count = 0
        for err in self.session.errors:
            if err.decision == "pending" and err.confidence == "High" and err.probable is not None:
                self.session.confirm_probable(err.error_id)
                count += 1
        self.lbl_action_status.setText(f"Confirmed {count} high-confidence suggestions.")
        self.refresh_views()

    def on_apply_manual(self):
        err = self._require_selection()
        if not err or not self.session:
            return
        custom_val = self.edit_manual.text()
        self.session.apply_manual(err.error_id, custom_val)
        self.lbl_action_status.setText(f"Manual edit applied on {err.error_id}: '{err.original}' → '{custom_val}'")
        self.refresh_views()

    def on_ignore(self):
        err = self._require_selection()
        if not err or not self.session:
            return
        self.session.ignore_error(err.error_id)
        self.lbl_action_status.setText(f"Kept original on {err.error_id}: '{err.original}'")
        self.refresh_views()

    def save_copy(self):
        if not self.session:
            self.lbl_action_status.setText("Pehle koi file open karo.")
            return
        default_name = str(self.session.source_path.with_name(
            f"{self.session.source_path.stem}_reviewed{self.session.source_path.suffix}"
        ))
        out_str, _ = QFileDialog.getSaveFileName(self, "Save Reviewed Copy As", default_name)
        if not out_str:
            self.lbl_action_status.setText("Save cancelled.")
            return
        try:
            saved = save_new_copy(self.session, Path(out_str))
            self.lbl_action_status.setText(f"Saved new copy: {saved.name}")
            QMessageBox.information(
                self,
                "Saved Non-Destructive Copy",
                f"New copy saved at:\n{saved}\n\nAudit log also generated alongside the copy.",
            )
        except Exception as exc:
            self.lbl_action_status.setText(f"Save failed: {exc}")
            QMessageBox.critical(self, "Save Failed", str(exc))


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(APP_STYLESHEET)
    win = MainWindow()
    win.show()
    win.raise_()
    win.activateWindow()
    sys.exit(app.exec())


