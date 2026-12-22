import csv
import io
from zipfile import ZipFile

import pytest

from test_lifecycle import client, signup  # noqa: F401


@pytest.mark.parametrize(
    "format,ext",
    [("zip", "zip"), ("jsonl", "jsonl"), ("csv", "csv"), ("markdown", "md")],
)
def test_download_restore(client, format, ext):  # noqa: F811
    content = '=1+1\nrecord: fake\n"<img>"\n' + "abc" * 5100
    row = client.post("memories", json={"title": "@sheet", "content": content}).json()
    client.patch(
        "memories/" + row["id"], json={"expected_version": 1, "title": "+test"}
    )
    response = client.post("export/" + format)
    assert response.status_code == 200
    assert f"cortex.{ext}" in response.headers["content-disposition"]
    if format == "csv":
        rows = list(csv.reader(io.StringIO(response.text)))
        assert rows[-1][3] == "'+test"
        assert rows[-1][4].startswith("'=1+1")
        assert len(rows[-1]) > 6
    if format == "zip":
        with ZipFile(io.BytesIO(response.content)) as archive:
            assert archive.read(f"originals/{row['source_id']}.bin").decode() == content
    signup(client)
    files = {"file": ("cortex." + ext, response.content)}
    assert client.post("restore", files=files).json() == {"created": 1, "duplicates": 0}
    assert client.get("memories").json() == []
    assert client.post("restore?apply=true", files=files).json()["created"] == 1
    (current,) = client.get("memories").json()
    assert current["version"] == 2 and current["content"] == content
    assert current["title"] == "+test" and current["source_type"] == "imported"
    assert client.post("restore", files=files).json()["duplicates"] == 1


def test_modified_archives(client):  # noqa: F811
    client.post("memories", json={"content": "one"})
    raw = client.post("export/zip").content
    with ZipFile(io.BytesIO(raw)) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    signup(client)
    for extra in [True, False]:
        buffer = io.BytesIO()
        with ZipFile(buffer, "w") as archive:
            for name, original in members.items():
                archive.writestr(
                    name, original if extra or name == "exchange.json" else b"edited"
                )
            if extra:
                archive.writestr("../other", b"unexpected")
        files = {"file": ("backup.zip", buffer.getvalue())}
        assert client.post("restore?apply=true", files=files).status_code == 422
        assert not client.get("memories").json()
