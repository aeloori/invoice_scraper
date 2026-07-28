"""FastAPI backend for scanning uploaded invoices and extracting product details."""
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from extractor import ProductTable, extract_product_table, extract_text
from parser import ProductLine, parse_invoice

app = FastAPI(title="Bill Scrapper API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

ALLOWED_TYPES = {
    "application/pdf", "image/png", "image/jpeg", "image/jpg",
    "image/webp", "image/bmp", "image/tiff",
}

FALLBACK_HEADERS = ["Description", "Quantity", "Unit Price", "Total"]


class ProductTableOut(BaseModel):
    headers: list[str]
    rows: list[list[str]]


class InvoiceOut(BaseModel):
    vendor: str | None = None
    date: str | None = None
    table: ProductTableOut


def _number_cell(value: float | None) -> str:
    return "" if value is None else f"{value:g}"


def _products_to_table(products: list[ProductLine]) -> ProductTable:
    rows = [
        [product.description, _number_cell(product.quantity), _number_cell(product.unit_price), _number_cell(product.total)]
        for product in products
    ]
    return ProductTable(headers=FALLBACK_HEADERS, rows=rows)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/upload", response_model=InvoiceOut)
async def upload_invoice(file: UploadFile = File(...)):
    if file.content_type not in ALLOWED_TYPES and not file.filename.lower().endswith(
        (".pdf", ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff")
    ):
        raise HTTPException(status_code=400, detail=f"Unsupported file type: {file.content_type}")

    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    try:
        text = extract_text(file_bytes, file.content_type, file.filename)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Failed to read invoice: {exc}") from exc

    if not text.strip():
        raise HTTPException(status_code=422, detail="No text could be extracted from the invoice")

    invoice = parse_invoice(text)

    table = extract_product_table(file_bytes, file.content_type, file.filename)
    if table is None:
        table = _products_to_table(invoice.products)

    return InvoiceOut(
        vendor=invoice.vendor,
        date=invoice.date,
        table=ProductTableOut(headers=table.headers, rows=table.rows),
    )
