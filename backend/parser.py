"""Heuristic parsing of invoice text into structured product line items."""
import re
from dataclasses import dataclass, field

NUMBER = r"(?:Rs\.?|INR|[\$€£₹])?\s?\d{1,3}(?:[,\.]\d{3})*(?:\.\d{1,2})?"
NUMBER_RE = re.compile(NUMBER)

# A line item row: description followed by 2-4 trailing numeric columns
# (qty, unit price, total) in any of the common orderings.
ROW_RE = re.compile(
    rf"^(?P<description>.+?)\s+(?P<numbers>(?:{NUMBER}\s*){{2,4}})$"
)

SKIP_KEYWORDS = (
    "subtotal", "sub total", "total", "tax", "vat", "gst", "discount",
    "shipping", "amount due", "amount paid", "balance due", "grand total",
    "invoice no", "invoice #", "date", "due date", "bill to", "ship to",
    "description", "qty", "quantity", "unit price", "page ",
    "payments received", "authorized signature", "billed to",
)

MONTH_NAME_DATE_RE = (
    r"\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{2,4}"
)
DATE_RE = re.compile(
    rf"\b(\d{{1,2}}[/\-.]\d{{1,2}}[/\-.]\d{{2,4}}|\d{{4}}-\d{{2}}-\d{{2}}|{MONTH_NAME_DATE_RE})\b",
    re.IGNORECASE,
)
VENDOR_LINE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9&.,'\- ]{2,60}$")


@dataclass
class ProductLine:
    description: str
    quantity: float | None = None
    unit_price: float | None = None
    total: float | None = None


@dataclass
class InvoiceData:
    vendor: str | None = None
    date: str | None = None
    products: list[ProductLine] = field(default_factory=list)
    raw_text: str = ""


def _to_number(value: str) -> float:
    value = re.sub(r"(?i)rs\.?|inr|[\$€£₹]", "", value)
    cleaned = re.sub(r"[^\d.]", "", value.replace(",", ""))
    return float(cleaned) if cleaned else 0.0


def _is_skippable(line: str) -> bool:
    lowered = line.lower().strip()
    if not lowered:
        return True
    return any(keyword in lowered for keyword in SKIP_KEYWORDS)


def _parse_row(line: str) -> ProductLine | None:
    match = ROW_RE.match(line.strip())
    if not match:
        return None

    description = match.group("description").strip(" -|:")
    numbers = [n.strip() for n in NUMBER_RE.findall(match.group("numbers"))]
    if len(description) < 2 or not numbers:
        return None

    values = [_to_number(n) for n in numbers]

    if len(values) == 1:
        return ProductLine(description=description, total=values[0])
    if len(values) == 2:
        qty, total = values
        return ProductLine(description=description, quantity=qty, total=total)
    # 3+ numeric columns: assume qty, unit price, ..., total (last column).
    qty, unit_price, *_, total = values
    return ProductLine(description=description, quantity=qty, unit_price=unit_price, total=total)


def _extract_vendor(lines: list[str]) -> str | None:
    for line in lines[:5]:
        stripped = re.sub(r"\s+", " ", line.strip())
        if VENDOR_LINE_RE.match(stripped) and not _is_skippable(stripped):
            return stripped
    return None


def parse_invoice(text: str) -> InvoiceData:
    lines = [l for l in text.splitlines() if l.strip()]

    invoice = InvoiceData(raw_text=text)
    invoice.vendor = _extract_vendor(lines)

    if match := DATE_RE.search(text):
        invoice.date = match.group(1)

    for line in lines:
        if _is_skippable(line):
            continue
        product = _parse_row(line)
        if product:
            invoice.products.append(product)

    return invoice
