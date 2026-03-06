import argparse
import json
import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Iterable

import pandas as pd
import pdfplumber
from dateutil import parser as date_parser

TARGET_COLUMNS = ["Date", "Description", "Category", "Dr", "Cr", "Balance"]
AMOUNT_PATTERN = re.compile(r"\(?-?\d[\d,]*\.\d{2}\)?-?")
MMDD_PATTERN = re.compile(r"\b(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])\b")
FULL_DATE_PATTERN = re.compile(
    r"\b(\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?|\d{1,2}\s+[A-Za-z]{3,9}(?:\s+\d{2,4})?)\b"
)


@dataclass
class CategoryRule:
    category: str
    keywords: list[str]


def clean_text(value: str | None) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", value.strip())


def parse_amount(value: str | None) -> Decimal | None:
    text = clean_text(value)
    if not text:
        return None

    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative = True
        text = text[1:-1]
    if text.endswith("-"):
        negative = True
        text = text[:-1]

    text = text.replace(",", "")
    text = text.replace(" ", "")
    text = re.sub(r"[^\d\.-]", "", text)
    if not text:
        return None

    try:
        amount = Decimal(text)
        if amount < 0:
            negative = True
            amount = abs(amount)
        return -amount if negative else amount
    except InvalidOperation:
        return None


def parse_date(value: str | None, fallback_year: int | None = None) -> pd.Timestamp | None:
    text = clean_text(value)
    if not text:
        return None

    if re.fullmatch(r"\d{4}", text):
        month = int(text[:2])
        day = int(text[2:])
        year = fallback_year or datetime.now().year
        try:
            return pd.Timestamp(year=year, month=month, day=day)
        except Exception:
            return None

    try:
        default = datetime(fallback_year, 1, 1) if fallback_year else datetime.now()
        return pd.Timestamp(
            date_parser.parse(text, dayfirst=False, fuzzy=True, default=default).date()
        )
    except Exception:
        return None


def normalize_header(header: str) -> str:
    cleaned = re.sub(r"[^a-z]", "", header.lower())
    if "date" in cleaned:
        return "Date"
    if (
        "desc" in cleaned
        or "narration" in cleaned
        or "particular" in cleaned
        or "detail" in cleaned
    ):
        return "Description"
    if "balance" in cleaned:
        return "Balance"
    if "debit" in cleaned or cleaned == "dr" or "withdraw" in cleaned:
        return "Dr"
    if "credit" in cleaned or cleaned == "cr" or "deposit" in cleaned:
        return "Cr"
    if "amount" in cleaned:
        return "Amount"
    return ""


def extract_rows_from_pdf_tables(pdf_path: Path) -> list[dict]:
    rows: list[dict] = []
    with pdfplumber.open(str(pdf_path)) as pdf:
        for page in pdf.pages:
            tables = page.extract_tables()
            for table in tables:
                if not table or len(table) < 2:
                    continue
                raw_headers = [clean_text(cell) for cell in table[0]]
                mapped_headers = [normalize_header(h) for h in raw_headers]
                if "Date" not in mapped_headers or "Description" not in mapped_headers:
                    continue

                for line in table[1:]:
                    if not line:
                        continue
                    data = {}
                    for i, cell in enumerate(line):
                        key = mapped_headers[i] if i < len(mapped_headers) else ""
                        if key:
                            data[key] = clean_text(cell)
                    if not any(data.values()):
                        continue
                    rows.append(data)
    return rows


def lines_from_ocr_result(result: list) -> list[str]:
    fragments: list[tuple[float, float, str]] = []
    for item in result or []:
        if not item or len(item) < 2:
            continue
        box = item[0]
        text = clean_text(item[1])
        if not box or not text:
            continue
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        fragments.append((sum(ys) / len(ys), sum(xs) / len(xs), text))

    fragments.sort(key=lambda t: (t[0], t[1]))
    if not fragments:
        return []

    groups: list[list[tuple[float, float, str]]] = []
    y_threshold = 6.0
    for frag in fragments:
        if not groups:
            groups.append([frag])
            continue
        previous_y = sum(x[0] for x in groups[-1]) / len(groups[-1])
        if abs(frag[0] - previous_y) <= y_threshold:
            groups[-1].append(frag)
        else:
            groups.append([frag])

    lines = []
    for group in groups:
        group.sort(key=lambda t: t[1])
        lines.append(clean_text(" ".join(part[2] for part in group)))
    return lines


