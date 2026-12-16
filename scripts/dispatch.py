"""Dispatcher state and resume logic (SPEC F7, [D2]).

Translating is done by routes: `subagent` (Claude subagents, model haiku then sonnet), `self` (the run's
own model), `gemini` (scripts/translate_gemini.py). This module decides which batches need work next, in
which order and with which route and model, enforces the per-run cap, retries a failed batch once and then
escalates, falls back to the next route when one is unavailable, and records what happened so that a run
killed anywhere restarts without translating a batch twice.

State lives in work/<book>/<lang>/dispatch.json (committed with the batches):
  {"current_run": str, "disabled_routes": {route: reason}, "batches": {"<n>": {
      "attempts": [{"run", "step", "route", "model", "ok", "errors", "out_sha"}], "inflight": {...}}}}
A batch is *done* when its .out.json passes QA (judged against the sha of the file). Anything else with
no unjudged output is *pending*. A translator must write its output atomically (`write_out`)."""
from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import batches as batchmod
import config
import qa as qamod

# The escalation ladder. Each step is tried at most once per batch; a step of a disabled route is skipped.
LADDER = [
    ("subagent", config.MODEL, 1),            # [D2] route 1: haiku, low effort
    ("subagent", config.MODEL, 2),            # retry once with the same model
    ("subagent", config.ESCALATE_MODEL, 1),   # then escalate
    ("self", "own", 1),                       # route 2: the run translates itself, lower cap
    ("self", "own", 2),
    ("gemini", config.GEMINI_MODEL, 1),       # route 3: Gemini backup
    ("gemini", config.GEMINI_MODEL, 2),
    ("gemini", config.GEMINI_ESCALATE_MODEL, 1),
]
ROUTES = ("subagent", "self", "gemini")


def step_id(route: str, model: str, k: int) -> str:
    return f"{route}:{model}:{k}"


STEPS = [(step_id(*s), s[0], s[1]) for s in LADDER]


class RouteUnavailable(Exception):
    """A translator raises this when its whole route cannot work now (no tool, no key, usage spent)."""


def route_cap(route: str, cap: int) -> int:
    return min(cap, config.MAX_BATCHES_SELF) if route == "self" else cap


def sha_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sig_of(path: Path) -> str:
    """Content hash plus modification time: a translator that rewrites the same bad answer is still a new attempt."""
    return f"{sha_of(path)}:{path.stat().st_mtime_ns}"


