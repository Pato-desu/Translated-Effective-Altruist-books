import json

import pytest

import batches
import config
import dispatch
import translate_gemini as tg
from test_dispatch import make_book

KEY = "AIzaSyFAKEKEYFORTESTSONLY0123456789abc"


class FakeHttp:
    """Scripted transport. `script` is a list of (status, headers, body) or an exception to raise; the last repeats."""

    def __init__(self, script=None, handler=None):
        self.script, self.handler, self.calls = list(script or []), handler, []

    def __call__(self, method, url, headers, body, timeout):
        self.calls.append((method, url, dict(headers), body))
        if self.handler:
            return self.handler(method, url, headers, body)
        item = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        if isinstance(item, Exception):
            raise item
        status, hdrs, data = item
        return status, hdrs, data if isinstance(data, bytes) else json.dumps(data).encode()


def client(http, **kw):
    sleeps = []
    msgs = []
    c = tg.Client(key=KEY, http=http, sleep=sleeps.append, log=msgs.append, **kw)
    c.sleeps, c.msgs = sleeps, msgs
    return c


def answer(units, usage=(100, 50)):
    return {"candidates": [{"content": {"parts": [{"text": json.dumps({"units": units})}]}, "finishReason": "STOP"}],
            "usageMetadata": {"promptTokenCount": usage[0], "candidatesTokenCount": usage[1]}}


def test_retries_429_and_5xx_then_succeeds_with_backoff_and_retry_after():
    http = FakeHttp([(429, {"Retry-After": "7"}, b"slow down"), (503, {}, b"busy"), OSError("reset"), (200, {}, {"ok": 1})])
    c = client(http)
    assert c.request("GET", "models") == {"ok": 1}
    assert len(http.calls) == 4
    assert c.sleeps == [7.0, 4.0, 8.0]
    assert c.usage["retries"] == 3


def test_gives_up_on_persistent_5xx_with_geminierror_and_on_429_with_route_unavailable():
    c = client(FakeHttp([(500, {}, b"boom")]), max_attempts=3)
    with pytest.raises(tg.GeminiError):
        c.request("GET", "models")
    assert len(c.sleeps) == 2
    c = client(FakeHttp([(429, {}, b"quota")]), max_attempts=3)
    with pytest.raises(dispatch.RouteUnavailable):
        c.request("GET", "models")


def test_auth_errors_do_not_retry():
    for status, body in ((401, b"no"), (403, b"no"), (400, b'{"error":{"message":"API key not valid. Please pass a valid API key."}}')):
        http = FakeHttp([(status, {}, body)])
        with pytest.raises(dispatch.RouteUnavailable):
            client(http).request("GET", "models")
        assert len(http.calls) == 1


def test_other_4xx_is_a_plain_error_without_retry():
    http = FakeHttp([(404, {}, b"no such model")])
    with pytest.raises(tg.GeminiError):
        client(http).request("POST", "models/x:generateContent", {"a": 1})
    assert len(http.calls) == 1


def test_key_only_in_header_never_in_url_body_or_messages(capsys):
    echo = f'{{"error": "bad request for key {KEY}"}}'.encode()
    http = FakeHttp([(500, {}, echo), (404, {}, echo)])
    c = client(http)
    with pytest.raises(tg.GeminiError) as ei:
        c.request("POST", "models/x:generateContent", {"contents": []})
    assert KEY not in str(ei.value)
    for method, url, headers, body in http.calls:
        assert KEY not in url and KEY not in (body or b"").decode()
        assert headers[tg.KEY_HEADER] == KEY
    assert not any(KEY in m for m in c.msgs)
    out = capsys.readouterr()
    assert KEY not in out.out + out.err


def test_missing_key_is_route_unavailable_without_calling():
    http = FakeHttp([(200, {}, {})])
    c = tg.Client(key="", http=http)
    with pytest.raises(dispatch.RouteUnavailable):
        c.request("GET", "models")
    assert http.calls == []


def test_main_with_empty_key_exits_3_and_names_only_the_variable(monkeypatch, capsys):
    monkeypatch.setenv(config.GEMINI_ENV, "")
    assert tg.main(["list-models"]) == 3
    assert config.GEMINI_ENV in capsys.readouterr().err


MODELS = [
    {"name": "models/gemini-2.5-flash-lite", "supportedGenerationMethods": ["generateContent"]},
    {"name": "models/gemini-3.1-flash-lite-preview", "supportedGenerationMethods": ["generateContent"]},
    {"name": "models/gemini-2.5-flash", "supportedGenerationMethods": ["generateContent", "countTokens"]},
    {"name": "models/gemini-2.5-flash-preview-tts", "supportedGenerationMethods": ["generateContent"]},
    {"name": "models/gemini-3-flash-preview", "supportedGenerationMethods": ["generateContent"]},
    {"name": "models/gemini-2.5-pro", "supportedGenerationMethods": ["generateContent"]},
    {"name": "models/embedding-001", "supportedGenerationMethods": ["embedContent"]},
]


def test_list_models_paginates_and_picks_newest_flash_lite():
    pages = {"models?pageSize=100": {"models": MODELS[:3], "nextPageToken": "T2"},
             "models?pageSize=100&pageToken=T2": {"models": MODELS[3:]}}

    def handler(method, url, headers, body):
        return 200, {}, json.dumps(pages[url.split("/v1beta/")[1]]).encode()

    c = client(FakeHttp(handler=handler))
    models = c.list_models()
    assert len(models) == len(MODELS)
    picked = tg.pick_models(models)
    assert picked == {"flash-lite": "gemini-3.1-flash-lite-preview", "flash": "gemini-3-flash-preview"}
    assert tg.pick_models([MODELS[0], MODELS[2]]) == {"flash-lite": "gemini-2.5-flash-lite", "flash": "gemini-2.5-flash"}


