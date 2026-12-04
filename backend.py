from fastapi.responses import FileResponse
import json, os
import io
import os
import html
import re
import sqlite3
import zipfile
from datetime import datetime
from pathlib import Path
from typing import List, Optional
from urllib.parse import quote_plus
from xml.sax.saxutils import escape

import requests
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "exam_specs.db"
FRONTEND_DIR = BASE_DIR / "frontend_web"

app = FastAPI(title="ExamSnap Full Suite API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[
        "X-Final-KB",
        "X-Target-Dimensions",
        "X-Output-Format",
        "X-Spec-Source",
    ],
)

if FRONTEND_DIR.exists():
    app.mount("/app", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")


class SpecCreate(BaseModel):
    exam_name: str
    doc_type: str = "Signature"
    width: int = 280
    height: int = 120
    min_kb: int = 20
    max_kb: int = 50
    output_format: str = "JPEG"


DEFAULT_SPECS = [
    # RRB (Latest 2025/2026 standards)
    ("RRB NTPC", "Signature", 280, 120, 30, 49, "JPEG"),
    ("RRB NTPC", "SC/ST Certificate", 1240, 1754, 100, 400, "PDF"),
    ("RRB Group D", "Signature", 280, 120, 30, 49, "JPEG"),
    ("RRB Group D", "SC/ST Certificate", 1240, 1754, 100, 400, "PDF"),
    ("RRB ALP", "Signature", 280, 120, 30, 49, "JPEG"),
    ("RRB ALP", "SC/ST Certificate", 1240, 1754, 100, 400, "PDF"),
    ("RRB Technician", "Signature", 280, 120, 30, 49, "JPEG"),
    ("RRB Technician", "SC/ST Certificate", 1240, 1754, 100, 400, "PDF"),
    ("RRB JE", "Signature", 280, 120, 30, 49, "JPEG"),
    ("RRB JE", "SC/ST Certificate", 1240, 1754, 100, 400, "PDF"),
    # SSC
    ("SSC CGL", "Photo", 350, 450, 20, 50, "JPEG"),
    ("SSC CGL", "Signature", 400, 200, 10, 20, "JPEG"),
    ("SSC CHSL", "Photo", 350, 450, 20, 50, "JPEG"),
    ("SSC CHSL", "Signature", 400, 200, 10, 20, "JPEG"),
    ("SSC MTS", "Photo", 350, 450, 20, 50, "JPEG"),
    ("SSC MTS", "Signature", 400, 200, 10, 20, "JPEG"),
    # UPSC & GATE & IBPS
    ("UPSC", "Photo", 350, 350, 20, 300, "JPEG"),
    ("UPSC", "Signature", 350, 350, 20, 300, "JPEG"),
    ("GATE", "Photo", 480, 640, 5, 200, "JPEG"),
    ("GATE", "Signature", 560, 160, 5, 150, "JPEG"),
    ("IBPS PO / Clerk", "Photo", 200, 230, 20, 50, "JPEG"),
    ("IBPS PO / Clerk", "Signature", 140, 60, 10, 20, "JPEG"),
    ("IBPS PO / Clerk", "Left Thumb", 240, 240, 20, 50, "JPEG"),
    ("IBPS PO / Clerk", "Handwritten Declaration", 800, 400, 50, 100, "JPEG"),
]


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS exam_specs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                exam_name TEXT NOT NULL,
                doc_type TEXT NOT NULL,
                width INTEGER NOT NULL,
                height INTEGER NOT NULL,
                min_kb INTEGER NOT NULL,
                max_kb INTEGER NOT NULL,
                output_format TEXT NOT NULL DEFAULT 'JPEG',
                source TEXT NOT NULL DEFAULT 'preset',
                updated_at TEXT NOT NULL,
                UNIQUE(exam_name, doc_type)
            )
            """
        )
        now = datetime.utcnow().isoformat()
        count = conn.execute("SELECT COUNT(*) FROM exam_specs").fetchone()[0]
        if count == 0:
            for item in DEFAULT_SPECS:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO exam_specs
                    (exam_name, doc_type, width, height, min_kb, max_kb, output_format, source, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 'default', ?)
                    """,
                    (*item, now),
                )
        conn.commit()


