from __future__ import annotations

import csv
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from docx import Document
from openpyxl import Workbook
from pptx import Presentation
from pptx.util import Inches, Pt

FORMAT_EXTENSIONS = {"txt": ".txt", "xlsx": ".xlsx", "docx": ".docx", "pptx": ".pptx"}


def detect_format(prompt: str) -> str:
    text = prompt.lower()
    if re.search(r"\b(excel|spreadsheet|xlsx)\b", text):
        return "xlsx"
    if re.search(r"\b(powerpoint|presentation|slides|pptx)\b", text):
        return "pptx"
    if re.search(r"\b(document|word|docx)\b", text):
        return "docx"
    return "txt"


def _write_xlsx(content: str, path: Path) -> None:
    try:
        parsed: Any = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ValueError("The model did not return valid JSON for the spreadsheet. Try the request again or ask for TXT.") from exc
    rows = parsed.get("rows") if isinstance(parsed, dict) else parsed
    if not isinstance(rows, list) or not rows:
        raise ValueError('Spreadsheet output must be JSON containing a non-empty "rows" array.')
    if not all(isinstance(row, dict) for row in rows):
        raise ValueError("Spreadsheet rows must be JSON objects.")
    headers = list(dict.fromkeys(key for row in rows for key in row))
    if not headers:
        raise ValueError("Spreadsheet rows must contain at least one column.")
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Analysis"
    sheet.append(headers)
    for row in rows:
        values = []
        for header in headers:
            value = row.get(header)
            if isinstance(value, str) and value.startswith(("=", "+", "-", "@")):
                value = "'" + value
            values.append(value)
        sheet.append(values)
    workbook.save(path)


def _write_docx(content: str, path: Path) -> None:
    document = Document()
    for line in content.splitlines():
        if line.startswith("# "):
            document.add_heading(line[2:].strip(), level=1)
        elif line.startswith("## "):
            document.add_heading(line[3:].strip(), level=2)
        elif line.startswith("### "):
            document.add_heading(line[4:].strip(), level=3)
        elif line.strip():
            document.add_paragraph(line)
    document.save(path)


def _write_pptx(content: str, path: Path) -> None:
    presentation = Presentation()
    presentation.slide_width = Inches(12)
    presentation.slide_height = Inches(6.75)
    chunks = [chunk.strip() for chunk in re.split(r"(?m)(?=^#{1,2}\s)", content) if chunk.strip()]
    if not chunks:
        chunks = [content]
    for index, chunk in enumerate(chunks):
        lines = chunk.splitlines()
        has_heading = bool(lines and re.match(r"^#{1,2}\s", lines[0]))
        title = (
            re.sub(r"^#{1,2}\s*", "", lines[0]).strip()
            if has_heading
            else f"Mail Analysis {index + 1}"
        )
        body = "\n".join(lines[1:] if has_heading else lines).strip()
        slide = presentation.slides.add_slide(presentation.slide_layouts[1])
        slide.shapes.title.text = title[:200] or f"Analysis {index + 1}"
        frame = slide.placeholders[1].text_frame
        frame.clear()
        frame.text = body[:2500] or title
        for paragraph in frame.paragraphs:
            paragraph.font.size = Pt(20)
    presentation.save(path)


def create_run_directory(output_root: Path) -> Path:
    root = output_root.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    run_dir = (root / timestamp).resolve()
    if run_dir.parent != root:
        raise ValueError("Unable to create the requested timestamped output folder.")
    suffix = 1
    while run_dir.exists():
        run_dir = (root / f"{timestamp}_{suffix:02d}").resolve()
        suffix += 1
    run_dir.mkdir()
    return run_dir


def save_csv_rows(rows: list[dict[str, Any]], path: Path) -> None:
    headers = list(dict.fromkeys(key for row in rows for key in row))
    if not headers:
        raise ValueError("Spreadsheet rows must contain at least one column.")
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=headers, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            values = {}
            for header in headers:
                value = row.get(header)
                if isinstance(value, str) and value.startswith(("=", "+", "-", "@")):
                    value = "'" + value
                values[header] = value
            writer.writerow(values)


def save_model_response(
    content: str,
    output_dir: Path,
    batch_number: int,
    rows: list[dict[str, Any]] | None = None,
) -> Path:
    if rows is None:
        path = output_dir / f"llm-response-batch-{batch_number:03d}.md"
        path.write_text(content, encoding="utf-8")
    else:
        path = output_dir / f"llm-response-batch-{batch_number:03d}.csv"
        save_csv_rows(rows, path)
    return path


def save_report(
    content: str,
    prompt: str,
    output_root: Path,
    file_format: str | None = None,
    run_dir: Path | None = None,
) -> Path:
    root = output_root.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    if run_dir is None:
        run_dir = create_run_directory(root)
    else:
        run_dir = run_dir.expanduser().resolve()
        if run_dir.parent != root or not run_dir.is_dir():
            raise ValueError("The report folder must be an existing child of the output folder.")
    selected_format = file_format or detect_format(prompt)
    if selected_format not in FORMAT_EXTENSIONS:
        raise ValueError(f"Unsupported output format: {selected_format}")
    path = run_dir / f"mail-analysis{FORMAT_EXTENSIONS[selected_format]}"
    if selected_format == "xlsx":
        _write_xlsx(content, path)
    elif selected_format == "docx":
        _write_docx(content, path)
    elif selected_format == "pptx":
        _write_pptx(content, path)
    else:
        path.write_text(content, encoding="utf-8")
    return path
