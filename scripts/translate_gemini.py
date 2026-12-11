#!/usr/bin/env python3
"""Gemini backup translator (SPEC F14, [D2]): translates batch files through the Gemini API.

The key is read from the environment variable GEMINI_API_KEY_TRANSLATIONS and sent only in the
`x-goog-api-key` header. It is never printed, logged, written to a file, or put in a URL or on a command line;
every message that leaves this module is scrubbed of it.

    python scripts/translate_gemini.py list-models [--pick]
    python scripts/translate_gemini.py run <book> <lang> [--limit N] [--cap N] [--batches 1-5]
    python scripts/translate_gemini.py pilot <book> <lang> --batches 1-5 [--model flash-lite] [--out DIR]

`run` works through the dispatcher (scripts/dispatch.py): it takes the batches `next-batches --routes gemini`
would give, writes `.out.json` atomically and records the attempts. `pilot` writes to a separate folder, runs QA
and touches no dispatcher state, so a Claude pilot and a Gemini pilot can be compared on the same batches."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import batches as batchmod  # noqa: E402
import config  # noqa: E402
import dispatch  # noqa: E402
import qa as qamod  # noqa: E402

API = "https://generativelanguage.googleapis.com/v1beta"
KEY_HEADER = "x-goog-api-key"
RETRY_STATUS = {429} | set(range(500, 600))


class GeminiError(Exception):
    """A request or answer that failed in a way worth one more try with another step (never the key)."""


# ---------------------------------------------------------------- transport
def urllib_http(method: str, url: str, headers: dict, body: bytes | None, timeout: float):
    """Default transport: (status, headers, body). Network errors raise OSError. Uses HTTPS_PROXY and SSL_CERT_FILE."""
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {}), e.read()
    except urllib.error.URLError as e:
        raise OSError(str(e.reason)) from None


class Client:
    def __init__(self, key: str | None = None, http=urllib_http, sleep=time.sleep, max_attempts: int = 5,
                 base_delay: float = 2.0, max_delay: float = 60.0, timeout: float = 180.0, log=None):
        self._key = key if key is not None else os.environ.get(config.GEMINI_ENV, "")
        self.http, self.sleep = http, sleep
        self.max_attempts, self.base_delay, self.max_delay, self.timeout = max_attempts, base_delay, max_delay, timeout
        self.log = log or (lambda m: print(m, file=sys.stderr))
        self.usage = {"calls": 0, "prompt_tokens": 0, "output_tokens": 0, "retries": 0}

    def scrub(self, s: str) -> str:
        if self._key:
            s = s.replace(self._key, "***")
        return re.sub(r"AIza[0-9A-Za-z_\-]{20,}", "***", s)

    @property
    def has_key(self) -> bool:
        return bool(self._key)

    def request(self, method: str, path: str, payload: dict | None = None) -> dict:
        if not self._key:
            raise dispatch.RouteUnavailable(f"{config.GEMINI_ENV} is empty")
        url = f"{API}/{path.lstrip('/')}"
        body = json.dumps(payload).encode() if payload is not None else None
        headers = {KEY_HEADER: self._key, "Content-Type": "application/json"}
        last = ""
        for attempt in range(1, self.max_attempts + 1):
            try:
                status, hdrs, data = self.http(method, url, headers, body, self.timeout)
            except OSError as e:
                status, hdrs, data = 0, {}, str(e).encode()
            if 200 <= status < 300:
                try:
                    return json.loads(data.decode("utf-8"))
                except ValueError:
                    last = "answer is not JSON"
                    status = 502        # treat as a transient fault
            if status in (401, 403):
                raise dispatch.RouteUnavailable(f"Gemini refused the key (HTTP {status})")
            if status == 400 and b"API key" in data[:2000]:
                raise dispatch.RouteUnavailable("Gemini says the API key is not valid (HTTP 400)")
            transient = status in RETRY_STATUS or status == 0
            last = last if status == 502 and last else f"HTTP {status}: {self.scrub(data.decode('utf-8', 'replace'))[:300]}"
            if not transient:
                raise GeminiError(last)
            if attempt == self.max_attempts:
                break
            delay = self._delay(attempt, hdrs)
            self.usage["retries"] += 1
            self.log(f"gemini: {last.splitlines()[0][:80]}; retry {attempt}/{self.max_attempts - 1} in {delay:.0f}s")
            self.sleep(delay)
        if status == 429:
            raise dispatch.RouteUnavailable("Gemini rate or daily quota exhausted (HTTP 429)")
        raise GeminiError(f"giving up after {self.max_attempts} attempts: {last}")

    def _delay(self, attempt: int, hdrs: dict) -> float:
        ra = {k.lower(): v for k, v in hdrs.items()}.get("retry-after")
        try:
            if ra is not None:
                return min(float(ra), self.max_delay)
        except ValueError:
            pass
        return min(self.base_delay * 2 ** (attempt - 1), self.max_delay)

    # --- API
    def list_models(self) -> list[dict]:
        models, token = [], None
        while True:
            path = "models?pageSize=100" + (f"&pageToken={token}" if token else "")
            d = self.request("GET", path)
            models += d.get("models", [])
            token = d.get("nextPageToken")
            if not token:
                return models

    def generate(self, model: str, system: str, user: str) -> str:
        name = model if model.startswith("models/") else f"models/{model}"
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "temperature": 0.2,
                "responseMimeType": "application/json",
                "responseSchema": {
                    "type": "OBJECT",
                    "properties": {"units": {"type": "ARRAY", "items": {
                        "type": "OBJECT",
                        "properties": {"id": {"type": "STRING"}, "text": {"type": "STRING"}},
                        "required": ["id", "text"]}}},
                    "required": ["units"]},
            },
        }
        d = self.request("POST", f"{name}:generateContent", payload)
        um = d.get("usageMetadata") or {}
        self.usage["calls"] += 1
        self.usage["prompt_tokens"] += int(um.get("promptTokenCount") or 0)
        self.usage["output_tokens"] += int(um.get("candidatesTokenCount") or 0) + int(um.get("thoughtsTokenCount") or 0)
        if (d.get("promptFeedback") or {}).get("blockReason"):
            raise GeminiError(f"prompt blocked: {d['promptFeedback']['blockReason']}")
        cands = d.get("candidates") or []
        if not cands:
            raise GeminiError("no candidates in the answer")
        c = cands[0]
        text = "".join(p.get("text", "") for p in (c.get("content") or {}).get("parts", []))
        if c.get("finishReason") not in (None, "STOP"):
            raise GeminiError(f"answer ended with {c.get('finishReason')}")
        return text


# ---------------------------------------------------------------- models
def _version(name: str):
    m = re.search(r"gemini-(\d+(?:\.\d+)?)-flash(-lite)?(?:-(.+))?$", name)
    return m


def pick_models(models: list[dict]) -> dict:
    """Newest Flash-Lite (the cheapest family) and newest Flash among models that can generateContent.
    Stable beats preview at the same version; text-only variants (tts, image, live, audio, thinking...) are skipped."""
    out = {}
    for alias, lite in (("flash-lite", True), ("flash", False)):
        best = None
        for m in models:
            name = m.get("name", "").removeprefix("models/")
            if "generateContent" not in (m.get("supportedGenerationMethods") or []):
                continue
            mm = _version(name)
            if not mm or bool(mm.group(2)) != lite:
                continue
            suffix = mm.group(3) or ""
            if re.search(r"tts|image|live|audio|thinking|exp|robotics|computer", suffix):
                continue
            if suffix and not re.fullmatch(r"(preview[-\w]*|\d{2,3}|latest)", suffix):
                continue
            key = (float(mm.group(1)), 0 if "preview" in suffix else (1 if suffix == "latest" else 2), -len(suffix), name)
            if best is None or key > best[0]:
                best = (key, name)
        if best:
            out[alias] = best[1]
    return out


def models_cache(root: Path = config.ROOT) -> Path:
    return root / "work" / "gemini-models.json"


def resolve_model(model: str, client: Client | None = None, root: Path = config.ROOT) -> str:
    """Turn the alias 'flash-lite' or 'flash' into a concrete model name (cached in work/gemini-models.json)."""
    if model not in ("flash-lite", "flash"):
        return model
    cache = models_cache(root)
    if cache.is_file():
        picked = json.loads(cache.read_text(encoding="utf-8")).get("picked", {})
        if model in picked:
            return picked[model]
    if client is None:
        raise GeminiError("model alias not resolved; run `translate_gemini.py list-models --pick` first")
    picked = pick_models(client.list_models())
    if model not in picked:
        raise GeminiError(f"no {model} model found for generateContent")
    save_cache(picked, root)
    return picked[model]


def save_cache(picked: dict, root: Path = config.ROOT) -> None:
    cache = models_cache(root)
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({"picked": picked, "date": time.strftime("%Y-%m-%d")}, indent=1) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- translating
def brief_for(lang: str, root: Path = config.ROOT) -> str:
    p = root / ("TRANSLATE.zh.md" if lang == "zh" else "TRANSLATE.md")
    if not p.is_file():
        raise GeminiError(f"brief {p.name} is missing")
    return p.read_text(encoding="utf-8")


def glossary_block(batch: dict, lang: str, root: Path = config.ROOT) -> str:
    rows = qamod.load_glossary(root / config.lang_cfg(lang)["glossary"])
    text = " ".join(u["text"] for u in batch["units"]).lower()
    hits = [(t, r) for t, r in rows if re.search(rf"(?<!\w){re.escape(t.lower())}(?!\w)", text)]
    if not hits:
        return ""
    return "\n\nGlossary terms present in this batch (use one of the renderings):\n" + "\n".join(
        f"- {t} -> {' | '.join(r)}" for t, r in hits)


def build_prompt(batch: dict, lang: str, root: Path = config.ROOT) -> tuple[str, str]:
    system = (brief_for(lang, root) + glossary_block(batch, lang, root)
              + "\n\nYou are running without file access: the batch arrives as JSON in the message and your whole answer is the "
                "output JSON object {\"units\": [{\"id\", \"text\"}]}.")
    units = [{k: u[k] for k in ("id", "text", "tag") if k in u} for u in batch["units"]]
    return system, json.dumps({"units": units}, ensure_ascii=False)


def parse_answer(text: str) -> dict:
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    try:
        obj = json.loads(t)
    except ValueError as e:
        raise GeminiError(f"answer is not valid JSON: {e}") from None
    if isinstance(obj, list):
        obj = {"units": obj}
    if not isinstance(obj, dict) or "units" not in obj:
        raise GeminiError("answer has no 'units'")
    return {"units": [{"id": u.get("id"), "text": u.get("text")} for u in obj["units"] if isinstance(u, dict)]}


def make_translator(client: Client, lang: str, root: Path = config.ROOT):
    """A dispatcher translator: (batch, model) -> output. A bad answer becomes an empty output, which fails QA and
    moves the batch up the ladder; only a dead route (key, quota) escapes as RouteUnavailable."""
    def translate(batch: dict, model: str):
        try:
            concrete = resolve_model(model, client, root)
            system, user = build_prompt(batch, lang, root)
            return parse_answer(client.generate(concrete, system, user))
        except GeminiError as e:
            client.log(f"gemini: batch {batch.get('batch')}: {client.scrub(str(e))[:200]}")
            return {"units": []}
    return translate


def parse_batches(spec: str) -> set[int]:
    out: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-", 1)
            out |= set(range(int(a), int(b) + 1))
        elif part:
            out.add(int(part))
    return out


# ---------------------------------------------------------------- CLI
def _client() -> Client:
    return Client()


def cmd_list(a, client: Client | None = None) -> int:
    client = client or _client()
    try:
        models = client.list_models()
    except dispatch.RouteUnavailable as e:
        print(f"cannot list models: {e}", file=sys.stderr)
        return 3
    flash = sorted(m["name"].removeprefix("models/") for m in models
                   if "flash" in m.get("name", "") and "generateContent" in (m.get("supportedGenerationMethods") or []))
    print(f"{len(models)} models; flash family with generateContent:")
    for n in flash:
        print("  ", n)
    picked = pick_models(models)
    print("picked:", json.dumps(picked))
    if a.pick and picked:
        save_cache(picked)
        print(f"saved to {models_cache().relative_to(config.ROOT)}")
    return 0


def _work(a):
    slug, _ = config.resolve_book(a.book)
    return config.work_dir(slug, a.lang)


def cmd_run(a, client: Client | None = None) -> int:
    client = client or _client()
    wdir = _work(a)
    st = dispatch.State(wdir, a.lang)
    only = parse_batches(a.batches) if a.batches else None
    log = dispatch.run_batches(st, {"gemini": make_translator(client, a.lang)}, cap=a.cap, routes=["gemini"],
                               max_batches=a.limit, only=only)
    s = st.status(a.cap)
    print(f"gemini run: {log['translated']} batches translated, {log['failed']} failed QA"
          + (f"; route stopped: {st.data['disabled_routes'].get('gemini')}" if "gemini" in log["disabled"] else ""))
    print(f"  tokens: {client.usage['prompt_tokens']} in, {client.usage['output_tokens']} out, "
          f"{client.usage['calls']} calls, {client.usage['retries']} retries")
    print(f"  {s['book']}/{s['lang']}: {s['done']}/{s['total']} batches passed")
    return 0


def cmd_pilot(a, client: Client | None = None) -> int:
    client = client or _client()
    wdir = _work(a)
    index = batchmod.load_index(wdir)
    out_dir = Path(a.out) if a.out else wdir / "pilot-gemini"
    out_dir.mkdir(parents=True, exist_ok=True)
    glossary = qamod.load_glossary(config.ROOT / config.lang_cfg(a.lang)["glossary"])
    accept = dispatch.load_accept(wdir)
    translate = make_translator(client, a.lang)
    model = a.model or config.GEMINI_MODEL
    try:
        concrete = resolve_model(model, client)
    except dispatch.RouteUnavailable as e:
        print(f"pilot cannot run: {e}", file=sys.stderr)
        return 3
    rows = []
    for n in sorted(parse_batches(a.batches)):
        if n not in {b["n"] for b in index["batches"]}:
            continue
        batch = json.loads((wdir / batchmod.batch_name(n)).read_text(encoding="utf-8"))
        t0 = time.time()
        before = dict(client.usage)
        try:
            out = translate(batch, concrete)
        except dispatch.RouteUnavailable as e:
            print(f"pilot stopped: {e}", file=sys.stderr)
            break
        dispatch.write_out(out_dir / batchmod.batch_name(n, "out"), out)
        res = qamod.check_batch(batch, out, a.lang, glossary, accept)
        words = sum(len(u["text"].split()) for u in batch["units"])
        rows.append({"batch": n, "ok": res.ok, "errors": res.errors[:10], "source_words": words,
                     "seconds": round(time.time() - t0, 1),
                     "prompt_tokens": client.usage["prompt_tokens"] - before["prompt_tokens"],
                     "output_tokens": client.usage["output_tokens"] - before["output_tokens"]})
        print(f"batch {n}: {'pass' if res.ok else 'FAIL'} ({len(res.errors)} errors), {words} words, {rows[-1]['seconds']}s")
    summary = {"model": concrete, "lang": a.lang, "batches": rows, "usage": client.usage}
    (out_dir / "pilot-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    passed = sum(1 for r in rows if r["ok"])
    print(f"pilot {concrete} {a.lang}: {passed}/{len(rows)} batches passed QA; outputs in {out_dir}")
    return 0 if rows and passed == len(rows) else 1


def main(argv=None, client: Client | None = None) -> int:
    ap = argparse.ArgumentParser(description="Gemini backup translator (key from GEMINI_API_KEY_TRANSLATIONS).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("list-models", help="list the Flash models and pick the cheapest Flash-Lite")
    p.add_argument("--pick", action="store_true", help="save the choice to work/gemini-models.json")
    p.set_defaults(fn=cmd_list)
    p = sub.add_parser("run", help="translate pending batches through the dispatcher (route gemini)")
    p.add_argument("book"); p.add_argument("lang", choices=sorted(config.LANGS))
    p.add_argument("--limit", type=int, help="translate at most this many batches")
    p.add_argument("--cap", type=int, default=None, help="attempts per run (default from config)")
    p.add_argument("--batches", help="only these batches, e.g. 1-5,9")
    p.set_defaults(fn=cmd_run)
    p = sub.add_parser("pilot", help="translate some batches into a separate folder, run QA, touch no dispatcher state")
    p.add_argument("book"); p.add_argument("lang", choices=sorted(config.LANGS))
    p.add_argument("--batches", required=True, help="e.g. 1-5")
    p.add_argument("--model", help="alias flash-lite / flash or a concrete model name")
    p.add_argument("--out", help="output folder (default work/<book>/<lang>/pilot-gemini)")
    p.set_defaults(fn=cmd_pilot)
    a = ap.parse_args(argv)
    client = client or _client()
    if not client.has_key:
        print(f"{config.GEMINI_ENV} is empty in this environment; the Gemini route is off", file=sys.stderr)
        return 3
    try:
        return a.fn(a, client)
    except dispatch.RouteUnavailable as e:
        print(f"gemini route unavailable: {client.scrub(str(e))}", file=sys.stderr)
        return 3
    except GeminiError as e:
        print(f"gemini error: {client.scrub(str(e))}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