def write_out(path: Path, obj) -> None:
    """Atomic write of a translated batch: a killed process never leaves a half-written .out.json."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def load_accept(wdir: Path) -> list[str]:
    ap = wdir / "qa-accept.txt"
    if not ap.is_file():
        return []
    return [x.strip() for x in ap.read_text(encoding="utf-8").splitlines() if x.strip() and not x.startswith("#")]


class State:
    def __init__(self, wdir: Path, lang: str, glossary: Path | None = None):
        self.wdir = Path(wdir)
        self.lang = lang
        self.glossary_path = glossary if glossary is not None else config.ROOT / config.lang_cfg(lang)["glossary"]
        self.index = batchmod.load_index(self.wdir)
        self.path = self.wdir / "dispatch.json"
        self.data = {"version": 1, "current_run": "", "disabled_routes": {}, "batches": {}}
        if self.path.is_file():
            self.data.update(json.loads(self.path.read_text(encoding="utf-8")))
        self.numbers = [b["n"] for b in self.index["batches"]]
        self._glossary = None

    # --- persistence
    def save(self) -> None:
        text = json.dumps(self.data, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
        tmp = self.path.with_name("dispatch.json.tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, self.path)

    def entry(self, n: int) -> dict:
        return self.data["batches"].setdefault(str(n), {"attempts": []})

    def out_path(self, n: int) -> Path:
        return self.wdir / batchmod.batch_name(n, "out")

    def batch_path(self, n: int) -> Path:
        return self.wdir / batchmod.batch_name(n)

    # --- runs and routes
    def begin(self, run: str | None = None) -> str:
        run = run or time.strftime("%Y-%m-%dT%H:%M:%S")
        self.data["current_run"] = run
        for e in self.data["batches"].values():
            e.pop("inflight", None)
        self.save()
        return run

    @property
    def run(self) -> str:
        if not self.data["current_run"]:
            self.begin()
        return self.data["current_run"]

    def disable_route(self, route: str, reason: str) -> None:
        if route not in ROUTES:
            raise ValueError(f"unknown route {route!r}")
        self.data["disabled_routes"][route] = reason
        self.save()

    def enable_route(self, route: str) -> None:
        self.data["disabled_routes"].pop(route, None)
        self.save()

    def enabled(self, only: list[str] | None = None) -> list[str]:
        return [r for r in ROUTES if r not in self.data["disabled_routes"] and (only is None or r in only)]

    # --- judging
    def _glossary_rows(self):
        if self._glossary is None:
            self._glossary = qamod.load_glossary(self.glossary_path)
        return self._glossary

    def judge(self, n: int, route: str = "unknown", model: str = "unknown", step: str | None = None,
              force: bool = False) -> dict | None:
        """QA the output of batch n if it has not been judged yet; record the attempt. Returns it.
        force: the caller just wrote this output for a claimed step, so judge it even if the bytes and
        mtime match the last attempt (a retry can give the same answer within one mtime tick)."""
        outp = self.out_path(n)
        if not outp.is_file():
            return None
        sha, sig = sha_of(outp), sig_of(outp)
        e = self.entry(n)
        last = e["attempts"][-1] if e["attempts"] else None
        if last and last.get("out_sig") == sig and not force:
            return None
        # a fresh checkout changes mtimes: identical bytes with no claim in flight are not a new attempt
        if last and last.get("out_sha") == sha and not e.get("inflight") and not force:
            return None
        batch = json.loads(self.batch_path(n).read_text(encoding="utf-8"))
        try:
            out = json.loads(outp.read_text(encoding="utf-8"))
            res = qamod.check_batch(batch, out, self.lang, self._glossary_rows(), load_accept(self.wdir))
        except json.JSONDecodeError as ex:
            res = qamod.Result(errors=[f"output is not valid JSON: {ex}"])
        batchmod._write_if_changed(self.wdir / batchmod.batch_name(n, "qa"), batchmod._dump(res.to_json()))
        infl = e.pop("inflight", None) or {}
        if not infl and step is None:
            ns = self.next_step(n)          # an unclaimed output counts as the next step of the ladder
            if ns:
                step, route, model = ns
        route = infl.get("route", route)
        model = infl.get("model", model)
        step = infl.get("step", step) or step_id(route, model, 0)
        att = {"run": self.run, "step": step, "route": route, "model": model, "ok": res.ok,
               "errors": len(res.errors), "out_sha": sha, "out_sig": sig}
        e["attempts"].append(att)
        return att

    def collect(self) -> list[tuple[int, dict]]:
        """Judge every unjudged output. Saves. Returns [(n, attempt)]."""
        done = []
        for n in self.numbers:
            att = self.judge(n)
            if att:
                done.append((n, att))
        if done:
            self.save()
        return done

    # --- queries
    def tried(self, n: int) -> set[str]:
        return {a["step"] for a in self.entry(n)["attempts"]}

    def is_done(self, n: int) -> bool:
        outp = self.out_path(n)
        att = self.entry(n)["attempts"]
        return bool(att) and att[-1]["ok"] and outp.is_file() and att[-1].get("out_sha") == sha_of(outp)

    def next_step(self, n: int, routes: list[str] | None = None) -> tuple[str, str, str] | None:
        """The next (step id, route, model) for batch n, or None when the ladder is used up."""
        ok_routes = set(self.enabled(routes))
        tried = self.tried(n)
        for sid, route, model in STEPS:
            if route in ok_routes and sid not in tried:
                return sid, route, model
        return None

    def run_attempts(self, route: str | None = None) -> int:
        """Attempts of the current run (judged or in flight), optionally for one route."""
        run, count = self.run, 0
        for e in self.data["batches"].values():
            for a in e["attempts"]:
                if a["run"] == run and (route is None or a["route"] == route):
                    count += 1
            infl = e.get("inflight")
            if infl and infl.get("run") == run and (route is None or infl["route"] == route):
                count += 1
        return count

    def classify(self) -> dict[str, list[int]]:
        """done / retry (judged bad, ladder left) / pending (no output) / stuck (ladder used up)."""
        out = {"done": [], "retry": [], "pending": [], "stuck": []}
        for n in self.numbers:
            if self.is_done(n):
                out["done"].append(n)
                continue
            att = self.entry(n)["attempts"]
            failed = bool(att) and self.out_path(n).is_file()
            if self.next_step(n, None) is None:
                out["stuck"].append(n)
            elif failed:
                out["retry"].append(n)
            else:
                out["pending"].append(n)
        return out

    def next_batches(self, cap: int | None = None, routes: list[str] | None = None, claim: bool = False,
                     limit: int | None = None, reclaim: bool = False, only: set[int] | None = None) -> list[dict]:
        """Work to do now, retries first then pending in order, within the run cap.
        With claim=True each returned batch is marked in flight (counts toward the cap) and is not offered
        again until it has an output or `reclaim=True` says the claims of this run are dead (after a crash)."""
        cap = config.MAX_BATCHES_PER_RUN if cap is None else cap
        self.collect()
        cls = self.classify()
        chosen: list[dict] = []
        used = {r: self.run_attempts(r) for r in ROUTES}
        total_used = sum(used.values())
        for n in cls["retry"] + cls["pending"]:
            if limit is not None and len(chosen) >= limit:
                break
            if only is not None and n not in only:
                continue
            # a claim of this run without output (a killed translator) is redone, not counted twice
            stale = self.entry(n).get("inflight")
            if stale and stale.get("run") != self.run:
                stale = None
            if stale and not reclaim:
                continue            # still in flight (a parallel subagent); pass reclaim=True after a crash
            if total_used - (1 if stale else 0) >= cap:
                continue
            if stale:
                used[stale["route"]] -= 1
                total_used -= 1
            ns = self.next_step(n, routes)
            if ns is not None:
                sid, route, model = ns
                if used[route] >= route_cap(route, cap):
                    ns = self._step_on_other_route(n, routes, used, cap)
                    if ns is not None:
                        sid, route, model = ns
            if ns is None:
                if stale:
                    used[stale["route"]] += 1
                    total_used += 1
                continue
            used[route] += 1
            total_used += 1
            b = self.index["batches"][self.numbers.index(n)]
            chosen.append({"n": n, "file": b["file"], "out": batchmod.batch_name(n, "out"),
                           "route": route, "model": model, "step": sid, "chars": b["chars"],
                           "retry": n in cls["retry"]})
            if claim:
                self.entry(n)["inflight"] = {"run": self.run, "step": sid, "route": route, "model": model}
        if claim and chosen:
            self.save()
        return chosen

    def _step_on_other_route(self, n, routes, used, cap):
        ok_routes = set(self.enabled(routes))
        tried = self.tried(n)
        for sid, route, model in STEPS:
            if route in ok_routes and sid not in tried and used[route] < route_cap(route, cap):
                return sid, route, model
        return None

    def status(self, cap: int | None = None) -> dict:
        self.collect()
        cap = config.MAX_BATCHES_PER_RUN if cap is None else cap
        cls = self.classify()
        by_n = {b["n"]: b for b in self.index["batches"]}
        total = len(self.numbers)
        chars = lambda ns: sum(by_n[n]["chars"] for n in ns)
        all_chars = chars(self.numbers) or 1
        return {
            "book": self.index["book"], "lang": self.lang, "total": total,
            **{k: len(v) for k, v in cls.items()},
            "percent_done": round(100 * len(cls["done"]) / total, 1) if total else 100.0,
            "percent_chars_done": round(100 * chars(cls["done"]) / all_chars, 1),
            "stuck_batches": cls["stuck"], "retry_batches": cls["retry"],
            "run": self.run, "run_attempts": self.run_attempts(), "cap": cap,
            "self_attempts": self.run_attempts("self"), "self_cap": route_cap("self", cap),
            "disabled_routes": dict(self.data["disabled_routes"]),
            "next_step_counts": self._ladder_counts(cls),
        }

    def _ladder_counts(self, cls) -> dict:
        c: dict[str, int] = {}
        for n in cls["retry"] + cls["pending"]:
            ns = self.next_step(n)
            if ns:
                c[ns[0]] = c.get(ns[0], 0) + 1
        return c


# ---------------------------------------------------------------- the driver (used by tests and the Gemini script)
Translator = Callable[[dict, str], object]   # (batch json, model) -> out json; may raise RouteUnavailable


def run_batches(st: State, translators: dict[str, Translator], cap: int | None = None,
                routes: list[str] | None = None, max_batches: int | None = None,
                only: set[int] | None = None) -> dict:
    """Translate what next_batches says, one batch at a time, until nothing is left or the cap is hit.
    Safe to kill at any point and call again: a batch that has a passing output is never translated again,
    an output written but not yet judged is judged on the next call, and a claim without output is redone
    without using up a step of the ladder."""
    cap = config.MAX_BATCHES_PER_RUN if cap is None else cap
    avail = [r for r in (routes or list(translators)) if r in translators]
    log = {"translated": 0, "failed": 0, "disabled": []}
    while True:
        if max_batches is not None and log["translated"] >= max_batches:
            break
        todo = st.next_batches(cap=cap, routes=avail, claim=True, limit=1, reclaim=True, only=only)
        if not todo:
            break
        t = todo[0]
        n = t["n"]
        batch = json.loads(st.batch_path(n).read_text(encoding="utf-8"))
        try:
            out = translators[t["route"]](batch, t["model"])
        except RouteUnavailable as ex:
            st.entry(n).pop("inflight", None)
            st.disable_route(t["route"], str(ex)[:200])
            log["disabled"].append(t["route"])
            continue
        write_out(st.out_path(n), out)
        att = st.judge(n, force=True)
        st.save()
        log["translated"] += 1
        if att and not att["ok"]:
            log["failed"] += 1
    return log
