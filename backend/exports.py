"""Additional reversible serializations of Cortex Memory Exchange v1."""

import base64
import csv
import io
import json
import unicodedata
from pathlib import Path
from typing import Literal
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from fastapi import APIRouter, HTTPException, Response, UploadFile

from exchange import Exchange, ImportReport, export_dataset, import_dataset
from foundation import Database, Owner

router = APIRouter()
MAX_BYTES = 16_000_000
MAX_EXPANDED = 48_000_000
MAX_MEMBERS = 10_000
FORMATS = {
    "jsonl": ("jsonl", "application/x-ndjson"),
    "csv": ("csv", "text/csv"),
    "markdown": ("md", "text/markdown"),
    "zip": ("zip", "application/zip"),
}


def records(bundle):
    yield (
        "metadata",
        {"schema_version": bundle.schema_version, "owner_id": bundle.owner_id},
    )
    for key in ("projects", "sources", "versions"):
        for row in getattr(bundle, key):
            yield key, row.model_dump(mode="json")


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def cell(value):
    # Prefix an apostrophe for formula-like fields, including compatibility forms.
    text = value.replace("\r", " ").replace("\n", " ")
    check = unicodedata.normalize("NFKC", text).replace("\ufeff", "").lstrip()
    if check.startswith(("=", "+", "-", "@")) or text.startswith("\t"):
        return "'" + text
    return text


def tabular(bundle):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, quoting=csv.QUOTE_ALL)
    writer.writerow(
        ["collection", "id", "version", "title", "content", "record_json_parts"]
    )
    for key, row in records(bundle):
        title = row.get("title", row.get("name", ""))
        payload = compact(row)
        # Bound each cell for spreadsheet readers. Prefix every part, even when
        # it starts inside untrusted text. The full JSON is authoritative.
        chunks = ["j:" + payload[i : i + 15000] for i in range(0, len(payload), 15000)]
        writer.writerow(
            [
                key,
                row.get("id", ""),
                row.get("version", ""),
                cell(title),
                cell(row.get("content", "")[:15000]),
                *chunks,
            ]
        )
    return stream.getvalue().encode()


def markdown(bundle):
    lines = ["# Cortex Memory Exchange", ""]
    for key, row in records(bundle):
        # Only trusted headings. User text stays inside indented code blocks.
        lines.extend([f"## {key} {row.get('id', '')}".rstrip(), ""])
        for field in ("title", "name", "description", "content"):
            if row.get(field):
                lines.extend("    | " + line for line in row[field].splitlines())
        lines.extend(["", "    record: " + compact([key, row]), ""])
    return "\n".join(lines).encode()


def archive(bundle):
    stream = io.BytesIO()
    with ZipFile(stream, "w", compression=ZIP_DEFLATED) as output:
        output.writestr("exchange.json", bundle.model_dump_json().encode())
        for source in bundle.sources:
            output.writestr(
                f"originals/{source.id}.bin", base64.b64decode(source.original_base64)
            )
        if (
            len(output.filelist) > MAX_MEMBERS
            or sum(i.file_size for i in output.filelist) > MAX_EXPANDED
        ):
            raise HTTPException(413, "Dataset exceeds synchronous restore limits")
    return stream.getvalue()


def render(bundle, format):
    if format == "zip":
        return archive(bundle)
    if format == "csv":
        return tabular(bundle)
    if format == "markdown":
        return markdown(bundle)
    return "".join(compact(pair) + "\n" for pair in records(bundle)).encode()


@router.post(
    "/export/{format}",
    response_class=Response,
    responses={
        200: {
            "content": {
                mime: {"schema": {"type": "string", "format": "binary"}}
                for _, mime in FORMATS.values()
            }
        }
    },
)
def download(
    format: Literal["zip", "csv", "markdown", "jsonl"], user: Owner, db: Database
):
    """Download a complete owner-only backup in a reversible Cortex format."""
    extension, mime = FORMATS[format]
    payload = render(export_dataset(user, db), format)
    if len(payload) > MAX_BYTES:
        raise HTTPException(413, "Dataset exceeds synchronous restore limits")
    return Response(
        payload,
        media_type=mime,
        headers={
            "Content-Disposition": f'attachment; filename="cortex.{extension}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


def unzip(data):
    # Never unpack onto disk. Only open expected UUID-named files and verify
    # them against the authoritative JSON originals before applying changes.
    with ZipFile(io.BytesIO(data)) as source:
        entries = source.infolist()
        if (
            len(entries) > MAX_MEMBERS
            or sum(i.file_size for i in entries) > MAX_EXPANDED
        ):
            raise ValueError
        if any(
            i.compress_type not in (ZIP_STORED, ZIP_DEFLATED)
            or i.flag_bits & 1
            or i.orig_filename != i.filename
            for i in entries
        ):
            raise ValueError
        bundle = Exchange.model_validate_json(source.read("exchange.json"))
        names = {"exchange.json"} | {f"originals/{s.id}.bin" for s in bundle.sources}
        if (
            len(names) != len(entries)
            or len(names) != 1 + len(bundle.sources)
            or set(source.namelist()) != names
        ):
            raise ValueError
        for s in bundle.sources:
            if source.read(f"originals/{s.id}.bin") != base64.b64decode(
                s.original_base64, validate=True
            ):
                raise ValueError
        return bundle


def parse_rows(text, format):
    if format == "csv":
        reader = csv.reader(io.StringIO(text, newline=""), strict=True)
        next(reader)
        for row in reader:
            yield row[0], json.loads("".join(s[2:] for s in row[5:]))
    elif format == "markdown":
        for line in text.split("\n"):
            if line.startswith("    record: "):
                yield json.loads(line.removeprefix("    record: "))
    else:
        for line in text.split("\n"):
            if line:
                yield json.loads(line)


def deserialize(data, format):
    if format == "zip":
        return unzip(data)
    rows = parse_rows(data.decode("utf-8-sig"), format)
    key, header = next(rows)
    if key != "metadata" or set(header) != {"schema_version", "owner_id"}:
        raise ValueError
    collections = {"projects": [], "sources": [], "versions": []}
    for key, row in rows:
        collections[key].append(row)
    bundle = Exchange(**header, **collections)
    # Reject edits to display columns that would be ignored on restore.
    if format in ("csv", "markdown") and render(bundle, format) != data:
        raise ValueError
    return bundle


@router.post("/restore")
def restore(
    file: UploadFile, user: Owner, db: Database, apply: bool = False
) -> ImportReport:
    """Preview or apply an unmodified Cortex ZIP, Markdown, CSV or JSONL file."""
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Maximum 16 MB")
    suffix = Path(file.filename or "").suffix.lower()
    try:
        format = next(key for key, (ext, _) in FORMATS.items() if suffix == "." + ext)
        bundle = deserialize(data, format)
    except Exception:  # noqa: BLE001 - sanitize archive and parser errors at the input boundary
        raise HTTPException(422, "Invalid or modified Cortex backup") from None
    return import_dataset(bundle, user, db, apply)
