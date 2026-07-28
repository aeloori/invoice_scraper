# Bill Scrapper

Upload an invoice (PDF or image) and get back structured product line items:
description, quantity, unit price, and total, plus vendor/invoice metadata.

- **Backend**: Python + FastAPI. Extracts text from PDFs (`pdfplumber`, with
  OCR fallback for scanned PDFs) and images (`pytesseract`), then parses
  product rows with a heuristic line-item parser.
- **Frontend**: React (Vite). Upload form + results table.

## Prerequisites

- Python 3.11+
- Node 18+
- [Tesseract OCR](https://github.com/tesseract-ocr/tesseract) installed and
  on your `PATH` (required for image-based invoices and scanned PDFs).
  - Windows: install via the [UB-Mannheim build](https://github.com/UB-Mannheim/tesseract/wiki)
  - macOS: `brew install tesseract`
  - Linux: `apt install tesseract-ocr`

## Backend setup

```bash
cd backend
python -m venv venv
venv\Scripts\activate   # Windows
# source venv/bin/activate  # macOS/Linux
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

API runs at `http://localhost:8000`. Endpoints:
- `GET /health`
- `POST /upload` — multipart form with a `file` field (PDF/PNG/JPG/etc.)

## Frontend setup

```bash
cd frontend
npm install
npm run dev
```

App runs at `http://localhost:5173` and calls the backend at
`http://localhost:8000` (see `API_URL` in `src/App.jsx`).

## Notes on parsing accuracy

Invoice layouts vary widely. The parser uses heuristics (trailing numeric
columns on a text line = quantity/unit price/total) and works best on
invoices with a clear tabular line-item section. For invoices with unusual
formats, check the `raw_text` field returned by `/upload` to see what was
extracted from the source document.
