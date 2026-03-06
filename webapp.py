from __future__ import annotations

import os
import uuid
from pathlib import Path

from flask import Flask, render_template, request, send_file
from werkzeug.utils import secure_filename

from src.bank_statement_to_excel import run

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
OUTPUT_DIR = BASE_DIR / "outputs"
DEFAULT_RULES = BASE_DIR / "config" / "category_rules.json"

ALLOWED_EXTENSIONS = {".pdf"}
APP_HOST = os.getenv("TIZIPDF_HOST", "127.0.0.1")
APP_PORT = int(os.getenv("TIZIPDF_PORT", "5050"))

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 40 * 1024 * 1024  # 40MB

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def is_allowed_pdf(filename: str) -> bool:
    return Path(filename).suffix.lower() in ALLOWED_EXTENSIONS


@app.get("/")
def home():
    return render_template("index.html")


@app.post("/convert")
def convert():
    uploaded = request.files.get("statement_pdf")
    if uploaded is None or uploaded.filename is None or uploaded.filename.strip() == "":
        return render_template("index.html", error="Please select a PDF statement file.")

    if not is_allowed_pdf(uploaded.filename):
        return render_template("index.html", error="Only PDF files are supported.")

    token = uuid.uuid4().hex[:10]
    safe_pdf_name = secure_filename(uploaded.filename)
    pdf_path = UPLOAD_DIR / f"{token}_{safe_pdf_name}"

    stem = Path(safe_pdf_name).stem
    out_path = OUTPUT_DIR / f"tizipdf_{stem}_{token}.xlsx"

    uploaded.save(pdf_path)

    try:
        rules = DEFAULT_RULES if DEFAULT_RULES.exists() else None
        run(pdf_path=pdf_path, output_path=out_path, rules_path=rules)
    except Exception as exc:
        return render_template(
            "index.html",
            error=f"Conversion failed: {exc}",
        )

    return send_file(
        out_path,
        as_attachment=True,
        download_name=out_path.name,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


if __name__ == "__main__":
    app.run(host=APP_HOST, port=APP_PORT, debug=False)