def is_header_or_noise(line: str) -> bool:
    low = line.lower().replace(" ", "")
    noise_tokens = [
        "standardbank",
        "statementno",
        "statementfrequency",
        "statementfrom",
        "bankstatement/taxinvoice",
        "accountnumber",
        "month-endbalance",
        "vatsummary",
        "accountsummary",
        "detailsofagreement",
        "balanceatdateofstatement",
        "pleaseverify",
        "theombudsman",
        "vatreg",
        "businessbanking",
        "bizdirect",
    ]
    return any(token in low for token in noise_tokens)


def infer_statement_year(page_lines: list[str]) -> int | None:
    for line in page_lines:
        merged = line.replace(" ", "")
        m = re.search(r"statementfrom.*?(20\d{2}).*?to.*?(20\d{2})", merged, flags=re.IGNORECASE)
        if m:
            return int(m.group(2))

    candidates = []
    for line in page_lines[:120]:
        for hit in re.findall(r"20\d{2}", line):
            year = int(hit)
            if 2010 <= year <= 2100:
                candidates.append(year)
    if not candidates:
        return None
    return max(candidates)


def apply_dr_cr_hint(amount_token: str, context: str) -> str:
    low = context.lower()
    if " dr" in low or low.endswith("dr"):
        if amount_token.startswith("-") or amount_token.endswith("-"):
            return amount_token
        return f"-{amount_token}"
    if " cr" in low or low.endswith("cr"):
        return amount_token.lstrip("-").rstrip("-")
    return amount_token


def find_date_token(line: str) -> tuple[str, tuple[int, int]] | None:
    mmdd_matches = list(MMDD_PATTERN.finditer(line))
    if mmdd_matches:
        m = mmdd_matches[-1]
        return m.group(0), (m.start(), m.end())

    full_matches = list(FULL_DATE_PATTERN.finditer(line))
    if full_matches:
        m = full_matches[-1]
        return m.group(1), (m.start(1), m.end(1))

    return None


def parse_ocr_transaction_line(line: str, page_year: int | None) -> dict | None:
    if is_header_or_noise(line):
        return None

    date_info = find_date_token(line)
    if not date_info:
        return None
    date_token, (date_start, _date_end) = date_info

    amounts = list(AMOUNT_PATTERN.finditer(line))
    if not amounts:
        return None

    if len(amounts) >= 2:
        balance_match = amounts[-1]
        amount_match = amounts[-2]
        balance_text = balance_match.group(0)
    else:
        amount_match = amounts[-1]
        balance_match = None
        balance_text = ""

    description_end = min(date_start, amount_match.start())
    description = clean_text(line[:description_end]).strip("-:# ")
    if not description:
        return None

    normalized_desc = description.lower().replace(" ", "")
    if "balancebroughtforward" in normalized_desc:
        return None
    header_signatures = [
        "gwilizaprojectsandinvestmentsptyltd",
        "pobox62325",
        "statementno",
        "businessbanker",
        "detailsservice",
        "bankstatement/taxinvoice",
        "accountnumber",
    ]
    if any(sig in normalized_desc for sig in header_signatures):
        return None
    context_end = balance_match.start() if balance_match else len(line)
    context = line[amount_match.end() : context_end]
    amount_text = apply_dr_cr_hint(amount_match.group(0), context)

    row = {
        "Date": date_token,
        "Description": description,
        "Amount": amount_text,
        "Balance": balance_text,
    }
    if page_year:
        row["_Year"] = str(page_year)
    return row