def test_stable_beats_preview_at_same_version():
    ms = [{"name": "models/gemini-2.5-flash-lite-preview-09-2025", "supportedGenerationMethods": ["generateContent"]},
          {"name": "models/gemini-2.5-flash-lite", "supportedGenerationMethods": ["generateContent"]}]
    assert tg.pick_models(ms)["flash-lite"] == "gemini-2.5-flash-lite"


def test_generate_parses_json_fences_and_counts_tokens():
    body = answer([{"id": "a", "text": "x"}])
    body["candidates"][0]["content"]["parts"][0]["text"] = "```json\n" + body["candidates"][0]["content"]["parts"][0]["text"] + "\n```"
    c = client(FakeHttp([(200, {}, body)]))
    out = tg.parse_answer(c.generate("gemini-x", "sys", "user"))
    assert out == {"units": [{"id": "a", "text": "x"}]}
    assert c.usage["prompt_tokens"] == 100 and c.usage["output_tokens"] == 50


def test_truncated_answer_is_a_geminierror():
    body = answer([])
    body["candidates"][0]["finishReason"] = "MAX_TOKENS"
    with pytest.raises(tg.GeminiError):
        client(FakeHttp([(200, {}, body)])).generate("m", "s", "u")


def fake_gemini(request_body_to_units):
    def handler(method, url, headers, body):
        req = json.loads(body)
        user = json.loads(req["contents"][0]["parts"][0]["text"])
        return 200, {}, json.dumps(answer(request_body_to_units(user["units"]))).encode()
    return handler


def _root_with_briefs(tmp_path):
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "TRANSLATE.md").write_text("brief")
    (tmp_path / "glossary.es.tsv").write_text("expected value\tvalor esperado\t\n")
    return tmp_path


def test_prompt_has_brief_and_only_matching_glossary_terms(tmp_path):
    root = _root_with_briefs(tmp_path)
    batch = {"units": [{"id": "a", "text": "the expected value is high"}]}
    system, user = tg.build_prompt(batch, "es", root)
    assert system.startswith("brief") and "expected value -> valor esperado" in system
    assert json.loads(user) == {"units": [{"id": "a", "text": "the expected value is high"}]}


def test_run_through_dispatcher_with_fake_http(tmp_path, monkeypatch):
    root = _root_with_briefs(tmp_path / "root")
    wdir = make_book(tmp_path)
    http = FakeHttp(handler=fake_gemini(lambda units: [{"id": u["id"], "text": u["text"].upper()} for u in units]))
    c = client(http)
    st = dispatch.State(wdir, "es", glossary=wdir / "none.tsv")
    tr = tg.make_translator(c, "es", root)
    tg.models_cache(root).parent.mkdir(parents=True, exist_ok=True)
    tg.save_cache({"flash-lite": "gemini-2.5-flash-lite", "flash": "gemini-2.5-flash"}, root)
    log = dispatch.run_batches(st, {"gemini": tr}, cap=100, routes=["gemini"])
    s = dispatch.State(wdir, "es", glossary=wdir / "none.tsv").status()
    assert s["done"] == s["total"] and log["failed"] == 0
    assert all("gemini-2.5-flash-lite:generateContent" in call[1] for call in http.calls)
    assert all(KEY not in call[1] for call in http.calls)


def test_bad_answers_climb_the_gemini_ladder(tmp_path):
    root = _root_with_briefs(tmp_path / "root")
    tg.save_cache({"flash-lite": "lite-model", "flash": "flash-model"}, root)
    wdir = make_book(tmp_path)
    seen = []

    def handler(method, url, headers, body):
        model = url.split("/models/")[1].split(":")[0]
        seen.append(model)
        req = json.loads(body)
        units = json.loads(req["contents"][0]["parts"][0]["text"])["units"]
        if model == "lite-model":
            return 200, {}, json.dumps(answer([{"id": u["id"], "text": ""} for u in units[:1]])).encode()
        return 200, {}, json.dumps(answer([{"id": u["id"], "text": u["text"].upper()} for u in units])).encode()

    st = dispatch.State(wdir, "es", glossary=wdir / "none.tsv")
    st.disable_route("subagent", "t")
    st.disable_route("self", "t")
    dispatch.run_batches(st, {"gemini": tg.make_translator(client(FakeHttp(handler=handler)), "es", root)}, cap=100, routes=["gemini"])
    first = seen[: seen.index("flash-model")]
    assert first == ["lite-model", "lite-model"]
    assert dispatch.State(wdir, "es", glossary=wdir / "none.tsv").status()["done"] == len(st.numbers)


def test_pilot_writes_to_its_own_folder_and_touches_no_state(tmp_path, monkeypatch, capsys):
    root = _root_with_briefs(tmp_path / "root")
    wdir = make_book(tmp_path)
    monkeypatch.setattr(config, "ROOT", root)
    monkeypatch.setattr(config, "work_dir", lambda slug, lang, root_=None: wdir)
    tg.save_cache({"flash-lite": "lite", "flash": "flash"}, root)
    monkeypatch.setattr(tg, "models_cache", lambda r=root: root / "work" / "gemini-models.json")
    http = FakeHttp(handler=fake_gemini(lambda units: [{"id": u["id"], "text": u["text"].upper()} for u in units]))
    rc = tg.main(["pilot", str(tmp_path / "book.md"), "es", "--batches", "1-2"], client=client(http))
    assert rc == 0
    assert (wdir / "pilot-gemini" / "batch-0001.out.json").is_file() and (wdir / "pilot-gemini" / "pilot-summary.json").is_file()
    assert not (wdir / "batch-0001.out.json").exists() and not (wdir / "dispatch.json").exists()
    assert KEY not in capsys.readouterr().out
