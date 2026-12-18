#!/usr/bin/env python3
"""Read the public EA Archive on Google Drive with the owner's API key ([D18]).

    python scripts/drive.py check                         # does the key work? (lists the archive root)
    python scripts/drive.py list <folder id> [--depth N] [--out F]   # tree as TSV: path, id, bytes, mime
    python scripts/drive.py fetch <file id> [--dest D]    # download one file into inbox/<Drive path>/, print its path

The key comes from the environment variable GOOGLE_DRIVE_API_KEY (DRIVE_API_KEY also works). It is sent in the
X-Goog-Api-Key header, never in a URL, and never printed, logged or written to a file. An API key only reads files
shared as "anyone with the link": it cannot see private files or change anything in Drive.
Downloads land in inbox/, which git ignores: a run fetches the next file, translates it, and archive.py finish keeps
the original in `English, Original/` (books) or `English, Original/posts/` (shorter texts).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

API = "https://www.googleapis.com/drive/v3/files"
ARCHIVE_ROOT = "1CSKOlo2nE9JtD1u8fUssMyTqOoJEeYMQ"
KEY_ENV = ("GOOGLE_DRIVE_API_KEY", "DRIVE_API_KEY")
FOLDER = "application/vnd.google-apps.folder"
EXPORTS = {"application/vnd.google-apps.document": ("text/plain", ".txt")}   # Google Docs come down as text
CHUNK = 1 << 20


class DriveError(RuntimeError):
    pass


def api_key(environ=os.environ) -> str:
    for name in KEY_ENV:
        if environ.get(name, "").strip():
            return environ[name].strip()
    raise DriveError("no Drive API key: set GOOGLE_DRIVE_API_KEY in the environment")


def _open(url: str, key: str, opener=urllib.request.urlopen):
    req = urllib.request.Request(url, headers={"X-Goog-Api-Key": key, "User-Agent": "ea-books-translation"})
    for attempt in range(4):
        try:
            return opener(req, timeout=120)
        except urllib.error.HTTPError as e:
            # only the status and Google's reason, never the request (the key is in its headers)
            try:
                reason = json.loads(e.read().decode("utf-8", "replace"))["error"]["message"]
            except Exception:
                reason = e.reason
            if e.code in (429, 500, 502, 503) and attempt < 3:
                time.sleep(2 ** attempt)
                continue
            raise DriveError(f"Drive API {e.code}: {reason}") from None
        except urllib.error.URLError as e:
            if attempt < 3:
                time.sleep(2 ** attempt)
                continue
            raise DriveError(f"Drive API unreachable: {e.reason}") from None


def _get_json(url: str, key: str, opener=urllib.request.urlopen) -> dict:
    with _open(url, key, opener) as r:
        return json.loads(r.read().decode("utf-8"))


def meta(file_id: str, key: str, opener=urllib.request.urlopen) -> dict:
    q = urllib.parse.urlencode({"fields": "id,name,mimeType,size,parents", "supportsAllDrives": "true"})
    return _get_json(f"{API}/{urllib.parse.quote(file_id)}?{q}", key, opener)


def children(folder_id: str, key: str, opener=urllib.request.urlopen) -> list[dict]:
    out, token = [], None
    while True:
        params = {"q": f"'{folder_id}' in parents and trashed = false", "pageSize": "1000",
                  "fields": "nextPageToken,files(id,name,mimeType,size)", "orderBy": "folder,name",
                  "supportsAllDrives": "true", "includeItemsFromAllDrives": "true"}
        if token:
            params["pageToken"] = token
        page = _get_json(f"{API}?{urllib.parse.urlencode(params)}", key, opener)
        out += page.get("files", [])
        token = page.get("nextPageToken")
        if not token:
            return out


def walk(folder_id: str, key: str, depth: int = 99, prefix: str = "", opener=urllib.request.urlopen):
    """Yield (path, item) for every file and folder below folder_id, folders first, depth-limited."""
    for item in children(folder_id, key, opener):
        path = f"{prefix}{item['name']}"
        yield path, item
        if item["mimeType"] == FOLDER and depth > 1:
            yield from walk(item["id"], key, depth - 1, path + "/", opener)


def drive_path(file_id: str, key: str, opener=urllib.request.urlopen, stop: str = ARCHIVE_ROOT) -> tuple[dict, str]:
    """Metadata of a file and its folder path below the archive root (or its top visible folder)."""
    m = meta(file_id, key, opener)
    parts, cur = [], m
    for _ in range(20):
        parents = cur.get("parents") or []
        if not parents or parents[0] == stop:
            break
        try:
            cur = meta(parents[0], key, opener)
        except DriveError:
            break
        parts.append(cur["name"])
    return m, "/".join(reversed(parts))


def safe_part(name: str) -> str:
    name = name.replace("/", "_").replace("\\", "_").strip()
    return "_" if name in ("", ".", "..") else name


def fetch(file_id: str, key: str, dest: Path | None = None, root: Path = config.ROOT,
          opener=urllib.request.urlopen) -> Path:
    """Download one file into inbox/<Drive path>/<name> (or dest/<name>); skip it when the same size is there."""
    m, folder = drive_path(file_id, key, opener)
    if m["mimeType"] == FOLDER:
        raise DriveError(f"{m['name']} is a folder; use list")
    name = safe_part(m["name"])
    url = f"{API}/{urllib.parse.quote(file_id)}?alt=media&supportsAllDrives=true"
    if m["mimeType"] in EXPORTS:
        mime, ext = EXPORTS[m["mimeType"]]
        url = f"{API}/{urllib.parse.quote(file_id)}/export?{urllib.parse.urlencode({'mimeType': mime})}"
        name += ext
    elif m["mimeType"].startswith("application/vnd.google-apps."):
        raise DriveError(f"{m['name']}: Google {m['mimeType'].rsplit('.', 1)[-1]} files cannot be downloaded")
    base = Path(dest) if dest else root / config.INBOX_DIR / Path(*[safe_part(p) for p in folder.split("/") if p])
    out = base / name
    if out.is_file() and m.get("size") and out.stat().st_size == int(m["size"]):
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".part")
    try:
        with _open(url, key, opener) as r, open(tmp, "wb") as f:
            while chunk := r.read(CHUNK):
                f.write(chunk)
    except DriveError as e:
        # Google sometimes answers alt=media with a 403 "Sorry..." bot page for this host while metadata calls
        # still work; the archive is shared publicly, so the keyless public download link is the fallback.
        if "403" not in str(e) or m["mimeType"] in EXPORTS:
            raise
        _public_download(file_id, tmp, m.get("size"), opener)
    tmp.replace(out)
    return out


PUBLIC = "https://drive.usercontent.google.com/download"


def _public_download(file_id: str, tmp: Path, size: str | None, opener=urllib.request.urlopen) -> None:
    url = f"{PUBLIC}?{urllib.parse.urlencode({'id': file_id, 'export': 'download', 'confirm': 't'})}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (ea-books-translation)"})
    try:
        with opener(req, timeout=120) as r, open(tmp, "wb") as f:
            while chunk := r.read(CHUNK):
                f.write(chunk)
    except urllib.error.HTTPError as e:
        raise DriveError(f"Drive API 403 and public download {e.code}") from None
    if size and tmp.stat().st_size != int(size):
        tmp.unlink(missing_ok=True)
        raise DriveError(f"Drive API 403 and public download gave {tmp.name} of the wrong size (expected {size})")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    p = sub.add_parser("list")
    p.add_argument("folder", nargs="?", default=ARCHIVE_ROOT)
    p.add_argument("--depth", type=int, default=99)
    p.add_argument("--out")
    p = sub.add_parser("fetch")
    p.add_argument("file")
    p.add_argument("--dest")
    a = ap.parse_args(argv)
    try:
        key = api_key()
        if a.cmd == "check":
            names = [c["name"] for c in children(ARCHIVE_ROOT, key)]
            print(f"drive: key works; archive root has {len(names)} items: " + ", ".join(names))
        elif a.cmd == "list":
            rows = ["path\tid\tbytes\tmime"]
            for path, item in walk(a.folder, key, a.depth):
                size = "" if item["mimeType"] == FOLDER else item.get("size", "")
                rows.append(f"{path}{'/' if item['mimeType'] == FOLDER else ''}\t{item['id']}\t{size}\t{item['mimeType']}")
            text = "\n".join(rows) + "\n"
            if a.out:
                Path(a.out).parent.mkdir(parents=True, exist_ok=True)
                Path(a.out).write_text(text, encoding="utf-8")
                print(f"drive: {len(rows) - 1} items -> {a.out}")
            else:
                sys.stdout.write(text)
        else:
            print(fetch(a.file, key, Path(a.dest) if a.dest else None))
    except DriveError as e:
        print(f"drive: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
