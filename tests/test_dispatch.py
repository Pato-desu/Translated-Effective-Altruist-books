import json

import pytest

import batches
import config
import dispatch


def make_book(tmp_path, paras=12, budget=300):
    words = "zorlin makta veltu brandi korse dalune pimbo ritzu sovak lenta".split()
    md = "\n\n".join(" ".join(words[(i + j) % len(words)] for j in range(12)) + f" {i}" for i in range(paras)) + "\n"
    src = tmp_path / "book.md"
    src.write_text(md, encoding="utf-8")
    wdir = tmp_path / "work" / "book" / "es"
    batches.split_source(src, "book", "es", wdir, "book.md", budget)
    return wdir


def good(batch, model):
    return {"units": [{"id": u["id"], "text": u["text"].upper()} for u in batch["units"]]}


def bad(batch, model):
    return {"units": [{"id": u["id"], "text": ""} for u in batch["units"]]}


def state(wdir):
    return dispatch.State(wdir, "es", glossary=wdir / "none.tsv")


class Kill(BaseException):
    pass


class Fake:
    """Fake translator that counts completed translations per batch and can be killed mid-way."""

    def __init__(self, kill_on_call=None, after_write=False):
        self.done, self.calls, self.kill_on_call = {}, 0, kill_on_call

    def __call__(self, batch, model):
        self.calls += 1
        if self.kill_on_call == self.calls:
            raise Kill()
        n = batch["batch"]
        self.done[n] = self.done.get(n, 0) + 1
        return good(batch, model)


def test_status_pending_then_done(tmp_path):
    wdir = make_book(tmp_path)
    st = state(wdir)
    s = st.status()
    assert s["total"] >= 4 and s["pending"] == s["total"] and s["done"] == 0
    dispatch.run_batches(st, {"subagent": Fake()}, cap=100)
    s = state(wdir).status()
    assert s["done"] == s["total"] and s["percent_done"] == 100.0


def test_kill_and_restart_translates_each_batch_exactly_once(tmp_path):
    wdir = make_book(tmp_path)
    total = len(state(wdir).numbers)
    fake = Fake(kill_on_call=3)
    with pytest.raises(Kill):
        dispatch.run_batches(state(wdir), {"subagent": fake}, cap=100)
    assert sum(fake.done.values()) == 2
    # restart with a fresh process state (same files)
    fake.kill_on_call = None
    dispatch.run_batches(state(wdir), {"subagent": fake}, cap=100)
    assert sorted(fake.done) == list(range(1, total + 1))
    assert all(v == 1 for v in fake.done.values())
    assert state(wdir).status()["done"] == total


def test_output_written_but_not_judged_is_not_translated_again(tmp_path):
    wdir = make_book(tmp_path)
    st = state(wdir)
    batch = json.loads((wdir / "batch-0001.json").read_text())
    dispatch.write_out(wdir / "batch-0001.out.json", good(batch, "haiku"))   # killed before judging
    fake = Fake()
    dispatch.run_batches(state(wdir), {"subagent": fake}, cap=100)
    assert 1 not in fake.done
    assert state(wdir).status()["done"] == len(st.numbers)


def test_cap_limits_attempts_and_next_run_continues(tmp_path):
    wdir = make_book(tmp_path, paras=30)
    fake = Fake()
    st = state(wdir)
    st.begin("run-1")
    dispatch.run_batches(st, {"subagent": fake}, cap=3)
    assert sum(fake.done.values()) == 3 and st.status(3)["done"] == 3
    assert st.next_batches(cap=3) == []
    st2 = state(wdir)
    st2.begin("run-2")
    dispatch.run_batches(st2, {"subagent": fake}, cap=3)
    assert sum(fake.done.values()) == 6
    assert all(v == 1 for v in fake.done.values())


def test_retry_then_escalate_to_sonnet(tmp_path):
    wdir = make_book(tmp_path)
    models = []

    def flaky(batch, model):
        models.append((batch["batch"], model))
        return bad(batch, model) if (batch["batch"] == 2 and model == "haiku") else good(batch, model)

    st = state(wdir)
    dispatch.run_batches(st, {"subagent": flaky}, cap=100)
    assert [m for n, m in models if n == 2] == ["haiku", "haiku", "sonnet"]
    assert [m for n, m in models if n == 1] == ["haiku"]
    assert state(wdir).status()["done"] == len(st.numbers)


