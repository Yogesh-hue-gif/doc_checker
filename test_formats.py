from pathlib import Path
import json
import csv
import pymupdf as fitz
from docx import Document
from openpyxl import Workbook
from parsers import parse_file
from detectors import run_detection
from models import DocumentSession
from exporter import save_new_copy

samples_dir = Path("samples")
samples_dir.mkdir(exist_ok=True)

# 1. TXT
txt_p = samples_dir / "doc1.txt"
txt_p.write_text("Test the the reading 320,32,32  and 45C.\n", encoding="utf-8")

# 2. CSV
csv_p = samples_dir / "data1.csv"
with csv_p.open("w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["Param", "Value", "Note"])
    w.writerow(["Temp", "320", "check  note"])
    w.writerow(["Peer1", "32", "ok"])
    w.writerow(["Peer2", "32", "ok"])

# 3. JSON
json_p = samples_dir / "cfg1.json"
json_p.write_text(json.dumps({"title": "Lab  Log", "note": "TBD"}, indent=2), encoding="utf-8")

# 4. DOCX
docx_p = samples_dir / "report1.docx"
d = Document()
d.add_paragraph("Sample the the text with 10mm spacing.")
d.save(docx_p)

# 5. XLSX
xlsx_p = samples_dir / "sheet1.xlsx"
wb = Workbook()
ws = wb.active
ws.append(["Val", "Status"])
ws.append(["320", "32"])
ws.append(["32", "ok"])
wb.save(xlsx_p)

# 6. PDF
pdf_p = samples_dir / "brief1.pdf"
pdf = fitz.open()
page = pdf.new_page()
page.insert_text((72, 72), "PDF check the the value 320,32,32")
pdf.save(pdf_p)
pdf.close()

for p in [txt_p, csv_p, json_p, docx_p, xlsx_p, pdf_p]:
    before_bytes = p.read_bytes()
    blocks = parse_file(p)
    sess = DocumentSession(p, blocks)
    sess.errors = run_detection(blocks)
    for e in sess.errors:
        if e.probable:
            sess.confirm_probable(e.error_id)
    out_p = save_new_copy(sess, samples_dir / f"{p.stem}_out{p.suffix}")
    after_bytes = p.read_bytes()
    assert before_bytes == after_bytes, f"Original modified: {p}"
    print(f"[PASS] {p.name:12s} | blocks={len(blocks):2d} | errors={len(sess.errors):2d} | saved={out_p.name}")

