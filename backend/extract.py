"""Bounded parsers and deterministic candidate extraction. No model or network access."""

import csv
import json
import re
import unicodedata
from datetime import date
from io import BytesIO, StringIO
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from pypdf import PdfReader

MAX_TEXT = 200_000
MAX_BYTES = 2 * 1024 * 1024


def _docx(data: bytes) -> str:
    # Only read the main document. Never follow links or unpack the archive.
    with ZipFile(BytesIO(data)) as archive:
        if len(archive.filelist) > 500:
            raise ValueError
        with archive.open("word/document.xml") as stream:
            raw = stream.read(4_000_001)
    if len(raw) > 4_000_000:
        raise ValueError
    xml = raw.decode("utf-8-sig")
    if "<!DOCTYPE" in xml or "\0" in xml:
        raise ValueError
    root = ElementTree.fromstring(xml)
    tag = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    if root.tag != tag + "document":
        raise ValueError
    return "\n".join(
        "".join(node.text or "" for node in paragraph.iter(tag + "t"))
        for paragraph in root.iter(tag + "p")
    )


def _pdf(data: bytes) -> str:
    if not data.startswith(b"%PDF-"):
        raise ValueError
    pdf = PdfReader(BytesIO(data), strict=True)
    if pdf.is_encrypted or len(pdf.pages) > 100:
        raise ValueError
    pages = []
    total = 0
    for page in pdf.pages:
        text = page.extract_text()
        total += len(text)
        if total > MAX_TEXT:
            raise ValueError
        pages.append(text)
    return "\n".join(pages)


def _decode(ext: str, data: bytes) -> str:
    if ext == ".docx":
        return _docx(data)
    if ext == ".pdf":
        return _pdf(data)
    text = data.decode("utf-8-sig")
    if len(text) > MAX_TEXT:
        raise ValueError
    if ext == ".json":
        obj = json.loads(text)
        rows = obj if isinstance(obj, list) else [obj]
        return "\n".join(
            json.dumps(row, ensure_ascii=False, allow_nan=False)
            if not isinstance(row, str)
            else row
            for row in rows
        )
    if ext == ".csv":
        return "\n".join(
            " | ".join(row) for row in csv.reader(StringIO(text), strict=True)
        )
    if ext in (".txt", ".md"):
        return text
    raise ValueError


def parse(name: str, data: bytes) -> str:
    if not 0 < len(data) <= MAX_BYTES or not 0 < len(name) <= 255:
        raise ValueError("Invalid file size or filename")
    if any(c in name for c in "\0\r\n\\/"):
        raise ValueError("Invalid filename")
    try:
        text = _decode(Path(name).suffix.lower(), data)
        text.encode("utf-8")
        if (
            not text.strip()
            or len(text) > MAX_TEXT
            or re.search(r"[\x00-\x08\x0e-\x1f]", text)
        ):
            raise ValueError
        return text.strip()
    except Exception:  # noqa: BLE001 - sanitize parser failures at the input boundary
        raise ValueError(
            "Unsupported, empty, malformed or oversized document"
        ) from None


def split(text: str) -> list[str]:
    if len(text) > MAX_TEXT:
        raise ValueError("Document too long")
    result = []
    for line in text.splitlines():
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", line.strip()):
            sentence = sentence.strip()
            if not sentence:
                continue
            if len(sentence) > 16_000 or len(result) == 250:
                raise ValueError("Split this document into smaller sections")
            result.append(sentence)
    if not result:
        raise ValueError("No text found")
    return result


ALIASES = {
    "postgres": "PostgreSQL",
    "postgresql": "PostgreSQL",
    "postgresql db": "PostgreSQL",
    "mysql": "MySQL",
    "sqlite": "SQLite",
    "fastapi": "FastAPI",
}
VERBS = {
    "USES": ["uses", "used", "is using", "was using", "use"],
    "DEPENDS_ON": ["depends on", "depended on"],
    "CREATED": ["created", "built"],
    "MODIFIED": ["modified", "updated"],
    "REPLACED": ["replaced"],
    "DECIDED": ["decided to use", "decided on", "decided", "chose", "selected"],
    "REJECTED": ["rejected"],
    "APPROVED": ["approved"],
    "WORKED_ON": ["worked on", "works on"],
    "IS": ["is", "was"],
}
LOOKUP = {verb: relation for relation, verbs in VERBS.items() for verb in verbs}
RELATION = re.compile(
    r"^(?P<subject>[\w .&+#-]{1,100}?) (?P<verb>(?ai:"
    + "|".join(map(re.escape, LOOKUP))
    + r")) (?P<object>.+)$",
)
DATE = re.compile(r"\b(?:on |in |since |as of )?(\d{4}-\d\d-\d\d)\b", re.IGNORECASE)
SENSITIVE = re.compile(
    r"\b(?:password|passphrase|secret|private key|api[-_ ]?key|token|confidential|ssn)\b|"
    r"\S{1,100}@[\w.-]+|sk-[a-z0-9_-]{16,}",
    re.IGNORECASE,
)


def _canonical(value: str) -> str:
    value = value.strip(" \t,.;:!?")
    return ALIASES.get(value.casefold(), value)


def analyze(content: str) -> dict:
    text = " ".join(unicodedata.normalize("NFC", content).split())
    valid_from = None
    stamp = DATE.search(text)
    if stamp:
        try:
            valid_from = date.fromisoformat(stamp[1]).isoformat()
        except ValueError:
            pass
    types = []
    if re.search(
        r"\b(decision|decided|chose|selected|rejected|approved|agreed)\b",
        text,
        re.IGNORECASE,
    ):
        types.append("decision")
    if re.search(
        r"\b(how to|steps?|procedure|first|then|run|execute)\b", text, re.IGNORECASE
    ):
        types.append("procedural")
    if valid_from or re.search(
        r"\b(created|deployed|failed|met|meeting|migrated|replaced)\b",
        text,
        re.IGNORECASE,
    ):
        types.append("episodic")
    statement = DATE.sub("", text).strip(" ,:-#*")
    statement = re.sub(r"^decision:\s*", "", statement, flags=re.IGNORECASE)
    match = RELATION.match(statement)
    subject = predicate = obj = ""
    if match:
        subject = _canonical(match["subject"])
        predicate = LOOKUP[match["verb"].lower()]
        obj = _canonical(
            re.split(
                r"\s+(?:because|instead of|due to|for|to avoid)\s+|[.!?]\s",
                match["object"],
                maxsplit=1,
                flags=re.IGNORECASE,
            )[0][:160]
        )
    if not types or predicate in {"USES", "IS", "DEPENDS_ON"}:
        types.append("semantic")
    entities = {}
    for value in [subject, obj, *re.findall(r"\b[A-Z][\w+#-]{1,60}\b", statement)]:
        resolved = _canonical(value)
        if resolved and resolved.casefold() not in {
            "in",
            "the",
            "on",
            "we",
            "how",
            "first",
            "then",
            "run",
            "as",
            "it",
        }:
            entities.setdefault(resolved.casefold(), resolved)
    # Prefer reusable workflows and decisions over incidental events.
    importance = max(
        {"semantic": 0.55, "procedural": 0.7, "decision": 0.9, "episodic": 0.45}[t]
        for t in types
    )
    return {
        "types": types,
        "subject": subject,
        "predicate": predicate,
        "object": obj,
        "entities": list(entities.values())[:32],
        "importance": importance,
        "sensitivity": "sensitive" if SENSITIVE.search(text) else "normal",
        "valid_from": valid_from,
    }
