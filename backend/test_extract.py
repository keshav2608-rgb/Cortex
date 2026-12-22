import io
from zipfile import ZipFile

import pytest

from extract import analyze, parse, split


def test_relations():
    fact = analyze("In 2024-01-01, Atlas uses Postgres.")
    assert fact["valid_from"] == "2024-01-01"
    assert fact["entities"] == ["Atlas", "PostgreSQL"]
    assert fact["predicate"] == "USES"
    assert fact["object"] == analyze("Atlas uses PostgreSQL.")["object"]
    assert set(fact["types"]) == {"semantic", "episodic"}
    assert analyze("2025-02-29")["valid_from"] is None
    assert analyze("Atlas chose PostgreSQL because of cost.")["object"] == "PostgreSQL"
    assert analyze("API_KEY=hidden")["sensitivity"] == "sensitive"
    assert "procedural" in analyze("How to deploy")["types"]
    assert "decision" in analyze("We rejected Redis")["types"]


@pytest.mark.parametrize(
    "name,data",
    [
        ("x.md", b"\x00"),
        ("x.zip", b"abc"),
        ("z.json", b"{}x"),
        ("x.docx", b"invalid"),
        ("x.pdf", b"fake"),
        ("../x.txt", b"text"),
        ("a.txt", b"a" * 200001),
        ("a.csv", b'"x'),
        ("x.txt", b" " * 2100000),
    ],
    ids=lambda item: str(len(item)),
)
def test_reject(name, data):
    with pytest.raises(ValueError):
        parse(name, data)


def test_documents():
    with io.BytesIO() as f:
        with ZipFile(f, "w") as archive:
            archive.writestr(
                "word/document.xml",
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:p><w:r><w:t>Hello</w:t></w:r></w:p></w:document>',
            )
        assert parse("test.docx", f.getvalue()) == "Hello"
    assert parse("x.csv", b'one,"two,three"') == "one | two,three"
    assert split(parse("x.json", b'["A", "B"]')) == ["A", "B"]
    assert split(parse("x.txt", b"Atlas uses C. It worked.\nOK")) == [
        "Atlas uses C.",
        "It worked.",
        "OK",
    ]
    with pytest.raises(ValueError):
        split("a\n" * 251)
    with pytest.raises(ValueError):
        split("a" * 16001)