init_db()


def upsert_spec(
    exam_name: str,
    doc_type: str,
    width: int,
    height: int,
    min_kb: int,
    max_kb: int,
    output_format: str = "JPEG",
    source: str = "dynamic",
):
    now = datetime.utcnow().isoformat()
    clean_exam = exam_name.strip()
    clean_doc = doc_type.strip() or "Photo"
    fmt = (output_format or "JPEG").upper()
    if min_kb > max_kb:
        min_kb, max_kb = max_kb, min_kb
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO exam_specs
            (exam_name, doc_type, width, height, min_kb, max_kb, output_format, source, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(exam_name, doc_type) DO UPDATE SET
                width=excluded.width,
                height=excluded.height,
                min_kb=excluded.min_kb,
                max_kb=excluded.max_kb,
                output_format=excluded.output_format,
                source=excluded.source,
                updated_at=excluded.updated_at
            """,
            (clean_exam, clean_doc, width, height, min_kb, max_kb, fmt, source, now),
        )
        conn.commit()


def search_and_infer_spec(exam_name: str, doc_type: str) -> dict:
    doc_lower = doc_type.lower()
    is_rrb = "rrb" in exam_name.lower() or "railway" in exam_name.lower()
    is_sig = "sign" in doc_lower
    is_pdf_doc = "cert" in doc_lower or "pdf" in doc_lower or "doc" in doc_lower

    if is_rrb and is_sig:
        w, h, min_kb, max_kb, fmt = 280, 120, 30, 49, "JPEG"
    elif is_rrb and is_pdf_doc:
        w, h, min_kb, max_kb, fmt = 1240, 1754, 100, 400, "PDF"
    elif is_sig:
        w, h, min_kb, max_kb, fmt = 300, 140, 10, 50, "JPEG"
    elif is_pdf_doc:
        w, h, min_kb, max_kb, fmt = 1240, 1754, 100, 500, "PDF"
    else:
        w, h, min_kb, max_kb, fmt = 350, 450, 20, 100, "JPEG"

    query = quote_plus(f"{exam_name} {doc_type} photo signature size KB pixels specification")
    url = f"https://html.duckduckgo.com/html/?q={query}"
    headers = {"User-Agent": "Mozilla/5.0"}
    found_from_web = False

    try:
        resp = requests.get(url, headers=headers, timeout=5)
        if resp.status_code == 200:
            text = re.sub(r"<[^>]+>", " ", resp.text)
            text = re.sub(r"\s+", " ", text)

            kb_range = re.search(r"(\d{1,4})\s*(?:to|-|–)\s*(\d{1,4})\s*KB", text, re.IGNORECASE)
            if kb_range:
                k1, k2 = int(kb_range.group(1)), int(kb_range.group(2))
                if 1 <= k1 <= 2000 and 1 <= k2 <= 5000:
                    min_kb, max_kb = min(k1, k2), max(k1, k2)
                    found_from_web = True
            else:
                single_kb = re.search(r"(?:up\s*to|under|max|within)\s*(\d{1,4})\s*KB", text, re.IGNORECASE)
                if single_kb:
                    k_max = int(single_kb.group(1))
                    if 5 <= k_max <= 5000:
                        min_kb = max(5, k_max // 4)
                        max_kb = k_max
                        found_from_web = True

            px_match = re.search(r"(\d{2,4})\s*[x×*]\s*(\d{2,4})\s*(?:px|pixels)?", text, re.IGNORECASE)
            if px_match:
                pw, ph = int(px_match.group(1)), int(px_match.group(2))
                if 40 <= pw <= 3000 and 40 <= ph <= 3000:
                    w, h = pw, ph
                    found_from_web = True
    except Exception:
        pass

    src = "web-auto" if found_from_web else "smart-estimate"
    upsert_spec(exam_name, doc_type, w, h, min_kb, max_kb, fmt, source=src)
    return {
        "exam_name": exam_name,
        "doc_type": doc_type,
        "width": w,
        "height": h,
        "min_kb": min_kb,
        "max_kb": max_kb,
        "output_format": fmt,
        "source": src,
    }


def get_or_resolve_spec(exam_name: str, doc_type: str, force_refresh: bool = False) -> dict:
    if not force_refresh:
        with get_conn() as conn:
            row = conn.execute(
                """
                SELECT exam_name, doc_type, width, height, min_kb, max_kb, output_format, source
                FROM exam_specs
                WHERE LOWER(exam_name) = LOWER(?) AND LOWER(doc_type) = LOWER(?)
                """,
                (exam_name.strip(), doc_type.strip()),
            ).fetchone()
            if row:
                return dict(row)
    return search_and_infer_spec(exam_name.strip(), doc_type.strip())


def add_name_date_stamp(img: Image.Image, candidate_name: str, stamp_date: str) -> Image.Image:
    lines = [x.strip() for x in (candidate_name, stamp_date) if x and x.strip()]
    if not lines:
        return img

    w, h = img.size
    strip_h = max(36, int(h * 0.16))
    new_img = Image.new("RGB", (w, h + strip_h), (255, 255, 255))
    new_img.paste(img, (0, 0))

    draw = ImageDraw.Draw(new_img)
    draw.line([(0, h), (w, h)], fill=(180, 180, 180), width=1)

    font_size = max(12, int(strip_h / (len(lines) + 0.7)))
    try:
        font = ImageFont.truetype("arial.ttf", font_size)
    except Exception:
        font = ImageFont.load_default()

    total_text_h = len(lines) * (font_size + 2)
    y = h + max(2, (strip_h - total_text_h) // 2)

    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        text_w = bbox[2] - bbox[0]
        x = max(4, (w - text_w) // 2)
        draw.text((x, y), line, fill=(0, 0, 0), font=font)
        y += font_size + 2

    return new_img


def encode_to_target_kb(img: Image.Image, min_kb: int, max_kb: int, output_format: str) -> bytes:
    min_bytes = max(1024, min_kb * 1024)
    max_bytes = max(min_bytes + 512, max_kb * 1024)

    def render_jpeg(quality: int) -> bytes:
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality, optimize=True, progressive=False)
        return buf.getvalue()

    low, high = 15, 98
    best_data = render_jpeg(85)

    while low <= high:
        mid = (low + high) // 2
        data = render_jpeg(mid)
        size = len(data)
        if min_bytes <= size <= max_bytes:
            best_data = data
            break
        elif size > max_bytes:
            best_data = data
            high = mid - 1
        else:
            best_data = data
            low = mid + 1

    q = 14
    while len(best_data) > max_bytes and q >= 5:
        best_data = render_jpeg(q)
        q -= 2

    if output_format.upper() == "PDF":
        jpeg_img = Image.open(io.BytesIO(best_data)).convert("RGB")
        pdf_buf = io.BytesIO()
        jpeg_img.save(pdf_buf, format="PDF", resolution=150.0)
        pdf_bytes = pdf_buf.getvalue()
        if len(pdf_bytes) < min_bytes:
            pad_len = min_bytes - len(pdf_bytes) + 64
            pdf_bytes += b"\n%" + (b"0" * pad_len)
        return pdf_bytes

    if len(best_data) < min_bytes:
        pad_len = min_bytes - len(best_data) + 64
        best_data += b"\x00" * pad_len

    return best_data


def images_to_pdf_bytes(pil_images: List[Image.Image]) -> bytes:
    if not pil_images:
        raise ValueError("No images to convert to PDF")
    rgb_imgs = [im.convert("RGB") for im in pil_images]
    buf = io.BytesIO()
    rgb_imgs[0].save(
        buf,
        format="PDF",
        save_all=True,
        append_images=rgb_imgs[1:],
        resolution=150.0,
    )
    return buf.getvalue()


def scan_enhance_image(img: Image.Image, mode: str = "document") -> Image.Image:
    im = ImageOps.exif_transpose(img).convert("RGB")
    im = ImageEnhance.Contrast(im).enhance(1.35)
    im = ImageEnhance.Sharpness(im).enhance(1.4)
    if mode.lower() == "bw":
        im = im.convert("L").point(lambda x: 255 if x > 155 else 0).convert("RGB")
    return im


def pdf_to_page_images(pdf_bytes: bytes, dpi: int = 150) -> List[Image.Image]:
    pages: List[Image.Image] = []
    try:
        import pdfplumber

        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            for page in pdf.pages:
                pil_im = page.to_image(resolution=dpi).original.convert("RGB")
                pages.append(pil_im)
            if pages:
                return pages
    except Exception:
        pass

    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(pdf_bytes))
        for idx, p in enumerate(reader.pages, start=1):
            txt = p.extract_text() or f"Page {idx} (scanned/non-text PDF)"
            canvas = Image.new("RGB", (1240, 1754), (255, 255, 255))
            draw = ImageDraw.Draw(canvas)
            draw.text((60, 60), f"Page {idx}", fill=(0, 0, 0))
            y = 110
            for line in txt.splitlines():
                for chunk in [line[i : i + 95] for i in range(0, max(1, len(line)), 95)]:
                    draw.text((60, y), chunk, fill=(20, 20, 20))
                    y += 24
                    if y > 1680:
                        break
                if y > 1680:
                    break
            pages.append(canvas)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Unable to read PDF: {exc}")

    if not pages:
        raise HTTPException(status_code=400, detail="PDF has no pages")
    return pages


def extract_pdf_text_and_tables(pdf_bytes: bytes) -> dict:
    pages_data = []
    tables_data = []

    try:
        import pdfplumber

        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            for i, page in enumerate(pdf.pages, start=1):
                t = page.extract_text() or ""
                tbls = page.extract_tables() or []
                pages_data.append({"page": i, "text": t})
                for tbl in tbls:
                    tables_data.append({"page": i, "rows": tbl})
            return {
                "page_count": len(pages_data),
                "pages": pages_data,
                "tables": tables_data,
                "full_text": "\n\n".join(p["text"] for p in pages_data),
            }
    except Exception:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(pdf_bytes))
        for i, page in enumerate(reader.pages, start=1):
            t = page.extract_text() or ""
            pages_data.append({"page": i, "text": t})
        return {
            "page_count": len(pages_data),
            "pages": pages_data,
            "tables": [],
            "full_text": "\n\n".join(p["text"] for p in pages_data),
        }


def build_docx_bytes(text: str, title: str = "Converted Document") -> bytes:
    paragraphs = [line.strip() for line in text.splitlines() if line.strip()]
    if not paragraphs:
        paragraphs = ["(No extractable text found in document)"]

    body_xml = [
        '<w:p><w:r><w:rPr><w:b/></w:rPr><w:t xml:space="preserve">'
        + escape(title)
        + "</w:t></w:r></w:p>"
    ]
    for p in paragraphs:
        body_xml.append(
            '<w:p><w:r><w:t xml:space="preserve">' + escape(p) + "</w:t></w:r></w:p>"
        )

    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body>"
        + "".join(body_xml)
        + "<w:sectPr/></w:body></w:document>"
    )

    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )

    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        "</Relationships>"
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", document_xml)
    return buf.getvalue()


def build_xlsx_bytes(rows: List[List[str]]) -> bytes:
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Extracted Data"
    if not rows:
        ws.append(["No tabular rows detected"])
    else:
        for r in rows:
            ws.append([str(c or "") for c in r])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def read_any_document_content(filename: str, raw: bytes) -> dict:
    ext = Path(filename or "file").suffix.lower()
    size_kb = round(len(raw) / 1024, 1)

    if ext == ".pdf":
        try:
            info = extract_pdf_text_and_tables(raw)
            if not (info.get("full_text") or "").strip():
                info["full_text"] = (
                    "No selectable text was found in this PDF. It may be a scanned "
                    "image PDF, which needs OCR to extract text."
                )
                info["can_preview"] = False
            else:
                info["can_preview"] = True
            return {"filename": filename, "type": "PDF", "size_kb": size_kb, **info}
        except Exception:
            return {
                "filename": filename,
                "type": "PDF",
                "size_kb": size_kb,
                "can_preview": False,
                "full_text": "This PDF could not be read. Try a different or non-password-protected PDF file.",
            }

    if ext in {
        ".txt", ".md", ".csv", ".log", ".json", ".xml", ".html", ".htm",
        ".py", ".js", ".css", ".sql", ".tsv", ".ini", ".yaml", ".yml",
    }:
        txt = raw.decode("utf-8", errors="replace")
        return {
            "filename": filename,
            "type": ext.lstrip(".").upper(),
            "full_text": txt,
            "char_count": len(txt),
            "size_kb": size_kb,
            "can_preview": True,
        }

    if ext == ".docx":
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                if "word/document.xml" not in zf.namelist():
                    raise ValueError("document.xml is missing")
                xml_data = html.unescape(zf.read("word/document.xml").decode("utf-8", errors="replace"))
            clean = xml_data.replace("</w:p>", "\n")
            clean = re.sub(r"<[^>]+>", "", clean)
            clean = re.sub(r"[ \t]+", " ", clean)
            clean = re.sub(r"\n{3,}", "\n\n", clean).strip()
            return {
                "filename": filename,
                "type": "DOCX",
                "size_kb": size_kb,
                "can_preview": bool(clean),
                "full_text": clean or "No readable text was found in this Word document.",
            }
        except Exception:
            return {
                "filename": filename,
                "type": "DOCX",
                "size_kb": size_kb,
                "can_preview": False,
                "full_text": "This Word document could not be read. Please choose a valid .docx file.",
            }

    if ext == ".xlsx":
        try:
            import openpyxl

            wb = openpyxl.load_workbook(io.BytesIO(raw), data_only=True)
            sheets = {}
            all_lines = []
            for name in wb.sheetnames:
                ws = wb[name]
                s_rows = []
                all_lines.append(f"\n--- Sheet: {name} ---")
                for row in ws.iter_rows(values_only=True):
                    vals = [str(v) if v is not None else "" for v in row]
                    s_rows.append(vals)
                    all_lines.append(" | ".join(vals))
                sheets[name] = s_rows
            full_text = "\n".join(all_lines).strip()
            return {
                "filename": filename,
                "type": "XLSX",
                "sheets": sheets,
                "size_kb": size_kb,
                "can_preview": bool(full_text),
                "full_text": full_text or "This Excel workbook has no readable cell values.",
            }
        except Exception:
            return {
                "filename": filename,
                "type": "XLSX",
                "size_kb": size_kb,
                "can_preview": False,
                "full_text": "This Excel file could not be read. Please choose a valid .xlsx file.",
            }

    if ext == ".pptx":
        try:
            slide_text = []
            with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                slides = sorted(
                    name
                    for name in zf.namelist()
                    if name.startswith("ppt/slides/slide") and name.endswith(".xml")
                )
                for index, slide_name in enumerate(slides, start=1):
                    xml_data = zf.read(slide_name).decode("utf-8", errors="replace")
                    text = re.sub(r"<[^>]+>", " ", xml_data)
                    text = re.sub(r"\s+", " ", text).strip()
                    if text:
                        slide_text.append(f"--- Slide {index} ---\n{text}")
            full_text = "\n\n".join(slide_text)
            return {
                "filename": filename,
                "type": "PPTX",
                "size_kb": size_kb,
                "can_preview": bool(full_text),
                "full_text": full_text or "No readable text was found in this PowerPoint file.",
            }
        except Exception:
            return {
                "filename": filename,
                "type": "PPTX",
                "size_kb": size_kb,
                "can_preview": False,
                "full_text": "This PowerPoint file could not be read. Please choose a valid .pptx file.",
            }

    if ext in {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"}:
        try:
            im = Image.open(io.BytesIO(raw))
            return {
                "filename": filename,
                "type": "IMAGE",
                "format": im.format,
                "dimensions": f"{im.width}x{im.height}",
                "size_kb": size_kb,
                "can_preview": True,
                "full_text": f"Image preview is shown above ({im.width}x{im.height} px, {size_kb} KB).",
            }
        except Exception:
            return {
                "filename": filename,
                "type": "IMAGE",
                "size_kb": size_kb,
                "can_preview": False,
                "full_text": "This image file could not be opened.",
            }

    return {
        "filename": filename,
        "type": ext.lstrip(".").upper() or "BINARY FILE",
        "size_kb": size_kb,
        "can_preview": False,
        "full_text": (
            f"{filename} is a binary or unsupported file type. "
            "The app will not display unreadable symbols. Supported reader formats are "
            "PDF, DOCX, XLSX, PPTX, TXT, CSV, code files, and images."
        ),
    }


@app.get("/")
def root():
    if FRONTEND_DIR.exists():
        return RedirectResponse(url="/app/")
    return {"status": "ok", "app": "ExamSnap Full Suite API"}


@app.get("/specs")
def list_specs(exam: Optional[str] = None, doc_type: Optional[str] = None, auto_search: bool = True):
    if exam and doc_type:
        return [get_or_resolve_spec(exam, doc_type, force_refresh=False)]

    with get_conn() as conn:
        if exam:
            rows = conn.execute(
                "SELECT id, exam_name, doc_type, width, height, min_kb, max_kb, output_format, source FROM exam_specs WHERE LOWER(exam_name) LIKE LOWER(?) ORDER BY doc_type",
                (f"%{exam.strip()}%",),
            ).fetchall()
            if not rows and auto_search:
                return [search_and_infer_spec(exam.strip(), doc_type or "Signature")]
        else:
            rows = conn.execute(
                "SELECT id, exam_name, doc_type, width, height, min_kb, max_kb, output_format, source FROM exam_specs ORDER BY exam_name, doc_type"
            ).fetchall()
    return [dict(r) for r in rows]


@app.post("/specs/lookup")
def lookup_or_create_spec(
    exam_name: str = Form(...),
    doc_type: str = Form("Signature"),
    force_refresh: bool = Form(False),
):
    return get_or_resolve_spec(exam_name, doc_type, force_refresh=force_refresh)


@app.post("/specs")
def create_spec(spec: SpecCreate):
    if spec.min_kb > spec.max_kb:
        raise HTTPException(status_code=400, detail="min_kb cannot exceed max_kb")
    upsert_spec(
        spec.exam_name,
        spec.doc_type,
        spec.width,
        spec.height,
        spec.min_kb,
        spec.max_kb,
        spec.output_format,
        source="custom",
    )
    return {"status": "saved"}


@app.post("/process-image")
async def process_image(
    exam_name: str = Form(...),
    doc_type: str = Form(...),
    output_format: str = Form("JPEG"),
    custom_width: Optional[int] = Form(None),
    custom_height: Optional[int] = Form(None),
    custom_min_kb: Optional[int] = Form(None),
    custom_max_kb: Optional[int] = Form(None),
    candidate_name: str = Form(""),
    stamp_date: str = Form(""),
    force_refresh: bool = Form(False),
    file: UploadFile = File(...),
):
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty file uploaded")

    spec_source = "custom"
    if custom_width and custom_height and custom_min_kb is not None and custom_max_kb is not None:
        w, h = custom_width, custom_height
        min_kb, max_kb = custom_min_kb, custom_max_kb
        fmt = output_format.upper()
    else:
        spec = get_or_resolve_spec(exam_name, doc_type, force_refresh=force_refresh)
        w, h = spec["width"], spec["height"]
        min_kb, max_kb = spec["min_kb"], spec["max_kb"]
        fmt = output_format.upper() if output_format else spec["output_format"].upper()
        spec_source = spec.get("source", "db")

    try:
        img = Image.open(io.BytesIO(raw))
        img = ImageOps.exif_transpose(img).convert("RGB")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid image file: {exc}")

    resized = ImageOps.fit(img, (w, h), method=Image.Resampling.LANCZOS)

    if "photo" in doc_type.lower() and (candidate_name.strip() or stamp_date.strip()):
        resized = add_name_date_stamp(resized, candidate_name, stamp_date)

    final_bytes = encode_to_target_kb(resized, min_kb, max_kb, fmt)
    final_kb = max(1, round(len(final_bytes) / 1024))
    media_type = "application/pdf" if fmt == "PDF" else "image/jpeg"

    headers = {
        "X-Final-KB": str(final_kb),
        "X-Target-Dimensions": f"{resized.size[0]}x{resized.size[1]}",
        "X-Output-Format": fmt,
        "X-Spec-Source": spec_source,
    }
    return Response(content=final_bytes, media_type=media_type, headers=headers)


@app.post("/image-to-pdf")
async def image_to_pdf(file: UploadFile = File(...)):
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty image file")
    try:
        img = Image.open(io.BytesIO(raw))
        img = ImageOps.exif_transpose(img).convert("RGB")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid image: {exc}")
    pdf_bytes = images_to_pdf_bytes([img])
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="converted.pdf"'},
    )


@app.post("/make-pdf")
async def make_pdf(files: List[UploadFile] = File(...)):
    if not files:
        raise HTTPException(status_code=400, detail="Upload at least one image")
    imgs: List[Image.Image] = []
    for f in files:
        data = await f.read()
        if data:
            im = Image.open(io.BytesIO(data))
            imgs.append(ImageOps.exif_transpose(im).convert("RGB"))
    if not imgs:
        raise HTTPException(status_code=400, detail="No valid images found")
    pdf_bytes = images_to_pdf_bytes(imgs)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="examsnap_merged.pdf"'},
    )


@app.post("/scan-to-pdf")
async def scan_to_pdf(mode: str = Form("document"), files: List[UploadFile] = File(...)):
    if not files:
        raise HTTPException(status_code=400, detail="Upload document images to scan")
    scanned: List[Image.Image] = []
    for f in files:
        data = await f.read()
        if data:
            im = Image.open(io.BytesIO(data))
            scanned.append(scan_enhance_image(im, mode=mode))
    if not scanned:
        raise HTTPException(status_code=400, detail="No valid scanned images")
    pdf_bytes = images_to_pdf_bytes(scanned)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="scanned_document.pdf"'},
    )


@app.post("/pdf-to-image")
async def pdf_to_image(file: UploadFile = File(...), page: int = Form(1), dpi: int = Form(150)):
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty PDF file")
    pages = pdf_to_page_images(raw, dpi=dpi)
    idx = max(1, min(page, len(pages))) - 1
    out = io.BytesIO()
    pages[idx].save(out, format="JPEG", quality=90)
    return Response(
        content=out.getvalue(),
        media_type="image/jpeg",
        headers={"Content-Disposition": f'attachment; filename="page_{idx + 1}.jpg"'},
    )


@app.post("/pdf-to-doc")
async def pdf_to_doc(file: UploadFile = File(...)):
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty PDF file")
    parsed = extract_pdf_text_and_tables(raw)
    docx_bytes = build_docx_bytes(parsed["full_text"], title=file.filename or "PDF Export")
    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": 'attachment; filename="converted.docx"'},
    )


@app.post("/pdf-to-excel")
async def pdf_to_excel(file: UploadFile = File(...)):
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty PDF file")
    parsed = extract_pdf_text_and_tables(raw)
    rows: List[List[str]] = []
    for tbl in parsed["tables"]:
        for r in tbl["rows"]:
            rows.append([c or "" for c in r])
    if not rows:
        for line in parsed["full_text"].splitlines():
            if line.strip():
                parts = re.split(r"\s{2,}|\t", line.strip())
                rows.append(parts)
    xlsx_bytes = build_xlsx_bytes(rows)
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="converted.xlsx"'},
    )


@app.post("/read-pdf")
async def read_pdf(file: UploadFile = File(...)):
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty PDF file")
    parsed = extract_pdf_text_and_tables(raw)
    return JSONResponse(content={"filename": file.filename, **parsed})


@app.post("/read-document")
async def read_document(file: UploadFile = File(...)):
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty file")
    content = read_any_document_content(file.filename or "document", raw)
    return JSONResponse(content=content)



@app.get("/app-version")
def get_app_version():
    vp = os.path.join(os.path.dirname(__file__), "updates", "version.json")
    if os.path.exists(vp):
        with open(vp, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"versionCode": 1, "versionName": "1.0", "apkUrl": "/latest-apk"}

@app.get("/latest-apk")
def get_latest_apk():
    ap = os.path.join(os.path.dirname(__file__), "updates", "app-debug.apk")
    if not os.path.exists(ap):
        raise HTTPException(status_code=404, detail="APK not uploaded yet")
    return FileResponse(ap, media_type="application/vnd.android.package-archive", filename="ExamSnap-update.apk")

if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", 8000))
    uvicorn.run("backend:app", host="0.0.0.0", port=port, reload=True)
