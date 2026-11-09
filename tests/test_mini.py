"""mini.py: same-name files in the queue are resumed, ticked as duplicates or prefixed, never skipped forever."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import mini  # noqa: E402


def _setup(tmp_path, monkeypatch, queue: str):
    monkeypatch.setattr(mini, "ROOT", tmp_path)
    monkeypatch.setattr(mini, "QUEUE", tmp_path / "QUEUE.md")
    (tmp_path / "QUEUE.md").write_text(queue, encoding="utf-8")
    (tmp_path / "Español" / "archive").mkdir(parents=True)


def test_orphan_is_detected_only_for_its_own_source(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, "")
    idx = tmp_path / "work" / "post" / "es"
    idx.mkdir(parents=True)
    (idx / "index.json").write_text(json.dumps({"source": "inbox/Post.txt"}), encoding="utf-8")
    assert mini._orphan("post", "Post.txt", set())
    assert not mini._orphan("post", "Post.txt", {"post"})          # already in flight
    assert not mini._orphan("post", "Other/Post.txt", set())       # another file with the same slug
    (tmp_path / "Español" / "archive" / "Post.txt").write_text("x", encoding="utf-8")
    assert not mini._orphan("post", "Post.txt", set())             # finished


def test_done_twin_needs_same_slug_and_size(tmp_path, monkeypatch):
    queue = ("- [x] es · a / Post.txt · " + "A" * 33 + " · 4 KB · txt · es done\n"
             "- [ ] es · b / Post.txt · " + "B" * 33 + " · 4 KB · txt\n")
    _setup(tmp_path, monkeypatch, queue)
    assert mini._done_twin("post", "4 KB") == "a / Post.txt"
    assert mini._done_twin("post", "5 KB") is None
    assert mini._done_twin("other", "4 KB") is None
