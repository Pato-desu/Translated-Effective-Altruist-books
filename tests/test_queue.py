"""QUEUE.md expansion from the Drive tree (M4.7) and the small-file titles (D19)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import mini  # noqa: E402
import queue as q  # noqa: E402  (scripts/queue.py shadows the stdlib module only here)


def rows(*items):
    return [{"path": p, "id": i * 30, "bytes": str(b), "mime": "text/plain"} for p, i, b in items]


def test_order_folder_rank_then_size_and_stubs_skipped():
    r = rows(("2024 additions (x)/a.txt", "a", 3000), ("gwwc/b.txt", "b", 9000), ("EA Handbook/c.txt", "c", 8000),
             ("EA Handbook/d.txt", "d", 4000), ("givewell/.DS_Store.txt", "e", 52), ("givewell/f.txt", "f", 10))
    out = q.lines_for(r, {})
    paths = [l.split(" · ")[1] for l in out]
    assert paths[:2] == ["EA Handbook / d.txt", "EA Handbook / c.txt"]
    assert paths[-1] == "2024 additions (x) / a.txt"
    assert all(l.startswith("- [-]") for l in out if "givewell" in l)


def test_existing_marks_are_kept():
    r = rows(("gwwc/b.txt", "b", 9000))
    done = f"- [x] es · gwwc / b.txt · {'b' * 30} · 9 KB · txt · es done"
    assert q.lines_for(r, q._existing_marks(done)) == [done]


def test_titles():
    assert mini.title_of("More to explore on _Radical Empathy_ - EA Forum.txt") == "More to explore on 'Radical Empathy'"
    assert mini.title_of("Announcing Epoch﹕ A research org - LessWrong.txt") == "Announcing Epoch: A research org"
