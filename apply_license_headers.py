#!/usr/bin/env python3
"""Apply project SPDX copyright/license notices to Mail Analysis Agent source files.

Run from the extracted update directory with:
    python apply_license_headers.py --root PATH_TO_REPOSITORY

This helper is intended for a one-time local repository update. Review its
output and inspect the diff before committing the changed source files.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

COPYRIGHT = "SPDX-FileCopyrightText: 2026 Mario Alberto Sanchez Rodriguez"
LICENSE = "SPDX-License-Identifier: LicenseRef-PolyForm-Free-Trial-1.0.0"
PY_HEADER = f"# {COPYRIGHT}\n# {LICENSE}\n"
HTML_HEADER = f"<!-- {COPYRIGHT} -->\n<!-- {LICENSE} -->\n"


def insert_python_header(path: Path, dry_run: bool) -> bool:
    text = path.read_text(encoding="utf-8")
    if "SPDX-License-Identifier:" in text[:600]:
        return False

    lines = text.splitlines(keepends=True)
    insert_at = 0
    # Keep a Unix shebang and/or PEP 263 coding declaration at the top.
    if lines and lines[0].startswith("#!"):
        insert_at = 1
    if insert_at < len(lines) and "coding" in lines[insert_at][:80]:
        insert_at += 1

    lines.insert(insert_at, PY_HEADER)
    if not dry_run:
        path.write_text("".join(lines), encoding="utf-8", newline="")
    return True


def insert_html_header(path: Path, dry_run: bool) -> bool:
    text = path.read_text(encoding="utf-8")
    if "SPDX-License-Identifier:" in text[:600]:
        return False

    lines = text.splitlines(keepends=True)
    if not lines:
        lines = ["<!doctype html>\n"]
    if lines[0].lstrip().lower().startswith("<!doctype html>"):
        lines.insert(1, HTML_HEADER)
    else:
        lines.insert(0, HTML_HEADER)

    if not dry_run:
        path.write_text("".join(lines), encoding="utf-8", newline="")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True, help="Repository root directory")
    parser.add_argument("--dry-run", action="store_true", help="List changes without writing files")
    args = parser.parse_args()

    root = args.root.resolve()
    if not (root / "pyproject.toml").is_file():
        parser.error(f"{root} does not contain pyproject.toml")

    candidates: list[Path] = []
    app_entry = root / "app.py"
    if app_entry.is_file():
        candidates.append(app_entry)

    package_dir = root / "mail_analysis"
    if package_dir.is_dir():
        candidates.extend(sorted(package_dir.rglob("*.py")))

    changed = 0
    for path in candidates:
        try:
            if insert_python_header(path, args.dry_run):
                changed += 1
                print(f"{'Would update' if args.dry_run else 'Updated'}: {path.relative_to(root)}")
        except (OSError, UnicodeError) as exc:
            print(f"Could not update {path}: {exc}", file=sys.stderr)
            return 1

    html_path = root / "index.html"
    if html_path.is_file():
        try:
            if insert_html_header(html_path, args.dry_run):
                changed += 1
                print(f"{'Would update' if args.dry_run else 'Updated'}: index.html")
        except (OSError, UnicodeError) as exc:
            print(f"Could not update {html_path}: {exc}", file=sys.stderr)
            return 1

    print(f"{changed} file(s) {'would be ' if args.dry_run else ''}updated.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
