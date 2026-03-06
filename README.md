# tizipdf

tizipdf converts bank statement PDFs into an Excel workbook with accounting-friendly columns:

- Date
- Description
- Category
- Dr
- Cr
- Balance

It supports:

- Text-based statement PDFs (direct table extraction)
- Scanned/image PDFs (OCR fallback)

It also creates summary sheets:

- Category Summary (totals by category)
- Narration Summary (totals by description)

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Option 1: Run as Website (recommended)

```powershell
.\.venv\Scripts\python.exe webapp.py
```

Open in browser:

- http://localhost:8000

Upload PDF -> download converted Excel.

## Option 2: Run as CLI

```powershell
.\.venv\Scripts\python.exe src\bank_statement_to_excel.py --pdf "C:\path\statement.pdf" --out "C:\path\statement.xlsx" --rules "config\category_rules.json"
```

## Notes

- For best accuracy, use original downloadable eStatement PDFs.
- OCR on scanned statements is supported, but some narration text can still need manual cleanup.
- Edit `config/category_rules.json` to customize categories.

