"""drive.py with a fake HTTP layer: listing, paths, download into inbox/, and the key never leaking."""
import io
import json
import urllib.error

import pytest

import drive

KEY = "AIzaFAKEFAKEFAKEFAKEFAKEFAKEFAKEFAKEFAK"
ITEMS = {
    "root": {"id": "root", "name": "EA Archive", "mimeType": drive.FOLDER},
    "mini": {"id": "mini", "name": "Main content mini", "mimeType": drive.FOLDER, "parents": [drive.ARCHIVE_ROOT]},
    "chai": {"id": "chai", "name": "chai", "mimeType": drive.FOLDER, "parents": ["mini"]},
    "f1": {"id": "f1", "name": "paper.txt", "mimeType": "text/plain", "size": "5", "parents": ["chai"]},
    "doc": {"id": "doc", "name": "Notes", "mimeType": "application/vnd.google-apps.document", "parents": ["mini"]},
}
KIDS = {drive.ARCHIVE_ROOT: ["mini"], "mini": ["chai", "doc"], "chai": ["f1"]}
BODY = {"f1": b"hello", "doc": b"doc text"}


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def fake(seen):
    def opener(req, timeout=None):
        seen.append(req)
        url = req.full_url
        assert KEY not in url
        path, _, query = url.partition("?")
        fid = path.rsplit("/", 1)[-1]
        if path.endswith("/export"):
            return Resp(BODY[path.rsplit("/", 2)[-2]])
        if "alt=media" in query:
            return Resp(BODY[fid])
        if fid == "files":
            parent = query.split("%27")[1]
            files = [ITEMS[k] for k in KIDS.get(parent, [])]
            return Resp(json.dumps({"files": files}).encode())
        if fid == "missing":
            raise urllib.error.HTTPError(url, 404, "nf", {}, io.BytesIO(b'{"error":{"message":"File not found"}}'))
        return Resp(json.dumps(ITEMS[fid]).encode())
    return opener


def test_key_comes_from_the_environment_only():
    assert drive.api_key({"GOOGLE_DRIVE_API_KEY": KEY}) == KEY
    assert drive.api_key({"DRIVE_API_KEY": KEY}) == KEY
    with pytest.raises(drive.DriveError) as e:
        drive.api_key({})
    assert "GOOGLE_DRIVE_API_KEY" in str(e.value)


def test_walk_lists_the_tree_with_paths():
    seen = []
    rows = [(p, i["id"]) for p, i in drive.walk(drive.ARCHIVE_ROOT, KEY, opener=fake(seen))]
    assert rows == [("Main content mini", "mini"), ("Main content mini/chai", "chai"),
                    ("Main content mini/chai/paper.txt", "f1"), ("Main content mini/Notes", "doc")]
    assert all(r.headers["X-goog-api-key"] == KEY for r in seen)


def test_fetch_lands_in_inbox_under_the_drive_path(tmp_path):
    out = drive.fetch("f1", KEY, root=tmp_path, opener=fake([]))
    assert out == tmp_path / "inbox" / "Main content mini" / "chai" / "paper.txt"
    assert out.read_bytes() == b"hello"
    assert not list(tmp_path.rglob("*.part"))


def test_google_docs_are_exported_as_text(tmp_path):
    out = drive.fetch("doc", KEY, root=tmp_path, opener=fake([]))
    assert out.name == "Notes.txt" and out.read_bytes() == b"doc text"


def test_errors_never_show_the_key(tmp_path):
    with pytest.raises(drive.DriveError) as e:
        drive.meta("missing", KEY, opener=fake([]))
    assert "404" in str(e.value) and "File not found" in str(e.value) and KEY not in str(e.value)


def test_fetch_falls_back_to_the_public_link_on_a_403_bot_page(tmp_path):
    seen = []
    base = fake(seen)

    def opener(req, timeout=None):
        if "alt=media" in req.full_url:
            seen.append(req)
            raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, io.BytesIO(b"<html>Sorry...</html>"))
        if req.full_url.startswith(drive.PUBLIC):
            seen.append(req)
            assert "id=f1" in req.full_url and KEY not in str(req.headers)
            return Resp(b"hello")
        return base(req, timeout)

    out = drive.fetch("f1", KEY, root=tmp_path, opener=opener)
    assert out.read_bytes() == b"hello"
    assert any(r.full_url.startswith(drive.PUBLIC) for r in seen)


def test_fetch_public_fallback_rejects_a_wrong_size(tmp_path):
    def opener(req, timeout=None):
        if "alt=media" in req.full_url:
            raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, io.BytesIO(b"x"))
        if req.full_url.startswith(drive.PUBLIC):
            return Resp(b"<html>virus scan warning</html>")
        return fake([])(req, timeout)

    with pytest.raises(drive.DriveError) as e:
        drive.fetch("f1", KEY, root=tmp_path, opener=opener)
    assert "public download" in str(e.value)
