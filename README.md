# tizipdf

tizipdf converts bank statement PDFs into accounting-ready Excel files.

## Features

- Input: text PDFs and scanned/image PDFs (OCR fallback)
- Output columns: `Date`, `Description`, `Category`, `Dr`, `Cr`, `Balance`
- Summary sheets:
  - `Category Summary`
  - `Narration Summary`
- Web upload/download workflow for team use

## Professional Local Environment

This repo is set up for a lightweight but professional Python workflow:

- Isolated virtual environment (`.venv`)
- Runtime dependencies in `requirements.txt`
- Dev dependencies in `requirements-dev.txt`
- Formatting/lint/test config in `pyproject.toml`
- Cross-editor consistency via `.editorconfig`
- One-click setup/run/check scripts

## One-Time Setup

Run:

```powershell
C:\Users\Admin\Desktop\Codex\install_tizipdf.bat
```

This creates `.venv` and installs runtime + dev dependencies.

## Run Website

Run:

```powershell
C:\Users\Admin\Desktop\Codex\launch_tizipdf.bat
```

Open:

- http://127.0.0.1:5050

Stop server:

```powershell
C:\Users\Admin\Desktop\Codex\stop_tizipdf.bat
```

## Quality Check (before commit)

Run:

```powershell
C:\Users\Admin\Desktop\Codex\check_tizipdf.bat
```

This runs:

- `ruff check .`
- `black --check .`
- `pytest -q`

## CLI Usage (optional)

```powershell
.\.venv\Scripts\python.exe src\bank_statement_to_excel.py --pdf "C:\path\statement.pdf" --out "C:\path\statement.xlsx" --rules "config\category_rules.json"
```

## Notes

- For best accuracy, use original downloadable bank statements where possible.
- OCR on scanned statements is supported; some narration cleanup may still be needed depending on scan quality.
- Category mapping can be tuned in `config/category_rules.json`.