def test_retries_come_before_new_batches(tmp_path):
    wdir = make_book(tmp_path)
    st = state(wdir)
    batch = json.loads((wdir / "batch-0002.json").read_text())
    dispatch.write_out(wdir / "batch-0002.out.json", bad(batch, "x"))
    todo = st.next_batches(cap=100, limit=2)
    assert todo[0]["n"] == 2 and todo[0]["retry"] and todo[0]["step"].endswith("haiku:2")
    assert todo[1]["n"] == 1


def test_route_fallback_when_subagents_unavailable(tmp_path):
    wdir = make_book(tmp_path)

    def no_subagent(batch, model):
        raise dispatch.RouteUnavailable("no Agent tool")

    selfs, gem = Fake(), Fake()
    st = state(wdir)
    log = dispatch.run_batches(st, {"subagent": no_subagent, "self": selfs, "gemini": gem}, cap=100)
    assert log["disabled"] == ["subagent"]
    assert "subagent" in state(wdir).data["disabled_routes"]
    n = len(st.numbers)
    # the self route has its lower cap (15); the rest goes to Gemini
    assert sum(selfs.done.values()) == min(n, config.MAX_BATCHES_SELF)
    assert sum(selfs.done.values()) + sum(gem.done.values()) == n
    assert state(wdir).status()["done"] == n


def test_self_cap_moves_work_to_gemini(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MAX_BATCHES_SELF", 15)
    wdir = make_book(tmp_path, paras=120, budget=200)
    st = state(wdir)
    st.disable_route("subagent", "test")
    selfs, gem = Fake(), Fake()
    dispatch.run_batches(st, {"self": selfs, "gemini": gem}, cap=40)
    assert sum(selfs.done.values()) == config.MAX_BATCHES_SELF
    assert sum(gem.done.values()) == 40 - config.MAX_BATCHES_SELF


def test_ladder_exhausted_is_stuck_and_not_offered(tmp_path):
    wdir = make_book(tmp_path)

    def always_bad(batch, model):
        return bad(batch, model) if batch["batch"] == 1 else good(batch, model)

    st = state(wdir)
    st.disable_route("self", "test")
    st.disable_route("gemini", "test")
    dispatch.run_batches(st, {"subagent": always_bad}, cap=100)
    s = state(wdir).status()
    assert s["stuck_batches"] == [1] and s["done"] == s["total"] - 1
    assert state(wdir).next_batches(cap=100) == []


def test_stale_claim_in_same_run_does_not_double_count(tmp_path):
    wdir = make_book(tmp_path)
    st = state(wdir)
    st.begin("r")
    first = st.next_batches(cap=2, claim=True, limit=1)
    assert first[0]["n"] == 1
    st2 = state(wdir)
    assert [t['n'] for t in st2.next_batches(cap=2, limit=2)] == [2]   # 1 is still in flight
    again = st2.next_batches(cap=2, claim=True, limit=2, reclaim=True)
    assert [t["n"] for t in again] == [1, 2]     # batch 1 redone, not counted twice
    assert state(wdir).next_batches(cap=2) == []


def test_cli_status_and_next_batches(tmp_path, capsys, monkeypatch):
    import epub
    wdir = make_book(tmp_path)
    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.setattr(config, "work_dir", lambda slug, lang, root=None: tmp_path / "work" / slug / lang)
    rc = epub.main(["next-batches", str(tmp_path / "book.md"), "es", "--limit", "2", "--json"])
    out = json.loads(capsys.readouterr().out)
    assert rc == 0 and [t["n"] for t in out] == [1, 2] and out[0]["route"] == "subagent" and out[0]["model"] == "haiku"
    assert epub.main(["status", str(tmp_path / "book.md"), "es"]) == 0
    assert "0/" in capsys.readouterr().out