def should_attach_continuation(line: str, previous_description: str) -> bool:
    candidate = clean_text(line)
    if not candidate:
        return False
    if is_header_or_noise(candidate):
        return False
    if AMOUNT_PATTERN.search(candidate):
        return False
    if find_date_token(candidate):
        return False

    compact = candidate.replace(" ", "")
    if compact.isdigit():
        return False
    if len(candidate) > 35:
        return False
    if not re.search(r"[A-Za-z]", candidate):
        return False
    token_count = len(candidate.split())
    if token_count < 1 or token_count > 2:
        return False
    low = candidate.lower()
    blocked = ["page", "details", "service", "balance", "debits", "credits", "statement", "bank"]
    if any(b in low for b in blocked):
        return False

    previous_key = previous_description.upper().split()[0]
    continuable = {
        "REALTIMETRANSFERFROM",
        "IBPAYMENTFROM",
        "IBPAYMENTTO",
        "IMMEDIATEPAYMENT",
        "DEBITCARDPURCHASEFROM",
        "CHEQUECARDPURCHASE",
        "OTHERBANKATMCASHWITHD.AT",
        "AUTOBANKCASHWITHDRAWALAT",
        "CREDITTRANSFER",
    }
    return previous_key in continuable


def extract_rows_from_pdf_ocr(pdf_path: Path) -> list[dict]:
    try:
        import numpy as np
        import pypdfium2 as pdfium
        from rapidocr_onnxruntime import RapidOCR
    except ImportError as exc:
        raise RuntimeError(
            "Scanned PDF detected but OCR dependencies are missing. Install requirements.txt first."
        ) from exc

    reader = pdfium.PdfDocument(str(pdf_path))
    engine = RapidOCR()
    all_rows: list[dict] = []

    for index in range(len(reader)):
        page = reader[index]
        bitmap = page.render(scale=2.4)
        image = bitmap.to_pil()
        np_image = np.array(image)
        result, _ = engine(np_image)

        page_lines = [ln for ln in lines_from_ocr_result(result or []) if ln]
        page_year = infer_statement_year(page_lines)

        for line in page_lines:
            row = parse_ocr_transaction_line(line, page_year)
            if row:
                all_rows.append(row)
                continue

            if all_rows and should_attach_continuation(line, all_rows[-1]["Description"]):
                all_rows[-1]["Description"] = clean_text(f"{all_rows[-1]['Description']} {line}")

    return all_rows


def extract_rows_from_pdf(pdf_path: Path) -> list[dict]:
    rows = extract_rows_from_pdf_tables(pdf_path)
    if rows:
        return rows
    return extract_rows_from_pdf_ocr(pdf_path)


def clean_description(description: str) -> str:
    text = clean_text(description)
    if not text:
        return ""

    noise_markers = [
        "POBOX62325",
        "GWILIZAPROJECTSANDINVESTMENTSPTYLTD",
        "STATEMENTNO:",
        "STATEMENTFREQUENCY:",
        "BANKSTATEMENT/TAXINVOICE",
        "ACCOUNT NUMBER",
        "BUSINESSBANKER",
        "BUSINESSBANKING:",
        "CUSTOMERCARE:",
    ]

    upper_text = text.upper()
    cut_positions = [upper_text.find(marker) for marker in noise_markers if marker in upper_text]
    if cut_positions:
        text = text[: min(cut_positions)].strip()

    text = re.sub(r"\b(?:MALL\s*OF\s*AFRICA|MALLOFAFRICA)\s+FEE$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\bFEE$", "", text, flags=re.IGNORECASE)
    text = clean_text(text)

    if len(text) < 3:
        return ""
    return text


def amount_from_single_column(row: dict) -> tuple[Decimal | None, Decimal | None]:
    amount = parse_amount(row.get("Amount"))
    if amount is None:
        return None, None
    if amount < 0:
        return abs(amount), None
    return None, amount


