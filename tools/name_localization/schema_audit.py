#!/usr/bin/env python3
"""Read-only schema audit for Kyouka-Reference/sample/master.db."""
from __future__ import annotations

import argparse
import sqlite3
import urllib.request
from pathlib import Path
from typing import Any

DB_URL = (
    "https://raw.githubusercontent.com/ImaterialC/"
    "Kyouka-Reference/main/sample/master.db"
)
DB_PATH = Path("/tmp/priconne_master.db")
KEYWORDS = ("unit", "chara", "character", "rarity", "name", "id")


def download_database() -> None:
    request = urllib.request.Request(
        DB_URL,
        headers={"User-Agent": "PriconneRe-TL-name-localization-audit/1.0"},
    )
    with urllib.request.urlopen(request, timeout=180) as response:
        expected = response.headers.get("Content-Length")
        total = 0
        with DB_PATH.open("wb") as output:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                output.write(chunk)
                total += len(chunk)
    if expected and total != int(expected):
        raise RuntimeError(
            f"Incomplete database download: expected {expected}, received {total}"
        )
    if total < 1024:
        raise RuntimeError(f"Downloaded database is unexpectedly small: {total}")
    print(f"Downloaded SQLite database: {total:,} bytes")


def quote_identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def display_value(value: Any) -> str:
    if isinstance(value, bytes):
        return f"<BLOB {len(value):,} bytes>"
    rendered = repr(value)
    return rendered if len(rendered) <= 180 else rendered[:177] + "..."


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    download_database()
    db_uri = f"file:{DB_PATH.as_posix()}?mode=ro"
    connection = sqlite3.connect(db_uri, uri=True)
    connection.row_factory = sqlite3.Row

    tables = connection.execute(
        """
        SELECT name, sql
        FROM sqlite_master
        WHERE type = 'table'
          AND name NOT LIKE 'sqlite_%'
        ORDER BY name COLLATE NOCASE
        """
    ).fetchall()

    lines: list[str] = [
        "# Character Metadata Database — Schema Audit",
        "",
        f"- Source: {DB_URL}",
        f"- Downloaded size: {DB_PATH.stat().st_size:,} bytes",
        f"- SQLite user tables: **{len(tables)}**",
        "- Query mode: read-only; the source database is not modified.",
        "",
        "## Table Inventory",
        "",
        "| Table | Rows | Columns |",
        "|---|---:|---:|",
    ]
    table_info: list[tuple[str, int, list[sqlite3.Row]]] = []

    for table in tables:
        table_name = str(table["name"])
        escaped = quote_identifier(table_name)
        columns = connection.execute(
            f"PRAGMA table_info({escaped})"
        ).fetchall()
        count = int(
            connection.execute(f"SELECT COUNT(*) FROM {escaped}").fetchone()[0]
        )
        table_info.append((table_name, count, columns))
        lines.append(f"| {table_name} | {count:,} | {len(columns)} |")

    lines.extend(["", "## Full Column Schemas", ""])
    for table_name, count, columns in table_info:
        lines.extend(
            [
                f"### {table_name}",
                "",
                f"Rows: **{count:,}**",
                "",
                "| Ordinal | Column | Declared type | Not null | Primary key | Default |",
                "|---:|---|---|---|---|---|",
            ]
        )
        for column in columns:
            default = "" if column["dflt_value"] is None else str(column["dflt_value"])
            lines.append(
                f"| {column['cid']} | {column['name']} | "
                f"{column['type'] or ''} | {bool(column['notnull'])} | "
                f"{bool(column['pk'])} | {default} |"
            )
        lines.append("")

    lines.extend(
        [
            "## Candidate Metadata Table Samples",
            "",
            "Samples expose actual column/value relationships. They are not "
            "treated as verified unit mappings by themselves.",
            "",
        ]
    )

    for table_name, count, columns in table_info:
        names = [str(column["name"]) for column in columns]
        matching = [
            name
            for name in names
            if any(keyword in name.lower() for keyword in KEYWORDS)
        ]
        if not matching or count == 0:
            continue

        escaped = quote_identifier(table_name)
        rows = connection.execute(f"SELECT * FROM {escaped} LIMIT 5").fetchall()
        lines.extend(
            [
                f"### {table_name} — sample rows",
                "",
                "Candidate columns: " + ", ".join(matching),
                "",
            ]
        )
        for index, row in enumerate(rows, start=1):
            pairs = [
                f"{name} = {display_value(row[name])}"
                for name in names
            ]
            lines.append(f"{index}. " + "; ".join(pairs))
        lines.append("")

    lines.extend(
        [
            "## Interpretation Guardrails",
            "",
            "- No table or column names were assumed in advance.",
            "- No unit-to-character or rarity mapping is asserted here.",
            "- Asset processing must use the actual schema and validate joins "
            "against sample rows before generating assets.",
            "",
        ]
    )

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")
    connection.close()
    print(f"Wrote schema report: {output_path}")


if __name__ == "__main__":
    main()
