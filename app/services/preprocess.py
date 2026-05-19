from __future__ import annotations

import io
import logging
from pathlib import Path

import fitz  # PyMuPDF
from PIL import Image, ImageDraw, ImageOps

logger = logging.getLogger("auditflow.preprocess")

SUPPORTED_IMAGES = {".png", ".jpg", ".jpeg", ".tiff", ".bmp"}
SUPPORTED_SPREADSHEETS = {".xlsx", ".xls", ".csv"}


async def preprocess_file(task_id: str, file_path: str, mime_type: str | None) -> list[bytes]:
    """
    Preprocess a file into a list of page images (as PNG bytes).
    - PDF: one image per page
    - Image: single image (auto-orient)
    - Excel/CSV: convert to text rendered as image
    Returns list of image bytes.
    """
    abs_path = Path(file_path)
    if not abs_path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    suffix = abs_path.suffix.lower()

    if suffix == ".pdf":
        return _preprocess_pdf(abs_path)
    elif suffix in SUPPORTED_IMAGES:
        return [_preprocess_image(abs_path)]
    elif suffix in SUPPORTED_SPREADSHEETS:
        return [_preprocess_spreadsheet(abs_path)]
    else:
        if mime_type and mime_type.startswith("image/"):
            return [_preprocess_image(abs_path)]
        raise ValueError(f"Unsupported file type: {suffix}")


def _preprocess_pdf(path: Path) -> list[bytes]:
    pages = []
    doc = fitz.open(str(path))
    for page_num in range(len(doc)):
        page = doc[page_num]
        pix = page.get_pixmap(dpi=150)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        pages.append(buf.getvalue())
    doc.close()
    return pages


def _preprocess_image(path: Path) -> bytes:
    img = Image.open(path)
    img = ImageOps.exif_transpose(img)
    if img.mode in ("RGBA", "P", "LA"):
        img = img.convert("RGB")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _preprocess_spreadsheet(path: Path) -> bytes:
    import pandas as pd

    suffix = path.suffix.lower()
    if suffix == ".csv":
        df = pd.read_csv(path)
    else:
        df = pd.read_excel(path)

    text = df.to_string(index=False, max_rows=200)
    lines = text.split("\n")
    # Render as image for multimodal model
    img = Image.new("RGB", (1200, 40 + 20 * len(lines)), "white")
    draw = ImageDraw.Draw(img)
    draw.text((10, 10), text, fill="black")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