def coerce_to_target_schema(raw_rows: Iterable[dict]) -> pd.DataFrame:
    normalized_rows = []
    for row in raw_rows:
        fallback_year = None
        if row.get("_Year"):
            try:
                fallback_year = int(str(row.get("_Year")))
            except Exception:
                fallback_year = None

        tx_date = parse_date(row.get("Date"), fallback_year=fallback_year)
        description = clean_description(str(row.get("Description", "")))
        if tx_date is None or not description:
            continue

        dr = parse_amount(row.get("Dr"))
        cr = parse_amount(row.get("Cr"))
        bal = parse_amount(row.get("Balance"))

        if dr is None and cr is None and "Amount" in row:
            dr, cr = amount_from_single_column(row)

        normalized_rows.append(
            {
                "Date": tx_date,
                "Description": description,
                "Category": "",
                "Dr": float(abs(dr)) if dr is not None else 0.0,
                "Cr": float(abs(cr)) if cr is not None else 0.0,
                "Balance": float(bal) if bal is not None else 0.0,
            }
        )

    df = pd.DataFrame(normalized_rows, columns=TARGET_COLUMNS)
    if not df.empty:
        df = df.sort_values(by="Date").reset_index(drop=True)
    return df


def load_category_rules(path: Path | None) -> list[CategoryRule]:
    if path is None or not path.exists():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    rules = []
    for item in payload.get("rules", []):
        category = item.get("category", "").strip()
        keywords = [k.strip().lower() for k in item.get("keywords", []) if k.strip()]
        if category and keywords:
            rules.append(CategoryRule(category=category, keywords=keywords))
    return rules


def assign_category(description: str, rules: list[CategoryRule]) -> str:
    text = description.lower()
    for rule in rules:
        if any(keyword in text for keyword in rule.keywords):
            return rule.category
    return "Uncategorized"


def build_summary_tables(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    category_summary = (
        df.groupby("Category", dropna=False)[["Dr", "Cr"]]
        .sum()
        .sort_values(by=["Dr", "Cr"], ascending=False)
        .reset_index()
    )
    category_summary["Net"] = category_summary["Cr"] - category_summary["Dr"]

    narration_summary = (
        df.groupby("Description", dropna=False)[["Dr", "Cr"]]
        .sum()
        .sort_values(by=["Dr", "Cr"], ascending=False)
        .reset_index()
    )
    narration_summary["Net"] = narration_summary["Cr"] - narration_summary["Dr"]
    return category_summary, narration_summary


def export_excel(
    df: pd.DataFrame,
    category_summary: pd.DataFrame,
    narration_summary: pd.DataFrame,
    output_path: Path,
) -> None:
    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Transactions")
        category_summary.to_excel(writer, index=False, sheet_name="Category Summary")
        narration_summary.to_excel(writer, index=False, sheet_name="Narration Summary")

        workbook = writer.book
        for sheet_name in ["Transactions", "Category Summary", "Narration Summary"]:
            ws = workbook[sheet_name]
            for col in ws.columns:
                max_len = 0
                col_letter = col[0].column_letter
                for cell in col:
                    val = "" if cell.value is None else str(cell.value)
                    if len(val) > max_len:
                        max_len = len(val)
                ws.column_dimensions[col_letter].width = min(max_len + 2, 60)


def run(pdf_path: Path, output_path: Path, rules_path: Path | None) -> None:
    raw_rows = extract_rows_from_pdf(pdf_path)
    if not raw_rows:
        raise ValueError(
            "No transaction rows detected after table + OCR extraction. Check PDF quality."
        )

    df = coerce_to_target_schema(raw_rows)
    if df.empty:
        raise ValueError("Could not parse transactions. Check statement format.")

    rules = load_category_rules(rules_path)
    df["Category"] = df["Description"].apply(lambda text: assign_category(text, rules))

    category_summary, narration_summary = build_summary_tables(df)
    export_excel(df, category_summary, narration_summary, output_path)


def cli() -> int:
    parser = argparse.ArgumentParser(
        description="Convert bank statement PDF (text or scanned) into accounting-friendly Excel."
    )
    parser.add_argument("--pdf", required=True, help="Input bank statement PDF path.")
    parser.add_argument("--out", required=True, help="Output Excel (.xlsx) file path.")
    parser.add_argument(
        "--rules",
        required=False,
        help="Optional JSON file with category keyword rules.",
    )
    args = parser.parse_args()

    pdf_path = Path(args.pdf).expanduser().resolve()
    out_path = Path(args.out).expanduser().resolve()
    rules_path = Path(args.rules).expanduser().resolve() if args.rules else None

    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    run(pdf_path, out_path, rules_path)
    print(f"Excel generated: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(cli())
