"""Extracts raw text and product tables from an uploaded invoice file (PDF or image)."""
import io
import os
import re
from dataclasses import dataclass

import cv2
import numpy as np
import pdfplumber
import pytesseract
from PIL import Image

_TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
if os.path.exists(_TESSERACT_CMD):
    pytesseract.pytesseract.tesseract_cmd = _TESSERACT_CMD

PDF_TYPES = {"application/pdf"}
IMAGE_TYPES = {"image/png", "image/jpeg", "image/jpg", "image/webp", "image/bmp", "image/tiff"}

# Headers containing any of these keywords mark a table as the product/line-item table
# (as opposed to a payments table, terms table, etc).
TABLE_HEADER_KEYWORDS = ("description", "item", "product", "particulars")

# A row whose first cell starts a summary/footer section (totals, signatures, terms)
# marks the end of the product rows, since these often share the table's grid lines.
FOOTER_ROW_KEYWORDS = (
    "total", "subtotal", "sub total", "amount in words", "authorized signatory",
    "balance due", "amount due", "terms and conditions", "terms & conditions",
    "declaration", "signature", "bank details", "notes", "invoice value", "round off",
)

TABLE_STRATEGIES = (
    {"vertical_strategy": "lines", "horizontal_strategy": "lines"},
    {"vertical_strategy": "lines_strict", "horizontal_strategy": "text"},
    {"vertical_strategy": "text", "horizontal_strategy": "text"},
)


@dataclass
class ProductTable:
    headers: list[str]
    rows: list[list[str]]


def extract_text(file_bytes: bytes, content_type: str, filename: str) -> str:
    is_pdf = content_type in PDF_TYPES or filename.lower().endswith(".pdf")

    if is_pdf:
        return _extract_from_pdf(file_bytes)
    return _extract_from_image(file_bytes)


def _extract_from_pdf(file_bytes: bytes) -> str:
    text_parts = []
    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text(layout=True) or ""
            text_parts.append(page_text)

    text = "\n".join(text_parts).strip()
    if text:
        return text

    # Scanned PDF with no extractable text layer: fall back to OCR on rendered pages.
    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        for page in pdf.pages:
            image = page.to_image(resolution=300).original
            text_parts.append(_ocr_image(image))
    return "\n".join(text_parts).strip()


def _extract_from_image(file_bytes: bytes) -> str:
    image = Image.open(io.BytesIO(file_bytes))
    return _ocr_image(image)


# PSM 6 ("assume a uniform block of text") reads dense invoice layouts far more
# reliably than the default PSM 3, which tends to bail out after the first block
# on pages with QR codes, thick borders, or gridded tables.
_OCR_CONFIG = "--psm 6"


def _ocr_image(image: Image.Image) -> str:
    if image.width < 1500:
        scale = 1500 / image.width
        image = image.resize((int(image.width * scale), int(image.height * scale)), Image.LANCZOS)
    image = image.convert("L")
    return pytesseract.image_to_string(image, config=_OCR_CONFIG)


def extract_product_table(file_bytes: bytes, content_type: str, filename: str) -> ProductTable | None:
    is_pdf = content_type in PDF_TYPES or filename.lower().endswith(".pdf")

    if is_pdf:
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            for settings in TABLE_STRATEGIES:
                for page in pdf.pages:
                    for table in page.find_tables(table_settings=settings):
                        cleaned = _clean_table(table.extract())
                        if cleaned and _looks_like_product_table(cleaned.headers):
                            return cleaned
        return None

    image = Image.open(io.BytesIO(file_bytes))
    grid = _extract_grid_table(image)
    cleaned = _clean_table(grid)
    if cleaned and _looks_like_product_table(cleaned.headers):
        return cleaned
    return None


# Reconstructs a bordered table from a rasterized invoice by locating the grid
# lines directly (OCR'ing the whole image as one blob reads cells out of order),
# then cropping and OCR'ing each detected cell individually.
def _extract_grid_table(image: Image.Image) -> list[list[str]] | None:
    if image.width < 1500:
        scale = 1500 / image.width
        image = image.resize((int(image.width * scale), int(image.height * scale)), Image.LANCZOS)

    gray = cv2.cvtColor(np.array(image.convert("RGB")), cv2.COLOR_RGB2GRAY)
    thresh = cv2.adaptiveThreshold(
        cv2.bitwise_not(gray), 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, 15, -2
    )

    horizontal = thresh.copy()
    h_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (max(horizontal.shape[1] // 30, 1), 1))
    horizontal = cv2.dilate(cv2.erode(horizontal, h_kernel), h_kernel)

    vertical = thresh.copy()
    v_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(vertical.shape[0] // 30, 1)))
    vertical = cv2.dilate(cv2.erode(vertical, v_kernel), v_kernel)

    grid_mask = cv2.bitwise_or(horizontal, vertical)
    contours, hierarchy = cv2.findContours(grid_mask, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
    if hierarchy is None:
        return None

    img_area = grid_mask.shape[0] * grid_mask.shape[1]
    boxes = []
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        area = w * h
        if area < img_area * 0.0005 or area > img_area * 0.5:
            continue
        if w < 20 or h < 15:
            continue
        boxes.append((x, y, w, h))

    if len(boxes) < 4:
        return None

    row_tolerance = max(int(np.median([h for _, _, _, h in boxes]) / 2), 8)
    boxes.sort(key=lambda b: b[1])
    rows: list[list[tuple[int, int, int, int]]] = []
    for box in boxes:
        _, y, _, h = box
        cy = y + h / 2
        for row in rows:
            row_cy = sum(b[1] + b[3] / 2 for b in row) / len(row)
            if abs(cy - row_cy) < row_tolerance:
                row.append(box)
                break
        else:
            rows.append([box])

    rows.sort(key=lambda row: sum(b[1] for b in row) / len(row))
    for row in rows:
        row.sort(key=lambda b: b[0])

    table: list[list[str]] = []
    for row in rows:
        cells = []
        for (x, y, w, h) in row:
            pad = 3
            crop = gray[max(y + pad, 0):y + h - pad, max(x + pad, 0):x + w - pad]
            if crop.size == 0:
                cells.append("")
                continue
            cells.append(pytesseract.image_to_string(crop, config="--psm 6").strip())
        table.append(cells)

    return table


def _clean_cell(cell: str | None) -> str:
    if not cell:
        return ""
    return re.sub(r"\s+", " ", cell).strip()


def _clean_table(data: list[list[str | None]] | None) -> ProductTable | None:
    if not data or len(data) < 2:
        return None

    headers = [_clean_cell(c) for c in data[0]]
    if not any(headers):
        return None

    rows = [[_clean_cell(c) for c in row] for row in data[1:]]
    rows = [row for row in rows if any(cell for cell in row)]

    product_rows = []
    for row in rows:
        if _is_footer_row(row):
            break
        product_rows.append(row)
    if not product_rows:
        return None

    return ProductTable(headers=headers, rows=product_rows)


def _is_footer_row(row: list[str]) -> bool:
    first_cell = row[0].strip().lower().rstrip(":")
    if not first_cell:
        return False
    return any(keyword in first_cell for keyword in FOOTER_ROW_KEYWORDS)


def _looks_like_product_table(headers: list[str]) -> bool:
    joined = " ".join(headers).lower()
    return any(keyword in joined for keyword in TABLE_HEADER_KEYWORDS)
